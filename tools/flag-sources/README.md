# Native flag sources

`korea.svg`, `cuba.svg`, `libya.svg` and `iraq.svg` are byte-for-byte copies of the approved browser flags in `RTSAI-WebGame/web/public/flags`. They use flag-icons under the adjacent MIT licence. `lebanon.svg` is the flag-icons national flag the `lebanon` region showed until 6 December 2026; the region now shows the Cedar Guard emblem drawn by `tools/identity-flags.py` (see `docs/art-provenance.md`), so the file is no longer shipped.

Import the four formerly abbreviated native flags, preserving every other atlas pixel:

```sh
python companion/scripts/build-levant-flags.py
```

Imports require Pillow and `rsvg-convert`. Local verification only requires Pillow:

```sh
python companion/scripts/build-levant-flags.py --check
python tools/test-faction-flags.py
python companion/scripts/build-levant-flags.py --check --installed-app "/path/to/RTS AI.app" --receipt /tmp/native-flags.json
```

`native-imports.json` seals the native faction regions (the nine countries, the modern factions and the three doctrine-family random pools) at all three densities, source SVG hashes and all pixels outside the four imported regions. Changed, blank and old abbreviation tiles fail the check. The importer retains the existing atlas dimensions and every other tile.

After a reviewed change to a code-drawn tile (a new faction, a repainted emblem), seal it without an SVG renderer; this refuses if an imported flag or its source changed:

```sh
python companion/scripts/build-levant-flags.py --reseal
```
