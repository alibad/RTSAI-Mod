#!/usr/bin/env python3
"""The original-country sounds must pass prepare-original-art.py's sound-only gate on the current rules.

A Mac build with --audio native never runs that gate, so a rules change can break it unseen until the next Windows release.
This runs the real generator and the real gate with the clips' names alone: no Red Alert 2 file is needed. About ten seconds.

    test-original-sounds.py [--webgame ../RTSAI-WebGame]
"""
import argparse, importlib, importlib.util, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--webgame', type=Path, default=root.parent / 'RTSAI-WebGame')
args = parser.parse_args()
sys.dont_write_bytecode = True
sys.path.insert(0, str(args.webgame.resolve() / 'tools'))
E = importlib.import_module('ea_originals')
spec = importlib.util.spec_from_file_location('prepare_original_art', Path(__file__).with_name('prepare-original-art.py'))
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)

with tempfile.TemporaryDirectory() as folder:
    content = Path(folder)
    manifest = (root / 'mods/rtsai/mod.yaml').read_text(encoding='utf-8')
    files = E.ModFiles(root, content)
    load = lambda section: [E.parse(files.path(path).read_text(encoding='utf-8')) for path in E._section(manifest, section)]
    raw = load('Rules')
    baseline = {key.lower(): value for key, value in E.merge(raw).items()}
    generator = E.Generator(root, content, target='native-render-only').plan()
    voices = importlib.import_module('ea_voices').VoiceGenerator(generator).plan()
    generator.generate()
    rules, _ = prepare.render_rules(generator, E, baseline, raw)
    voices.generate(voices.needed_clips(), [])
    sources = raw + [rules], load('Weapons'), load('Voices')
    prepare.sound_rules(voices, E, *sources)
    # The RA2 mode has fewer actors and weapons: its overlay leaves out the ones it lacks.
    ra2_manifest = (root / 'mods/rtsai-ra2/mod.yaml').read_text(encoding='utf-8')
    ra2_load = lambda section: [E.parse(files.path(path).read_text(encoding='utf-8')) for path in E._section(ra2_manifest, section)]
    ra2_sources = ra2_load('Rules') + [rules], ra2_load('Weapons'), ra2_load('Voices')
    names = lambda s: tuple({key.lower() for key in E.merge(part)} for part in s[:2])
    ra2 = prepare.sounds_for(voices, names(ra2_sources), names(sources))
    prepare.sound_rules(ra2, E, *ra2_sources)
    left_out = lambda kind: len(getattr(voices, kind)) - len(getattr(ra2, kind))
print(f'Original sounds: {len(voices.rules_nodes)} actors and {len(voices.weapon_nodes)} weapons differ from the native rules in sound alone; '
      f'the RA2 mode leaves out {left_out("rules_nodes")} actors and {left_out("weapon_nodes")} weapons it lacks.')
