#!/usr/bin/env python3
"""Draw the lobby flags decided on 6 December 2026 into the flag atlases, from code (no AI art, no lettering).

  * original emblems for the non-state and fictional forces: Cedar Guard (lebanon), Tidebreakers (yemen),
    Orchid Shield (orchid) and the Directorate (directorate);
  * the national flags of usa, poland, rusfed and ukr, in their official colours, stretched to the 2:1 slot;
  * glyph tiles for the doctrine-family random pools (random-sky, random-steel, random-swarm).

Each tile is drawn large (40 px per atlas pixel) with Pillow primitives and box-downsampled once per density, so
edges are area-antialiased without ringing; the US flag is snapped to whole pixels instead, so its stripes stay
legible at 1x. Tiles are pasted at their chrome.yaml region x density; nothing else in the atlases changes.

    python tools/identity-flags.py modern           # mods/rtsai/modern-factions/ui, regions from mods/rtsai/chrome.yaml
    python tools/identity-flags.py classic          # the Classic pack (lebanon, yemen), then copies to ../OpenRA/mods/ra/uibits
    python tools/identity-flags.py preview OUT_DIR  # preview sheets only

After `modern`, review the tiles and seal them: python companion/scripts/build-levant-flags.py --reseal
"""
import math
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

MOD = Path(__file__).resolve().parents[1]
ENGINE = MOD.parent / "OpenRA"
K = 40  # supersampling factor
W, H = 30 * K, 15 * K


