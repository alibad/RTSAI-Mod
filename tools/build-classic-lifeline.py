"""Pack Lifeline Road for the Classic pack: missions/red-sea-2026/hodeidah-lifeline -> the engine's
mods/ra/maps/hodeidah-lifeline-2026.oramap (the old mission's name, so finished missions stay finished).

  python3 tools/build-classic-lifeline.py [--engine ../OpenRA] [--out file.oramap]

The preview is drawn from the map itself. The package is the same bytes on every run.
"""
import argparse, io, re, struct, zipfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'missions/red-sea-2026/hodeidah-lifeline'
FILES = ['briefing.md', 'hodeidah-lifeline.lua', 'map.bin', 'map.ftl', 'map.yaml', 'rules.yaml']
COLORS = {'Clear': (196, 160, 104), 'Rough': (170, 132, 84), 'Road': (150, 118, 82), 'Rock': (96, 74, 54), 'Water': (56, 92, 122),
          'River': (56, 92, 122), 'Beach': (212, 186, 134), 'Tree': (92, 100, 58), 'Wall': (110, 100, 90)}


def preview(tileset):
    """One pixel a cell inside the map's bounds, with the relief road and Orion's three roadblocks marked."""
    data = (SOURCE / 'map.bin').read_bytes()
    _, width, height = struct.unpack('<BHH', data[:5])
    tiles = struct.unpack('<I', data[5:9])[0]
    types = {int(m[1]): {int(i): t for i, t in re.findall(r'\n\t\t\t(\d+): (\w+)', m[2])}
             for m in re.finditer(r'\tTemplate@(\d+):(.*?)(?=\n\tTemplate@|\Z)', tileset.read_text(encoding='utf-8').replace('\r\n', '\n'), re.S)}
    image = Image.new('RGB', (width, height))
    for x in range(width):
        for y in range(height):
            kind, index = struct.unpack_from('<HB', data, tiles + 3 * (x * height + y))
            image.putpixel((x, y), COLORS.get(types.get(kind, {}).get(index, 'Clear'), COLORS['Clear']))
    places = {m[1]: (int(m[2]), int(m[3])) for m in re.finditer(r'\n\t(\w+): \w+\n\t\tLocation: (\d+),(\d+)', (SOURCE / 'map.yaml').read_text(encoding='utf-8'))}
    draw = ImageDraw.Draw(image)
    road = ['PortEntry', 'PortGate', 'ShoreRoad', 'FordRoad', 'HillRoad', 'PassRoad', 'GateRoad', 'AidPoint']
    draw.line([places[name] for name in road], fill=(240, 196, 92), width=2)
    for name, color in [('PortEntry', (250, 240, 214)), ('AidPoint', (250, 240, 214)), ('CoastRadar', (92, 200, 190)),
                        ('FordGun', (214, 62, 48)), ('PassGun', (214, 62, 48)), ('GateGun', (214, 62, 48))]:
        x, y = places[name]
        draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=color)
    out = io.BytesIO()
    image.crop((1, 1, width - 1, height - 1)).save(out, 'PNG')
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--engine', type=Path, default=ROOT.parent / 'OpenRA')
    ap.add_argument('--out', type=Path)
    opt = ap.parse_args()
    out = opt.out or opt.engine / 'mods/ra/maps/hodeidah-lifeline-2026.oramap'
    files = {name: (SOURCE / name).read_bytes() for name in FILES}
    files['map.png'] = preview(opt.engine / 'mods/ra/tilesets/desert.yaml')
    with zipfile.ZipFile(out, 'w') as package:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 23, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            package.writestr(info, data)
    print(f'{out}: {out.stat().st_size} bytes')


if __name__ == '__main__':
    main()
