# RTS AI 0.4.0-alpha.7 — thirteen modern factions, and a Windows fix

**If alpha.6 did not start on your PC, try this one.** Alpha.6 left out Microsoft C++ files that some PCs do not have.
This version brings them.

## What's new since 0.4.0-alpha.6

- **Six new modern factions in the RTS game**: USA, Poland, Orchid Shield, the Russian Federation, Ukraine and the
  Directorate. That makes thirteen.
- **A signature superweapon** for each of the first seven modern factions.
- **An orbital layer in the RTS game**: launch pads on the maps, satellites and interceptors. AI players use them too.
- **New project-made voices** for the modern factions.
- **Lifeline Road**, a rewritten mission, in the Classic and RTS campaigns.
- **Clearer battles**: units draw in front of the ground they stand on, defences play their firing animation, and big
  shells explode at Red Alert 2 size.
- **Fixes**: Ukraine's drones have their pictures in the RA2 game and the Library. Four modern ships no longer use an
  older ship's explosion.

## Install

Download the **setup EXE**, or the **portable ZIP** if you do not want to install. This alpha is **unsigned**, so Windows
SmartScreen will warn you. SHA-256 checksums are published for both files.

No AI is the safe first choice. Full local AI needs an optional model download (about 1.8 GB) and suitable hardware.

**Saved games from alpha.6 are not listed at first**, because each version keeps its own save folder. To carry one over,
copy its `.orasav` file from `%APPDATA%\OpenRA\Saves\rtsai\0.4.0-alpha.6\` into
`%APPDATA%\OpenRA\Saves\rtsai\0.4.0-alpha.7\` (create the folder if it is not there).

## Tested on the build PC

- Install, a bot skirmish in each of the three games, then uninstall. The games' own screenshots show a normal picture.
- The installed Library loaded the Microsoft C++ files from its own folder.
- 810 original-country image bindings load, and the modern ones are unchanged.

## Not tested

- A fresh Windows install, the portable ZIP, and the local AI, microphone and voice in this version.
- A match with each modern faction on Windows. The RTS skirmish was China against Iran.

## Known issue

In the start-up notice, the button covers the end of a line. The full line is: "EA has not endorsed and does not support
this product."

Red Alert 2's art and sounds are © Electronic Arts, used under EA's Command & Conquer modding guidelines. RTS AI is free
and non-commercial. EA has not endorsed and does not support this product. No owned copy of Red Alert 2 is needed.

Build input: mod `5fdbeb7`; engine `f6fc97b3631a5fdd95b590379139b1b4439cc883`; art and sound generator RTSAI-WebGame
`4a75470` (`BUILD-INPUTS.json` beside the downloads).

Website: https://rtsai.net · Browser: https://rtsai.net/play/
