# Missile defence (pilot)

Started on 8 December 2026 as the first behaviour built from the real-world arsenal (`catalog/arsenal`, behaviour
`interceptor`). Until now the game's air-defence units shot only at aircraft. With this layer they also shoot down
rockets and missiles that come near them, the way Iron Dome, Patriot, Siper, HQ-9 and a warship's close-in gun do.

**It is switched off.** The layer is in the game's files, but its switch is off and hidden from the lobby, so every
game plays exactly as before (measured: see "Proof that the tested game is unchanged"). Turning it on is the owner's
call.

## What a player sees

A rocket or missile flies toward a defended spot. The defender fires a fast white streak at it; there is a flash and a
grey puff in the air, and the rocket is gone. A defender fires a short volley and then reloads, so:

- one launcher against one shield: almost everything is stopped;
- three launchers at once: most of it gets through;
- a second shield, or killing the launchers, is the answer to a big salvo.

## Who stops what

| Class | Stops | Reach | Per volley | Reload | Units |
|---|---|---:|---:|---:|---|
| Area | ballistic, cruise | 9 cells | 2 | 6 s | Patriot Battery, Siper, Skyshield Battery, Raad AA Site, Typhon Launcher |
| Point | rockets, cruise, drones | 6 cells | 4 | 4.8 s | Mobile Air Shield, Mobile Air Defense System, Gokkalkan, Mantis, Raad, SAN Counter-Drone Battery |
| Layered | all four | 8 cells | 4 | 5.2 s | Interceptor Battery |
| Close-in | cruise, rockets, drones | 4 cells | 3 | 2.8 s | Shield Frigate, Al Riyadh Frigate, Marmara Frigate, Haiying Missile Corvette, Luyang Destroyer |

What can be intercepted (25 weapons): artillery rockets (Fajr, the rocket trucks, Homar), cruise and anti-ship
missiles (the coastal batteries, the missile boats, Tomahawk), ballistic missiles (Yemen's strike launcher, the
Mountain Salvo and Winter Hammer strikes) and the one-way drones the game draws as projectiles.

Left out on purpose: shells, anti-tank missiles, glide vehicles and glide bombs, the Ridge Barrage, and every
original Red Alert 2 unit (the Aegis Cruiser and the old Patriot site stay as they are).

`py -3 tools/missile-defense.py table` prints both lists from the files.

## Measured

`tools/missile-defense.py measure` plays every launcher against every class in the real engine, without a window:
a target, one or three launchers at their range, a spotter, and one defender beside the target, for 24 seconds.
The number is the share of the damage that was stopped (8 December 2026; small minus numbers are the game's own
scatter between two runs):

| Launcher | Threat | Launchers | Area | Point | Layered | Close-in |
|---|---|---:|---:|---:|---:|---:|
| Yemen strike launcher (r2ymlr) | ballistic | 1 | 100% | 0 | 100% | 0 |
| | | 3 | 67% | 0 | 100% | 0 |
| Iran coastal battery (r2coast) | cruise | 1 | 100% | 100% | 100% | 100% |
| | | 3 | 33% | 67% | 67% | 50% |
| Typhon Launcher (r2ustyphon) | cruise | 1 | 50% | 100% | 100% | 75% |
| | | 3 | 33% | 67% | 58% | 50% |
| Fajr rocket launcher (r2fajr) | rockets | 1 | 0 | 100% | 100% | 75% |
| | | 3 | 0 | 33% | 33% | 25% |
| Rocket volley truck (r2hzrockets) | rockets | 1 | 0 | 49% | 49% | 47% |
| | | 3 | 0 | 14% | 14% | 13% |
| Homar (r2plhomar) | rockets | 1 | 0 | 67% | 67% | 50% |
| | | 3 | 0 | 22% | 22% | 17% |

The full table (17 launchers, and each of the 17 defenders proven to intercept) is written to `results.md` in the
tool's output folder. Not measured: the Spiderweb Truck, which does not fire until its ability wakes it, and the
strategic strikes, which take minutes to charge.

### Proof that the tested game is unchanged

The same run with the switch off (`--switch off`, 183 trials, 8 December 2026): all 149 defenders stood beside
their targets and stopped nothing. For 14 of the 17 launchers the damage was identical, to the point, with and without
a defender. The other three (the two Cedar Guard rocket trucks and China's Longbow) fire rockets that scatter at
random: their damage moves up and down by up to 13% from one run to the next, with or without a defender, and it
moved the same way here in both directions. `py -3 tools/missile-defense.py check` prints the switch's state on every
run ("switch off by default, hidden in the lobby").

## Try it

- **Test map:** "Missile Shield Test: Twin Fords" (`mods/rtsai/orbital/maps/missile-shield-twin-fords`). The switch
  is on and locked there. Each player starts with an Interceptor Battery and a Patriot at home, a tank squad with a
  Mobile Air Shield and a Typhon at the fords, and rocket, ballistic and coastal launchers behind them.
- **Clips:** three short films are in the Review inbox (front "arsenal"): a shield that holds, the same shield
  saturated, and a Patriot against ballistic missiles. They were filmed on the live page with the live data plus this
  layer, without releasing anything (RTSAI-WebGame `tools/battle-clips.mjs --pack`).

## Turning it on (owner's call)

In `mods/rtsai/modern-factions/missile-defense.yaml`, the `LobbyPrerequisiteCheckbox@MISSILEDEFENSE` block:

- `Enabled: True` makes it part of every game;
- `Visible: True` instead shows it in the lobby as an option ("Missile defence (prototype)").

Either one changes how matches play, so it goes out with a normal /play release and its checks.

## How it is built

- `missile-defense.yaml`: the switch, four templates (`^R2MissileDefenseArea`, `Point`, `Layered`, `CloseIn`), and
  one line per unit that takes part. Each template gives the unit a second armament, `intercept`, outside its normal
  attack, so it aims and fires at aircraft exactly as before.
- `missile-defense-weapons.yaml`: the four interceptor weapons, and one line per interceptable weapon giving its
  class (`PointDefenseType: Rocket | Cruise | Ballistic | Drone`).
- The engine part already existed (`OpenRA.Mods.Common` `PointDefense` and `ProjectileInterception`); nothing in the
  engine was changed.
- **One trap, guarded by the check:** every interceptor armament needs `FireDelay: 1`. The engine asks for an
  interception from inside the incoming missile's own tick; an interceptor launched in that same instant is added to
  the list of projectiles the engine is walking through, and the game stops ("Collection was modified"). With the
  one-tick delay it is launched from the unit's own tick. A fix in the engine itself would be to add the projectile
  at the end of the frame; not done, to keep the engine untouched.

## Adding a unit or a weapon

- A new air-defence unit: add `Inherits@MISSILEDEFENSE: ^R2MissileDefense<Class>` under its name in
  `missile-defense.yaml` (a building also inherits `^R2MissileDefenseSite`).
- A new rocket or missile: add its name and class to `missile-defense-weapons.yaml`.
- Then: `py -3 tools/missile-defense.py check`, the mod's lint, and `measure --only <unit>` for the numbers.

```sh
py -3 tools/missile-defense.py check                      # files agree with the game; prints the switch's state
py -3 tools/missile-defense.py table                      # who stops what, who fires what
py -3 tools/missile-defense.py measure --output <folder outside the repository>            # about 10 minutes
py -3 tools/missile-defense.py measure --switch off --output <the same folder>             # the proof run
```