def hexc(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def canvas(color):
    return Image.new("RGB", (W, H), hexc(color) if isinstance(color, str) else color)


def star(draw, cx, cy, r, fill):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.382
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    draw.polygon(pts, fill=fill)


# ---- real national flags (official colours; geometry stretched to the 2:1 slot) ----

def usa():
    im = canvas("#ffffff")
    d = ImageDraw.Draw(im)
    sh = H / 13
    for i in range(13):
        if i % 2 == 0:
            d.rectangle((0, round(i * sh), W, round((i + 1) * sh) - 1), fill=hexc("#B22234"))
    cw, ch = round(W * 0.4), round(7 * sh)
    d.rectangle((0, 0, cw - 1, ch - 1), fill=hexc("#3C3B6E"))
    # 50 stars: 9 rows alternating 6 and 5
    gx, gy = cw / 12, ch / 10
    for row in range(9):
        cols = range(6) if row % 2 == 0 else range(5)
        for c in cols:
            x = gx * (2 * c + 1) if row % 2 == 0 else gx * (2 * c + 2)
            star(d, x, gy * (row + 1), gy * 0.62, (255, 255, 255))
    return im


def poland():
    # 7 of 15 rows white so the edge lands on a whole pixel at every density
    im = canvas("#ffffff")
    ImageDraw.Draw(im).rectangle((0, 7 * K, W, H), fill=hexc("#DC143C"))
    return im


def rusfed():
    im = canvas("#ffffff")
    d = ImageDraw.Draw(im)
    d.rectangle((0, H // 3, W, 2 * H // 3 - 1), fill=hexc("#0039A6"))
    d.rectangle((0, 2 * H // 3, W, H), fill=hexc("#D52B1E"))
    return im


def ukr():
    im = canvas("#0057B7")
    ImageDraw.Draw(im).rectangle((0, 7 * K, W, H), fill=hexc("#FFD700"))
    return im


# ---- original emblems (no national flag elements, no lettering) ----

def cedar_guard():
    """Olive field; a far ridge and a near ridge; a pale limestone line traces the near crest."""
    im = canvas("#6b7a3c")
    d = ImageDraw.Draw(im)
    far = [(0, 0.62), (0.12, 0.50), (0.22, 0.56), (0.36, 0.40), (0.47, 0.48), (0.60, 0.34), (0.74, 0.46),
           (0.86, 0.38), (1.0, 0.50)]
    near = [(0, 0.80), (0.10, 0.70), (0.20, 0.76), (0.33, 0.58), (0.45, 0.68), (0.57, 0.52), (0.70, 0.66),
            (0.83, 0.60), (0.93, 0.70), (1.0, 0.66)]
    to_px = lambda pts: [(x * W, y * H) for x, y in pts]
    d.polygon(to_px(far) + [(W, H), (0, H)], fill=hexc("#57652f"))
    d.polygon(to_px(near) + [(W, H), (0, H)], fill=hexc("#38431f"))
    d.line(to_px(near), fill=hexc("#e7e2d4"), width=round(0.085 * H), joint="curve")
    return im


def tidebreakers():
    """Sand sky, a brown mountain on the fly side, a teal wave breaking white against its flank."""
    im = canvas("#d6bf8a")
    d = ImageDraw.Draw(im)
    # the wave: a swell rising from the left toward the mountain; the mountain is drawn over its far end
    crest = [(t / 80 * 0.72 * W, (0.82 - 0.40 * math.sin(math.pi / 2 * min(1.0, t / 80 * 0.72 / 0.6))) * H)
             for t in range(81)]
    d.polygon(crest + [(0.72 * W, H), (0, H)], fill=hexc("#1f8a8a"))
    d.line(crest, fill=hexc("#e7e2d4"), width=round(0.075 * H), joint="curve")
    d.rectangle((0, 0.88 * H, W, H), fill=hexc("#156c6e"))
    d.polygon([(0.36 * W, H), (0.70 * W, 0.08 * H), (0.82 * W, 0.26 * H), (W, 0.14 * H), (W, H)],
              fill=hexc("#7a5a3a"))
    d.polygon([(0.70 * W, 0.08 * H), (0.82 * W, 0.26 * H), (0.76 * W, 0.42 * H), (0.66 * W, 0.19 * H)],
              fill=hexc("#5e4329"))
    # spray where the crest meets the rock
    for x, y, r in ((0.575, 0.42, 0.06), (0.545, 0.30, 0.045), (0.60, 0.27, 0.035), (0.52, 0.40, 0.035)):
        d.ellipse(((x * W) - r * H, (y * H) - r * H, (x * W) + r * H, (y * H) + r * H), fill=hexc("#e7e2d4"))
    return im


def orchid():
    """An orchid-like bloom over the sea: pale sky, deep sea, a magenta five-part flower with a white lip."""
    im = canvas("#cfe2e8")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0.56 * H, W, H), fill=hexc("#1d4e6e"))
    d.rectangle((0, 0.56 * H, W, 0.61 * H), fill=hexc("#2f6d8c"))
    cx, cy = 0.5 * W, 0.47 * H
    u = H

    def petal(angle_deg, length, width, color):
        # an ellipse from the centre outward, as a polygon
        a = math.radians(angle_deg)
        ox, oy = cx + 0.5 * length * math.cos(a), cy + 0.5 * length * math.sin(a)
        pts = []
        for i in range(48):
            t = 2 * math.pi * i / 48
            ex, ey = 0.5 * length * math.cos(t), width * math.sin(t)
            pts.append((ox + ex * math.cos(a) - ey * math.sin(a), oy + ex * math.sin(a) + ey * math.cos(a)))
        d.polygon(pts, fill=color)

    for ang in (-90, 35, 145):           # three narrow sepals
        petal(ang, 0.42 * u, 0.075 * u, hexc("#b0487f"))
    for ang in (-20, 200):               # two broad petals
        petal(ang, 0.38 * u, 0.12 * u, hexc("#e58cc0"))
    d.ellipse((cx - 0.10 * u, cy + 0.01 * u, cx + 0.10 * u, cy + 0.25 * u), fill=hexc("#8e2f6a"))  # the lip
    d.ellipse((cx - 0.06 * u, cy - 0.05 * u, cx + 0.06 * u, cy + 0.07 * u), fill=hexc("#fbf3e6"))  # the column
    return im


def directorate():
    """Black glass: a near-black gradient with a faint diagonal sheen, cut by one thin violet line."""
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        for x in range(W):
            t = y / H
            base = 26 - 18 * t
            s = (x / W) * 0.9 + (1 - y / H) * 0.45
            sheen = 10 * math.exp(-((s - 0.62) / 0.10) ** 2)
            v = base + sheen
            px[x, y] = (int(v), int(v), int(v + 7))
    d = ImageDraw.Draw(im)
    y = 0.64 * H
    lw = round(0.07 * H)
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).rectangle((0, y - lw * 1.5, W, y + lw * 1.5), fill=110)
    glow = glow.filter(ImageFilter.GaussianBlur(lw))
    im.paste(Image.new("RGB", (W, H), hexc("#5a2fb0")), (0, 0), glow)
    d.rectangle((0, y - lw / 2, W, y + lw / 2), fill=hexc("#8a4fff"))
    return im


# ---- family random tiles (glyphs, no lettering) ----

def random_sky():
    """Sky family: a white upward chevron (a wing) over sky blue."""
    im = canvas("#3f6f9e")
    d = ImageDraw.Draw(im)
    d.polygon([(0.30 * W, 0.78 * H), (0.5 * W, 0.22 * H), (0.70 * W, 0.78 * H), (0.5 * W, 0.58 * H)],
              fill=hexc("#eef3f8"))
    return im


def random_steel():
    """Steel family: three heavy ingots on gunmetal."""
    im = canvas("#3d4247")
    d = ImageDraw.Draw(im)
    for i, x in enumerate((0.26, 0.42, 0.58)):
        d.rectangle((x * W, 0.26 * H, (x + 0.12) * W, 0.74 * H), fill=hexc("#a9b1b8" if i != 1 else "#c8783c"))
    return im


def random_swarm():
    """Swarm family: a flock of small dark darts in a V on olive amber."""
    im = canvas("#a58d45")
    d = ImageDraw.Draw(im)
    pts = [(0.50, 0.30), (0.42, 0.45), (0.58, 0.45), (0.34, 0.60), (0.66, 0.60), (0.26, 0.75), (0.74, 0.75)]
    s = 0.075
    for x, y in pts:
        cx, cy = x * W, y * H
        d.polygon([(cx, cy - s * H * 1.1), (cx + s * H, cy + s * H * 0.8), (cx, cy + s * H * 0.3),
                   (cx - s * H, cy + s * H * 0.8)], fill=hexc("#2c2a1c"))
    return im


TILES = {
    "usa": usa, "poland": poland, "rusfed": rusfed, "ukr": ukr, "orchid": orchid, "directorate": directorate,
    "lebanon": cedar_guard, "yemen": tidebreakers,
    "random-sky": random_sky, "random-steel": random_steel, "random-swarm": random_swarm,
}


def regions(chrome):
    block = re.search(r"(?ms)^flags:\n(.*?)(?=^\S|\Z)", chrome.read_text(encoding="utf-8"))[1]
    return {m[0]: tuple(map(int, m[1:])) for m in re.findall(
        r"(?m)^\t\t([^:]+): (\d+), *(\d+), *(\d+), *(\d+)\s*$", block)}


def usa_1x():
    """At 1x the 13 stripes would blur to pink: one-pixel alternating stripes and a dotted canton instead."""
    im = Image.new("RGB", (30, 15), (255, 255, 255))
    px = im.load()
    for y in range(15):
        for x in range(30):
            if y % 2 == 0:
                px[x, y] = hexc("#B22234")
    for y in range(8):
        for x in range(12):
            px[x, y] = (230, 230, 240) if (x % 2 == 1 and y % 2 == 1) else hexc("#3C3B6E")
    return im.convert("RGBA")


def usa_crisp(density):
    """2x/3x: stripe and canton edges snapped to whole pixels; only the stars are supersampled."""
    w, h = 30 * density, 15 * density
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    edges = [round(i * h / 13) for i in range(14)]
    for i in range(0, 13, 2):
        d.rectangle((0, edges[i], w, edges[i + 1] - 1), fill=hexc("#B22234"))
    cw, ch = 12 * density, edges[7]
    ss = 16
    canton = Image.new("RGB", (cw * ss, ch * ss), hexc("#3C3B6E"))
    cd = ImageDraw.Draw(canton)
    gx, gy = cw * ss / 12, ch * ss / 10
    for row in range(9):
        for c in (range(6) if row % 2 == 0 else range(5)):
            x = gx * (2 * c + 1) if row % 2 == 0 else gx * (2 * c + 2)
            star(cd, x, gy * (row + 1), gy * 0.62, (255, 255, 255))
    im.paste(canton.resize((cw, ch), Image.Resampling.BOX), (0, 0))
    return im.convert("RGBA")


def render(key, w, h, density):
    if key == "usa":
        return usa_1x() if density == 1 else usa_crisp(density)
    big = TILES[key]()
    return big.resize((w * density, h * density), Image.Resampling.BOX).convert("RGBA")


def paint(atlas_dir, chrome, keys):
    rects = regions(chrome)
    for density, suffix in ((1, ""), (2, "-2x"), (3, "-3x")):
        path = atlas_dir / f"faction-flags{suffix}.png"
        image = Image.open(path).convert("RGBA")
        for key in keys:
            x, y, w, h = rects[key]
            assert (w, h) == (30, 15), (key, w, h)
            image.paste(render(key, w, h, density), (x * density, y * density))
        image.save(path, optimize=True)
        print("wrote", path)


def preview(out):
    out.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGBA", (len(TILES) * 100, 3 * 50 + 20), (255, 0, 255, 255))
    for i, key in enumerate(TILES):
        for row, density in enumerate((1, 2, 3)):
            tile = render(key, 30, 15, density)
            sheet.paste(tile.resize((90, 45), Image.Resampling.NEAREST), (i * 100 + 5, row * 50 + 5))
    sheet.save(out / "preview.png")
    big = Image.new("RGBA", (4 * 310, 3 * 160), (255, 0, 255, 255))
    for i, key in enumerate(TILES):
        tile = render(key, 30, 15, 3).resize((300, 150), Image.Resampling.NEAREST)
        big.paste(tile, ((i % 4) * 310, (i // 4) * 160))
    big.save(out / "preview3x.png")
    print("previews in", out)


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "preview":
        preview(Path(sys.argv[2]))
    elif mode == "modern":
        paint(MOD / "mods/rtsai/modern-factions/ui", MOD / "mods/rtsai/chrome.yaml", list(TILES))
    elif mode == "classic":
        paint(MOD / "mods/rtsai-classic-core/uibits", MOD / "mods/rtsai-classic-core/chrome.yaml", ["lebanon", "yemen"])
        for suffix in ("", "-2x", "-3x"):
            name = f"faction-flags{suffix}.png"
            shutil.copy2(MOD / "mods/rtsai-classic-core/uibits" / name, ENGINE / "mods/ra/uibits" / name)
        print("copied to", ENGINE / "mods/ra/uibits")
