#!/usr/bin/env python3
"""Units must draw in front of the ground they stand on (6 Dec 2026).

Why units get cut by the terrain
--------------------------------
With EnableDepthBuffer a sprite is drawn at one depth: its anchor's (the actor's centre on the ground) plus the
sequence's Offset z. The ground behind and in front of it has its own depth, and every unit pixel that lies below a
piece of ground nearer than the unit is hidden. So every pixel a unit draws below its anchor sinks into the ground
unless Offset z lifts the sprite forward by at least that many pixels. This is what cut tanks in half on 8 Oct 2026
(fixed for the modern vehicles only, in RTSAI-Art tools/vehicle_install.py), and again the base-kit dogs and trucks
in December, because each art pipeline wrote its own sequences and only one of them knew the rule.

This check holds the rule for every pipeline: each moving sprite (a sequence with Facings) of the standalone game
whose pixels reach below its anchor must carry Offset z >= that reach. The flat standalone terrain is pushed back
to its tiles' top corner (tools/standalone-terrain.py, ZOffset), so that reach is all a unit needs.

    python3 tools/unit-depth.py check          # make test: fails on any unit that would sink
    python3 tools/unit-depth.py fix FILE...    # write the measured Offset z into those sequence files' images
"""
from __future__ import annotations

import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "mods" / "rtsai"
# The sequence files whose units are checked: the standalone game's own art. The legacy RA2 sequences
# (sequences/*.yaml) point at files the standalone game does not ship.
CHECKED = [
    "modern-factions/art-vehicles-sequences.yaml",
    "modern-factions/art-infantry-sequences.yaml",
    "standalone/units/units-sequences.yaml",
    "modern-factions/directorate-sequences.yaml",
    "modern-factions/usa-sequences.yaml",
    "modern-factions/poland-sequences.yaml",
    "modern-factions/orchid-sequences.yaml",
    "modern-factions/rusfed-sequences.yaml",
    "modern-factions/ukr-sequences.yaml",
]


# The SHP writers pad an odd crop to an even one (a transparent row) and a sprite's origin snaps to a pixel, so a
# frame box may read up to 2 px deeper than the drawn pixels.
SLACK = 2


# ------------------------------------------------------------------------------------------------ MiniYaml
def parse(path: Path):
    """MiniYaml as nested [key, value, children] lists (tabs indent, # comments)."""
    root: list = []
    stack = [(-1, root)]
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        depth = len(line) - len(line.lstrip("\t"))
        key, _, value = line.strip().partition(":")
        node = [key.strip(), value.strip(), []]
        while stack[-1][0] >= depth:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((depth, node[2]))
    return root


def merge(base: list, over: list) -> list:
    out = [[k, v, list(c)] for k, v, c in base]
    for k, v, c in over:
        if k.startswith("-"):
            out = [n for n in out if n[0] != k[1:]]
            continue
        hit = next((n for n in out if n[0] == k), None)
        if hit is None:
            out.append([k, v, list(c)])
        else:
            hit[1] = v if v else hit[1]
            hit[2] = merge(hit[2], c)
    return out


def load_images() -> dict:
    """Every top-level image of the rtsai mod's sequence files, merged across files, Inherits resolved."""
    manifest = (MOD / "mod.yaml").read_text(encoding="utf-8")
    block = re.search(r"(?ms)^Sequences:\n(.*?)^\S", manifest).group(1)
    raw: dict[str, list] = {}
    for m in re.finditer(r"ra2\|(\S+)", block):
        for k, v, c in parse(MOD / m.group(1)):
            raw[k] = merge(raw.get(k, []), c)

    done: dict[str, list] = {}

    def resolve(name, seen=()):
        if name in done:
            return done[name]
        if name in seen or name not in raw:
            return []
        acc: list = []
        own = []
        for k, v, c in raw[name]:
            if k == "Inherits" or k.startswith("Inherits@"):
                acc = merge(acc, resolve(v, seen + (name,)))
            else:
                own.append([k, v, c])
        done[name] = merge(acc, own)
        return done[name]

    return {k: resolve(k) for k in raw}


def field(seq, defaults, key, fallback=None):
    for nodes in (seq, defaults):
        for k, v, _ in nodes:
            if k == key:
                return v
    return fallback


# ------------------------------------------------------------------------------------------------ SHP
FILES = {p.name.lower(): p for p in MOD.rglob("*.shp")}
_boxes: dict[Path, tuple] = {}


