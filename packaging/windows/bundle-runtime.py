#!/usr/bin/env python3
"""Put Microsoft's C++ runtime beside the programs that need it, and prove nothing else is missing.

A fresh Windows has no vcruntime140.dll, msvcp140.dll or vcomp140.dll. The build machine always does, so a package
without them looks fine there. This reads the import table of every native program in the staging folder, copies the
x64 runtime files it needs next to it, and stops the build when a program needs a file that neither the package nor
Windows itself provides. Standard library only.

    bundle-runtime.py --stage STAGE [--source DIR ...]     copy what is missing, then check
    bundle-runtime.py --stage STAGE --check                 check only; exit 1 when something is missing
"""
import argparse, os, re, shutil, struct, sys
from pathlib import Path

RUNTIME = re.compile(r"^(vcruntime140(_1|_threads)?|msvcp140(_\w+)?|vcomp140|concrt140|vccorlib140)\.dll$")
# Part of every Windows 10 and 11. Anything else has to be in the package.
WINDOWS = set("""advapi32 bcrypt bcryptprimitives comctl32 comdlg32 crypt32 d3d9 d3d11 d3d12 dbghelp dxgi gdi32 imm32 iphlpapi
kernel32 kernelbase mscoree msvcrt ncrypt ntdll ole32 oleaut32 opengl32 pdh powrprof propsys psapi rpcrt4 secur32 setupapi
shell32 shlwapi sspicli ucrtbase user32 userenv version wevtapi winhttp wininet winmm wintrust ws2_32""".split())


def imports(path):
    """(machine, imported file names in lower case), or None when the file is not a Windows program."""
    data = path.read_bytes()
    if data[:2] != b"MZ":
        return None
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        return None
    machine, count = struct.unpack_from("<HH", data, pe + 4)
    optional = pe + 24
    header_size = struct.unpack_from("<H", data, pe + 20)[0]
    directories = optional + (112 if struct.unpack_from("<H", data, optional)[0] == 0x20B else 96)
    sections = [struct.unpack_from("<IIII", data, optional + header_size + 40 * i + 8) for i in range(count)]

    def offset(rva):
        for size, address, raw_size, raw in sections:
            if address <= rva < address + max(size, raw_size):
                return rva - address + raw
        raise ValueError(f"{path}: address {rva:#x} is outside every section")

    names, table = set(), struct.unpack_from("<I", data, directories + 8)[0]
    if table:
        entry = offset(table)
        while (name := struct.unpack_from("<I", data, entry + 12)[0]):
            start = offset(name)
            names.add(data[start:data.index(b"\0", start)].decode("ascii").lower())
            entry += 20
    return machine, names


def search_folders(stage, folder):
    """Where Windows looks for a program's files: its own folder, then the folder of the application that loads it."""
    parts = folder.relative_to(stage).parts
    if parts[:2] == ("companion", "_internal"):
        # numpy and pywin32 add their own library folders when Python imports them.
        internal = stage / "companion" / "_internal"
        return [folder, *sorted(internal.glob("*.libs")), *sorted(internal.glob("pywin32_system32")), internal]
    return [folder] if parts[:1] == ("companion",) else [folder, stage]


def missing(stage):
    """{(folder to put it in, file name): [programs that need it]}"""
    present, result = {}, {}
    for path in sorted(stage.rglob("*")):
        if path.suffix.lower() not in (".dll", ".exe", ".pyd") or not (read := imports(path)):
            continue
        # The sound library brings 32-bit and Arm copies along; an x64 package never loads them.
        if read[0] != 0x8664:
            continue
        folders = search_folders(stage, path.parent)
        for name in read[1]:
            if name.startswith(("api-ms-win-", "ext-ms-")) or name.rsplit(".", 1)[0] in WINDOWS:
                continue
            for folder in folders:
                if folder not in present:
                    present[folder] = {item.name.lower() for item in folder.iterdir()}
            if not any(name in present[folder] for folder in folders):
                result.setdefault((folders[-1], name), []).append(path.relative_to(stage).as_posix())
    return result


def default_sources():
    """Visual Studio's redistributable folders, newest first, then this Windows' own copies."""
    found = []
    for base in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"))):
        found += Path(base, "Microsoft Visual Studio").glob("*/*/VC/Redist/MSVC/*/x64/Microsoft.VC*")
    found.sort(key=lambda path: [int(part) for part in re.findall(r"\d+", path.parts[-3])], reverse=True)
    return found + ([Path(os.environ["SystemRoot"], "System32")] if os.environ.get("SystemRoot") else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--source", type=Path, action="append", help="look here instead of Visual Studio and Windows")
    parser.add_argument("--check", action="store_true", help="change nothing")
    args = parser.parse_args()
    stage = args.stage.resolve()
    if not stage.is_dir():
        parser.error(f"No folder {stage}")
    # A copied file can need another one (msvcp140 needs vcruntime140_1), so repeat until nothing is added.
    while not args.check:
        added = 0
        for folder, name in missing(stage):
            if not RUNTIME.match(name):
                continue
            for source in args.source or default_sources():
                candidate = source / name
                if candidate.is_file() and (read := imports(candidate)) and read[0] == 0x8664:
                    shutil.copyfile(candidate, folder / name)
                    print(f"added {(folder / name).relative_to(stage).as_posix()} from {source}")
                    added += 1
                    break
        if not added:
            break
    left = missing(stage)
    for (folder, name), users in sorted(left.items()):
        print(f"MISSING {name} in {folder.relative_to(stage).as_posix()}: needed by {', '.join(users[:4])}"
              + (f" and {len(users) - 4} more" if len(users) > 4 else ""), file=sys.stderr)
    if left:
        print("This package would fail on a fresh Windows. The C++ files come with Visual Studio's build tools or the "
              "Visual C++ x64 redistributable.", file=sys.stderr)
        return 1
    print("Every program finds its files in the package or in Windows itself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
