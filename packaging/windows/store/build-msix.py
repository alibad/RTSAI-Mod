#!/usr/bin/env python3
"""Turn a Store-edition staging folder into an MSIX folder, and pack it when makeappx.exe is available.

build-release.ps1 -StoreEdition runs this on its staging folder. It never uploads, signs or registers anything:
Microsoft signs a package that is published through the Store. See docs/microsoft-store.md.

    python build-msix.py --stage <folder with RTSAI.exe> --layout <new folder> --version 0.4.0-alpha.7 \
        [--identity store-identity.json] [--makeappx makeappx.exe --output RTSAI.msix]

store-identity.json holds what Partner Center shows for the reserved name (keep it outside the repository):
    {"name": "...", "publisher": "CN=...", "publisherDisplayName": "..."}
Without it the package gets a placeholder identity that is only good for a local test.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape
import xml.dom.minidom

HERE = Path(__file__).resolve().parent
ICON = HERE.parent.parent / "artwork" / "icon_1024x1024.png"
BACKGROUND = (14, 17, 19)
ALLOWED_MODS = {"common", "rtsai"}
LAUNCHER = "RTSAI.exe"
# Westwood's archives and videos. The project's own art also uses .shp, .vxl and .hva, so those say nothing about origin.
WESTWOOD_SUFFIXES = {".mix", ".bag", ".idx", ".big", ".vqa", ".wsa", ".bik"}
# What the original-art step and the Classic game leave in a package.
WESTWOOD_NAMES = {"native-original-art.json", "notice-original-country-art.txt", "global mix database.dat"}
# Tools the game does not start in this edition.
LEFT_OUT = {"OpenRA.Utility.exe", "OpenRA.Server.exe", "createdump.exe"}
PLACEHOLDER = {"name": "RTSAI.LocalTest", "publisher": "CN=RTSAI-LOCAL-TEST", "publisherDisplayName": "Local test"}


def package_version(version):
    """The Store wants a.b.c.0 with a above zero, rising with every release; 0.x game versions do not fit as they are."""
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-[a-z]+\.?(\d+))?", version)
    if not match:
        raise ValueError(f"Version must look like 0.4.0-alpha.7, not {version}")
    major, minor, patch = (int(match[i]) for i in (1, 2, 3))
    # A final release sorts after its previews.
    preview = int(match[4] or 0) if "-" in version else 99
    if (("-" in version) and preview > 98) or patch > 600:
        raise ValueError(f"{version} does not fit the Store's version numbers")
    return f"{major + 1}.{minor}.{patch * 100 + preview}.0"


def problems(stage):
    """Everything that would make this folder unfit for the Store."""
    found = []
    for name in (LAUNCHER, "COPYING", "AUTHORS", "VERSION", "mods/rtsai/mod.yaml"):
        if not (stage / name).is_file():
            found.append(f"missing {name}")
    mods = {p.name for p in (stage / "mods").iterdir()} if (stage / "mods").is_dir() else set()
    for extra in sorted(mods - ALLOWED_MODS):
        found.append(f"mods/{extra} is not part of the Store edition")
    if (stage / "companion").exists():
        found.append("the AI companion downloads its models into the install folder, which is read-only in a Store package")
    for path in stage.rglob("*"):
        relative = path.relative_to(stage)
        if path.is_symlink():
            found.append(f"link: {relative}")
        elif path.is_file() and (path.suffix.lower() in WESTWOOD_SUFFIXES or path.name.lower() in WESTWOOD_NAMES
                                 or relative.parts[:4] == ("mods", "rtsai", "web", "ea")):
            found.append(f"original EA content: {relative}")
    return found


def draw_assets(folder):
    from PIL import Image
    folder.mkdir()
    icon = Image.open(ICON).convert("RGB")
    for name, width, height in (("StoreLogo", 50, 50), ("Square44x44Logo", 44, 44), ("Square150x150Logo", 150, 150),
                                ("Wide310x150Logo", 310, 150)):
        for scale in (100, 200, 400):
            size = (width * scale // 100, height * scale // 100)
            tile = Image.new("RGB", size, BACKGROUND)
            side = min(size)
            tile.paste(icon.resize((side, side), Image.LANCZOS), ((size[0] - side) // 2, (size[1] - side) // 2))
            tile.save(folder / f"{name}.scale-{scale}.png")
            if scale == 100:
                # The plain name works without a resource index (resources.pri).
                tile.save(folder / f"{name}.png")


def manifest(identity, version, display_name, description):
    values = {
        "IDENTITY_NAME": identity["name"], "PUBLISHER": identity["publisher"],
        "PUBLISHER_DISPLAY_NAME": identity["publisherDisplayName"], "PACKAGE_VERSION": package_version(version),
        "DISPLAY_NAME": display_name, "DESCRIPTION": description, "PROTOCOL": f"openra-rtsai-{version}",
    }
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", values["IDENTITY_NAME"]):
        raise ValueError(f"Not a package identity name: {values['IDENTITY_NAME']}")
    if len(values["PROTOCOL"]) > 39:
        raise ValueError(f"The join link name is too long for a manifest: {values['PROTOCOL']}")
    text = (HERE / "AppxManifest.xml").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{" + key + "}", escape(value, {'"': "&quot;"}))
    if re.search(r"\{[A-Z_]+\}", text):
        raise ValueError("The manifest template has a value this script does not fill in")
    xml.dom.minidom.parseString(text.encode("utf-8"))
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--layout", type=Path, required=True, help="a folder that does not exist yet")
    parser.add_argument("--version", required=True)
    parser.add_argument("--mod-commit", default="main")
    parser.add_argument("--identity", type=Path)
    parser.add_argument("--display-name", default="RTS AI")
    parser.add_argument("--description", default="A modern real-time strategy game built on OpenRA.")
    parser.add_argument("--makeappx")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    stage = args.stage.resolve()
    if args.layout.exists():
        sys.exit(f"{args.layout} already exists")
    found = problems(stage)
    if found:
        print("This folder is not fit for the Store:")
        for line in found[:40]:
            print("  -", line)
        if len(found) > 40:
            print(f"  and {len(found) - 40} more")
        return 1

    identity = json.loads(args.identity.read_text(encoding="utf-8")) if args.identity else PLACEHOLDER
    text = manifest(identity, args.version, args.display_name, args.description)
    shutil.copytree(stage, args.layout, ignore=lambda folder, names: LEFT_OUT & set(names))
    draw_assets(args.layout / "Assets")
    (args.layout / "AppxManifest.xml").write_text(text, encoding="utf-8")
    # GPL: the package itself says where its complete source is.
    engine = (stage / "VERSION").read_text(encoding="utf-8").strip()
    (args.layout / "SOURCE.txt").write_text(
        f"RTS AI {args.version} is free software under the GNU GPL version 3; see COPYING.\n\n"
        f"Game source:   https://github.com/alibad/RTSAI-Mod/tree/{args.mod_commit}\n"
        f"Engine source: https://github.com/alibad/OpenRA/tree/{engine}\n", encoding="utf-8")

    files = [p for p in args.layout.rglob("*") if p.is_file()]
    print(f"Store folder: {args.layout} ({len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB), "
          f"package version {package_version(args.version)}")
    if not args.identity:
        print("Placeholder identity: for a local test only, the Store refuses it.")
    if args.makeappx:
        if not args.output:
            sys.exit("--makeappx needs --output")
        subprocess.run([args.makeappx, "pack", "/o", "/d", str(args.layout), "/p", str(args.output)], check=True)
        print(f"Packed: {args.output} (unsigned; Microsoft signs it when the Store publishes it)")
    else:
        print("Not packed: makeappx.exe comes with the Windows SDK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
