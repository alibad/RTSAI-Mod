# The armed medium drone (template)

Added on 8 December 2026 from the real-world arsenal (`catalog/arsenal`, behaviour `armed-drone`): the Bayraktar TB2,
Mohajer-6, Wing Loong and MQ-9 kind of aircraft. **No unit has it yet**, so nothing in the game changes; it is a
template a new unit inherits.

## What the game had, and what this adds

The game's three drones (Kuzgun, Mohajer, Cloud) are called recon drones, but each carries a light missile. They hover
over the target and never run out, so one of them is a slow, steady gun in the sky.

`^R2ArmedDrone` (`mods/rtsai/modern-factions/common.yaml`) is the other kind, the one real armies fly:

- fixed wing, like the game's jets (the Harrier pattern), but slower than any of them;
- four missiles (`R2ArmedDroneMissile`), each about twice a recon drone's;
- then it flies home to an airfield, rearms and has to be sent out again;
- it sees as far as the recon drones (11 cells) and is as fragile (130 health).

So it plays as a strike with a rhythm: one trip is about one tank, and while it is away the enemy has time to move
or to bring up air defence.

## Measured

`py -3 tools/armed-drone.py measure --output <folder outside the repository>` plays three aircraft in the real engine,
without a window: each attacks a target 24 cells from its own airfield for three minutes, and is sent out again
whenever it sits rearmed at home (8 December 2026).

| Aircraft | First hit | Damage a minute | Magazine | From empty to the next hit | Times rearmed |
|---|---:|---:|---:|---:|---:|
| Armed drone (stand-in for the template) | 9 s | 770 | 4 | 29 s | 5 |
| Recon drone (Kuzgun, in the game today) | 7 s | 620 | none: never runs out | | 0 |
| Jet (F-15, in the game today) | 6 s | 600 | 2 | 18 s | 9 |

At this distance the armed drone delivers about a quarter more than the F-15's strike or the hovering drone. It pays
for that with the half minute it is away after every four shots, with a little over half the F-15's speed (150
against 270), and with about half its health (130 against 240). Farther from its airfield it delivers less; the hovering drone does not care about distance.

The numbers are a starting point for the first unit that uses the template, not a balance decision.

A film of the rhythm (out, four missiles, home, rearm, out again) is in the Review inbox, front "arsenal": the
template's numbers on the Harrier's body. The first unit made for it, a Bayraktar TB2 draft from the Forge, plays
exactly these numbers in the engine (`D:\Generated\RTSAI\arsenal-drafts-20261208\engine-check.md`).

## Giving it to a unit

```yaml
r2example:
	Inherits: orca
	Inherits@ARMEDDRONE: ^R2ArmedDrone
	Tooltip:
		Name: ...
	Buildable:
		Prerequisites: ~faction.<id>, gaairc, radar
	Valued:
		Cost: 1100
	RenderSprites:
		Image: r2example
	SpawnActorOnDeath:
		Actor: r2examplehusk
```

Both lines are needed: the template is a mix-in on top of the Harrier (`orca`). A template must never inherit a
unit itself: the engine's quick loader for a map's own rules reads only `Player`, `World` and `^` templates, so a
template that inherits a unit silently resets the lobby settings of every map that has its own rules
(`tools/arsenal.py check` and both measuring tools now fail on it).

It needs an airfield to rearm at (`gaairc` or `amradr`, as the jets do). A new unit follows the usual path: a record
in the arsenal, the owner's yes on the Arsenal wall, a model, and the Experimental list before any build menu
(`catalog/arsenal/README.md`).
