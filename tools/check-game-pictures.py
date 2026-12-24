#!/usr/bin/env python3
"""Check that the game drew something: its own screenshots under a support folder must exist and not be one flat colour.

The game takes them itself when RTSAI_TEST_SCREENSHOTS names seconds after the start ("8,60"), straight from what it drew,
so a locked screen or a graphics driver that hides windows from other programs does not matter. Needs Pillow.

    check-game-pictures.py SUPPORT_FOLDER
"""
import sys
from pathlib import Path
from PIL import Image, ImageStat

pictures = sorted(Path(sys.argv[1], 'Screenshots').rglob('*.png'))
if not pictures:
    sys.exit('The game saved no screenshot of its own.')
flat = 0
for path in pictures:
    with Image.open(path) as image:
        spread = ImageStat.Stat(image.convert('L')).stddev[0]
    flat += spread < 4
    print(f"{'EMPTY' if spread < 4 else 'drawn'} {path} (contrast {spread:.1f})")
sys.exit(1 if flat else 0)