def boxes(path: Path):
    """(frame height, [(top, bottom) of each frame's opaque box]) from the TS/RA2 SHP frame headers (the
    frames are cropped to their opaque pixels, see RTSAI-Art tools/ra2shp.py)."""
    if path not in _boxes:
        b = path.read_bytes()
        _, w, h, n = struct.unpack_from("<4H", b, 0)
        rows = []
        for i in range(n):
            _, y, fw, fh = struct.unpack_from("<4H", b, 8 + 24 * i)
            rows.append((y, y + fh) if fw and fh else None)
        _boxes[path] = (h, rows)
    return _boxes[path]


# ------------------------------------------------------------------------------------------------ PNG sheets
PNGS = {p.relative_to(MOD).as_posix(): p for p in MOD.rglob("*.png")}


def png_boxes(path: Path):
    """(frame height, [(top, bottom) of each frame's opaque box]) of an indexed PNG sheet (FrameSize/FrameAmount
    text chunks, frames in rows, index 0 transparent), as the Concept Forge writes them."""
    if path in _boxes:
        return _boxes[path]
    b = path.read_bytes()
    pos, idat, text = 8, b"", {}
    while pos < len(b):
        n, kind = struct.unpack_from(">I4s", b, pos)
        data = b[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack_from(">IIBB", data)
        elif kind == b"IDAT":
            idat += data
        elif kind == b"tEXt":
            k, _, v = data.partition(b"\0")
            text[k.decode()] = v.decode()
        pos += 12 + n
    if depth != 8 or ctype != 3 or "FrameSize" not in text:
        _boxes[path] = (0, [])
        return _boxes[path]
    raw, rows, prev = zlib.decompress(idat), [], bytearray(w)
    for y in range(h):
        f, line = raw[y * (w + 1)], bytearray(raw[y * (w + 1) + 1:(y + 1) * (w + 1)])
        for x in range(w):
            a = line[x - 1] if x else 0
            up, ul = prev[x], (prev[x - 1] if x else 0)
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + up) & 255
            elif f == 3:
                line[x] = (line[x] + (a + up) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(up - ul), abs(a - ul), abs(a + up - 2 * ul)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else ul)) & 255
        rows.append(bytes(line))
        prev = line
    fw, fh = (int(v) for v in text["FrameSize"].split(","))
    count = int(text.get("FrameAmount", (w // fw) * (h // fh)))
    per_row = w // fw
    out = []
    for i in range(count):
        x0, y0 = (i % per_row) * fw, (i // per_row) * fh
        opaque = [y for y in range(fh) if any(rows[y0 + y][x0:x0 + fw])]
        out.append((opaque[0], opaque[-1] + 1) if opaque else None)
    _boxes[path] = (fh, out)
    return _boxes[path]


def frames_of(seq, defaults, count):
    start = int(field(seq, defaults, "Start", "0"))
    length = field(seq, defaults, "Length", "1")
    facings = abs(int(field(seq, defaults, "Facings", "1")))
    length = count - start if length == "*" else int(length)
    stride = int(field(seq, defaults, "Stride", str(length)))
    used = set(range(start, min(count, start + stride * (facings - 1) + length)))
    shadow = field(seq, defaults, "ShadowStart")
    if shadow is not None and int(shadow) >= 0:
        s = int(shadow)
        used |= set(range(s, min(count, s + stride * (facings - 1) + length)))
    return sorted(used)


def offset(seq, defaults):
    v = field(seq, defaults, "Offset", "0, 0, 0")
    parts = [float(p) for p in v.split(",")] + [0.0, 0.0, 0.0]
    return parts[1], parts[2]


def reach(seq, defaults):
    """Pixels the sequence's frames reach below the anchor (None when it is no moving sprite of ours)."""
    if int(field(seq, defaults, "Facings", "1")) in (0, 1):
        return None
    if field(seq, defaults, "ZRamp") not in (None, "0") or field(seq, defaults, "DepthSprite"):
        return None
    fn = field(seq, defaults, "Filename", "")
    if fn.lower().endswith(".png") and fn.split("|")[-1] in PNGS:
        h, rows = png_boxes(PNGS[fn.split("|")[-1]])
        if not rows:
            return None
    else:
        path = FILES.get(fn.split("|")[-1].split("/")[-1].lower())
        if not fn.lower().endswith(".shp") or path is None:
            return None
        h, rows = boxes(path)
    dy, _ = offset(seq, defaults)
    bottoms = [rows[i][1] for i in frames_of(seq, defaults, len(rows)) if rows[i]]
    return max(bottoms) - h / 2 + dy if bottoms else None


def audit(images: dict, names) -> list:
    bad = []
    for img in names:
        nodes = images.get(img, [])
        defaults = next((c for k, _, c in nodes if k == "Defaults"), [])
        for k, _, seq in nodes:
            if k == "Defaults":
                continue
            r = reach(seq, defaults)
            if r is None:
                continue
            _, z = offset(seq, defaults)
            if z < r - SLACK:
                bad.append((img, k, z, r))
    return bad


def images_in(rel: str) -> list:
    return [k for k, _, _ in parse(MOD / rel) if not k.startswith("^")]


def check() -> int:
    images = load_images()
    bad = []
    for rel in CHECKED:
        names = images_in(rel)
        # the game draws the merged image (e.g. unit-dog-china inherits dog-china), check what it draws
        users = [k for k in images if any(n == k or n in inherits_of(k) for n in names)]
        bad += audit(images, sorted(set(names) | set(users)))
    for img, seq, z, r in bad:
        print(f"{img}.{seq}: Offset z {z:g} but its frames reach {r:g} px below the anchor: it sinks into the ground")
    if bad:
        print(f"{len(bad)} unit sequence(s) would be cut by the terrain. Fix: python3 tools/unit-depth.py fix <file>")
        return 1
    print(f"Unit depth: every moving sprite draws in front of its ground ({', '.join(CHECKED)}).")
    return 0


_inh: dict = {}


def inherits_of(name):
    if not _inh:
        manifest = (MOD / "mod.yaml").read_text(encoding="utf-8")
        block = re.search(r"(?ms)^Sequences:\n(.*?)^\S", manifest).group(1)
        for m in re.finditer(r"ra2\|(\S+)", block):
            for k, v, c in parse(MOD / m.group(1)):
                _inh.setdefault(k, set()).update(cv for ck, cv, _ in c if ck.startswith("Inherits"))
    return _inh.get(name, set())


def fix(rels) -> int:
    """Give each image of the files one Offset z in Defaults: the deepest reach of its moving sequences, + 1 for
    the pixel snap of the sprite origin (the rule of RTSAI-Art tools/vehicle_install.py sprite_depth)."""
    images = load_images()
    for rel in rels:
        path = MOD / rel
        text = path.read_text(encoding="utf-8")
        for img in images_in(rel):
            nodes = images[img]
            defaults = next((c for k, _, c in nodes if k == "Defaults"), [])
            reaches = [reach(c, defaults) for k, _, c in nodes if k != "Defaults"]
            reaches = [r for r in reaches if r is not None]
            if not reaches:
                continue
            z = max(0, int(-(-max(reaches) // 1))) + 1
            if offset([], defaults)[1] >= z - 1 - SLACK:   # already in front of its ground: never lower an offset
                continue
            x, y = (field([], defaults, "Offset", "0, 0, 0").split(",") + ["0", "0"])[:2]
            line = f"\t\tOffset: {x.strip()}, {y.strip()}, {z}"
            head = re.search(rf"(?m)^{re.escape(img)}:\n", text)
            body_end = re.search(r"(?m)^\S", text[head.end():])
            end = head.end() + (body_end.start() if body_end else len(text) - head.end())
            block = text[head.end():end]
            if re.search(r"(?m)^\tDefaults:\n", block):
                d = re.search(r"(?m)^\tDefaults:\n((?:\t\t.*\n)*)", block)
                inner = d.group(1)
                if re.search(r"(?m)^\t\tOffset: .*$", inner):
                    inner = re.sub(r"(?m)^\t\tOffset: .*$", line, inner)
                else:
                    inner += line + "\n"
                block = block[:d.start(1)] + inner + block[d.end(1):]
            else:
                block = f"\tDefaults:\n{line}\n" + block
            text = text[:head.end()] + block + text[end:]
            print(f"{img}: Offset z {z}")
        path.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "check":
        sys.exit(check())
    if len(sys.argv) >= 3 and sys.argv[1] == "fix":
        sys.exit(fix(sys.argv[2:]))
    print(__doc__)
    sys.exit(2)
