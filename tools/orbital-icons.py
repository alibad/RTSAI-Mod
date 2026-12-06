#!/usr/bin/env python3
"""Draws the orbital layer prototype's five support power icons (60x48, code-drawn placeholders).

One role glyph per power, per the design's readable-silhouette rule: eye (satellite pass), wave (jamming),
hook-burst (ASAT), descending arc (glide strike), handset (hotline). Run from the repository root:
    python3 tools/orbital-icons.py
"""
from pathlib import Path
import math
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "mods/rtsai/orbital/icons"
W, H = 60, 48
S = 4  # supersample


def base(accent):
    im = Image.new("RGB", (W * S, H * S), (14, 18, 26))
    d = ImageDraw.Draw(im)
    for i in range(H * S):  # soft vertical gradient
        t = i / (H * S)
        d.line([(0, i), (W * S, i)], fill=(int(14 + 16 * t), int(18 + 18 * t), int(26 + 26 * t)))
    # orbit arc in the background
    d.arc([-20 * S, 26 * S, 80 * S, 90 * S], 200, 340, fill=(40, 52, 70), width=2 * S)
    d.rectangle([0, 0, W * S - 1, H * S - 1], outline=accent, width=S)
    return im, d


def save(im, name):
    im.resize((W, H), Image.LANCZOS).save(OUT / f"orbital-{name}.png")


def eye():
    c = (110, 200, 230)
    im, d = base(c)
    cx, cy = 30 * S, 24 * S
    d.chord([cx - 20 * S, cy - 13 * S, cx + 20 * S, cy + 13 * S], 0, 360, outline=c, width=3 * S)
    d.ellipse([cx - 7 * S, cy - 7 * S, cx + 7 * S, cy + 7 * S], fill=c)
    d.ellipse([cx - 3 * S, cy - 3 * S, cx + 3 * S, cy + 3 * S], fill=(14, 18, 26))
    save(im, "pass")


def wave():
    c = (156, 123, 255)
    im, d = base(c)
    pts = []
    for x in range(6 * S, 54 * S):
        t = (x - 6 * S) / (48 * S)
        y = 24 * S + math.sin(t * math.pi * 5) * 10 * S * (1 - abs(t - 0.5))
        pts.append((x, y))
    d.line(pts, fill=c, width=3 * S)
    d.line([(10 * S, 38 * S), (50 * S, 10 * S)], fill=(230, 90, 60), width=3 * S)
    save(im, "jam")


def hook():
    c = (230, 90, 60)
    im, d = base(c)
    cx, cy = 34 * S, 18 * S
    for a in range(0, 360, 30):
        r = math.radians(a)
        d.line([(cx + math.cos(r) * 4 * S, cy + math.sin(r) * 4 * S), (cx + math.cos(r) * 12 * S, cy + math.sin(r) * 12 * S)], fill=c, width=2 * S)
    d.line([(12 * S, 44 * S), (cx - 4 * S, cy + 4 * S)], fill=(220, 220, 220), width=3 * S)
    for (x, y) in [(10, 10), (50, 8), (52, 30), (20, 22), (46, 40)]:
        d.rectangle([x * S, y * S, x * S + 3 * S, y * S + 3 * S], fill=(140, 140, 140))
    save(im, "asat")


def glide():
    c = (232, 176, 58)
    im, d = base(c)
    d.arc([6 * S, 6 * S, 70 * S, 80 * S], 180, 270, fill=c, width=3 * S)
    d.polygon([(38 * S, 6 * S), (46 * S, 2 * S), (46 * S, 11 * S)], fill=c)
    d.line([(8 * S, 40 * S), (8 * S, 44 * S)], fill=c, width=3 * S)
    d.ellipse([4 * S, 38 * S, 14 * S, 46 * S], outline=(230, 90, 60), width=2 * S)
    save(im, "glide")


def handset():
    c = (76, 175, 122)
    im, d = base(c)
    d.arc([14 * S, 8 * S, 46 * S, 40 * S], 200, 340, fill=c, width=5 * S)
    d.rounded_rectangle([10 * S, 20 * S, 20 * S, 30 * S], 2 * S, fill=c)
    d.rounded_rectangle([40 * S, 20 * S, 50 * S, 30 * S], 2 * S, fill=c)
    d.line([(22 * S, 40 * S), (38 * S, 40 * S)], fill=(200, 210, 220), width=2 * S)
    save(im, "hotline")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (eye, wave, hook, glide, handset):
        f()
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))
