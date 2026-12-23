# Lifeline Road: the Classic pack's source

The second Red Sea chapter as an original Red Alert (Classic pack) mission, written on 23 December 2026 to replace the
old Hodeidah Lifeline, where a Saudi AI attacked a clinic and aid convoys. The coast is fictional and the opponent is
Orion Group. Orion closes the aid road with three roadblocks and never fires on civilians, who cannot be hurt; what the
player can lose is time.

Build the package into the engine after any change here, then commit it in the OpenRA repository:

```sh
python3 tools/build-classic-lifeline.py --engine ../OpenRA
```

The package keeps the file name `hodeidah-lifeline-2026.oramap`, so the mission lists and players' finished missions
still match. Its preview is drawn from the map's own terrain.

The web and desktop campaigns have their own version of the chapter (`lifeline_road()` in
`RTSAI-WebGame/tools/prepare-content.py`). They take only this folder's terrain (`map.bin`) and the position of its
construction yard, also for *Lights in the Water*.

Force composition, routes, positions, timing and outcomes are fiction.
