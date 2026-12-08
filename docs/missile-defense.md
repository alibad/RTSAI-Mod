# Missile defence (pilot)

Started on 8 December 2026 as the first behaviour built from the real-world arsenal (`catalog/arsenal`, behaviour
`interceptor`). Until now the game's air-defence units shot only at aircraft. With this layer they also shoot down
rockets and missiles that come near them, the way Iron Dome, Patriot, Siper, HQ-9 and a warship's close-in gun do.
The same day it grew three more pieces from the arsenal: a laser (`laser-defense`), a tank's active protection
(`aps`) and a jammer that matters (`ew-jammer`). Those three are templates: measured, but no unit has them yet.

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
| Beam | rockets, drones | 5 cells | 1 | 1.2 s | none yet (a laser such as Iron Beam) |
| Active protection | anti-tank missiles | 1.5 cells | 2 | 14 s | none yet (a tank's Trophy-type system) |
| Jammer | every missile, by chance | 7 cells | no magazine | none | none yet (a Krasukha or Koral) |

What can be intercepted (36 weapons): artillery rockets (Fajr, the rocket trucks, Homar), cruise and anti-ship
missiles (the coastal batteries, the missile boats, Tomahawk), ballistic missiles (Yemen's strike launcher, the
Mountain Salvo and Winter Hammer strikes), the one-way drones the game draws as projectiles, and, for active
protection only, the 11 anti-tank missiles and RPGs.

Left out on purpose: shells, glide vehicles and glide bombs, the Ridge Barrage, and every original Red Alert 2 unit
(the Aegis Cruiser and the old Patriot site stay as they are).

The three template classes:

- **Beam.** One shot every 1.2 seconds, no magazine, so it never runs dry, but it takes one rocket at a time: a
  salvo of four loses one or two. Nothing heavier than a rocket or a drone.
- **Active protection.** On the tank itself, for the missile aimed at it: two charges, then 14 seconds to reload.
  Half of what one anti-tank team fires is stopped; three teams at once overwhelm it.
- **Jammer.** It stops nothing outright: a missile inside its reach is thrown off course while it stays there.
  It cannot be saturated, and it cannot be relied on.

`py -3 tools/missile-defense.py table` prints both lists from the files.

## Measured

`tools/missile-defense.py measure` plays every launcher against every class in the real engine, without a window:
a target, one or three launchers at their range, a spotter, and one defender beside the target, for 24 seconds.
The number is the share of the damage that was stopped (8 December 2026, 629 trials; a dash is "not its class").

| Launcher | Threat | Launchers | Area | Point | Layered | Close-in | Beam | Active protection | Jammer |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Yemen strike launcher (r2ymlr) | ballistic | 1 | 100% | – | 100% | – | – | – | 46% |
| | | 3 | 67% | – | 100% | – | – | – | 17% |
| Iran coastal battery (r2coast) | cruise | 1 | 100% | 100% | 100% | 100% | – | – | 67% |
| | | 3 | 33% | 67% | 67% | 50% | – | – | 72% |
| Typhon Launcher (r2ustyphon) | cruise | 1 | 50% | 100% | 100% | 75% | – | – | 19% |
| | | 3 | 33% | 67% | 58% | 50% | – | – | 14% |
| Fajr rocket launcher (r2fajr) | rockets | 1 | – | 100% | 100% | 75% | 50% | – | 36% |
| | | 3 | – | 33% | 33% | 25% | 17% | – | 18% |
| Rocket volley truck (r2hzrockets) | rockets | 1 | – | 55% | 45% | 46% | 33% | – | 19% |
| | | 3 | – | 15% | 13% | 11% | 6% | – | 16% |
| Homar (r2plhomar) | rockets | 1 | – | 67% | 67% | 50% | 33% | – | 24% |
| | | 3 | – | 22% | 22% | 17% | 11% | – | 16% |
| TOW Emplacement (r2satow) | anti-tank | 1 | – | – | – | – | – | 50% | 17% |
| | | 3 | – | – | – | – | – | 17% | 37% |
| RPG Hunter (r2yrpg) | anti-tank | 1 | – | – | – | – | – | 57% | 86% |
| | | 3 | – | – | – | – | – | 57% | 93% |
| Bradley IFV (r2bradley) | anti-tank | 1 | – | – | – | – | – | 45% | 14% |
| | | 3 | – | – | – | – | – | 19% | 3% |

Averages over every launcher of a threat (one launcher, then three):

| Threat | Launchers measured | Area | Point | Layered | Close-in | Beam | Active protection | Jammer |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ballistic | 1 | 100%, 67% | – | 100%, 100% | – | – | – | 46%, 17% |
| cruise | 10 | 78%, 28% | 100%, 62% | 95%, 55% | 95%, 46% | – | – | 61%, 51% |
| rockets | 5 | – | 78%, 26% | 77%, 23% | 62%, 17% | 36%, 10% | – | 26%, 18% |
| anti-tank | 11 | – | – | – | – | – | 50%, 24% | 39%, 46% |

The jammer's share swings from 3% to 100% between launchers: it depends on how long a missile flies inside its reach
and on chance. Beam and Jammer were measured on stand-ins beside the target, Active protection on a tank that is
itself the target, against the damage the same tank takes without it.

The full table (28 launchers, and each of the 17 defenders proven to intercept) is written to `results.md` in the
tool's output folder. Not measured: the Spiderweb Truck, which does not fire until its ability wakes it, and the
strategic strikes, which take minutes to charge.

### The jammers the game already has do nothing measurable

China's Spectrum Relay and the Directorate's Glass Jammer already carry the engine's missile jamming (30% and 40%
within 5 cells), outside this layer and its switch. They were measured in the same run, in their own two columns:
they stop 0-2% of the damage, which cannot be told from the game's own scatter. A jammed missile wobbles for a few
ticks and still hits. Whether to make them matter is the owner's call: `^R2MissileJammer` shows what it takes
(7 cells and 75%; the effect is very steep, at 60% almost nothing changes and at 100% almost nothing gets through).

### Proof that the tested game is unchanged

The same run with the switch off (`--switch off`, 629 trials, 8 December 2026): every defender stood beside its
target and stopped nothing. For the 22 launchers of guided missiles (ballistic, cruise, anti-tank) the damage was
identical, to the point, with and without a defender, in every class of the layer. The five rocket launchers fire
rockets that scatter at random: their damage moves a few percent up or down from one trial to the next, with or
without a defender (up to 9% against the building; against a single tank, where one rocket more or less is a big
share, up to 31%), and it moved the same way here. `py -3 tools/missile-defense.py check` prints the switch's state
on every run ("switch off by default, hidden in the lobby").

The mod's lint is unchanged with the layer in place: 36 warnings (standalone), 35 (top-down), and the Classic pack's
count as before.

## Try it

- **Test map:** "Missile Shield Test: Twin Fords" (`mods/rtsai/orbital/maps/missile-shield-twin-fords`). The switch
  is on and locked there. Each player starts with an Interceptor Battery and a Patriot at home, a tank squad with a
  Mobile Air Shield and a Typhon at the fords, and rocket, ballistic and coastal launchers behind them.
- **Clips:** seven short films are in the Review inbox (front "arsenal"). Three of the layer itself: a shield that
  holds, the same shield saturated, and a battery against ballistic missiles. Four proposals on stand-in units: a
  laser on the Gokkalkan, active protection on the Bozkir, the jammer on the Spectrum Relay, and the armed drone on
  the Harrier's body. They were filmed on the live page with the live data plus these rules, without releasing
  anything (RTSAI-WebGame `tools/battle-clips.mjs --pack`; the recipes are kept in
  `D:\Generated\RTSAI\missile-defense-20261208`).
- **Filming a new unit's own art** is not possible that way: the public page draws from sprite sheets baked for the
  live data. A draft with its own model needs a data build first.

## Turning it on (owner's call)

In `mods/rtsai/modern-factions/missile-defense.yaml`, the `LobbyPrerequisiteCheckbox@MISSILEDEFENSE` block:

- `Enabled: True` makes it part of every game;
- `Visible: True` instead shows it in the lobby as an option ("Missile defence (prototype)").

Either one changes how matches play, so it goes out with a normal /play release and its checks.

## How it is built

- `missile-defense.yaml`: the switch, the templates (`^R2MissileDefenseArea`, `Point`, `Layered`, `CloseIn`, `Beam`,
  `^R2ActiveProtection`, `^R2MissileJammer`), and one line per unit that takes part. An intercepting template gives
  the unit a second armament, `intercept`, outside its normal attack, so it aims and fires at aircraft exactly as
  before. The jammer has no armament: it is the engine's `JamsMissiles`, behind the same switch.
- `missile-defense-weapons.yaml`: the interceptor weapons, and one line per interceptable weapon giving its class
  (`PointDefenseType: Rocket | Cruise | Ballistic | Drone | AntiTank`).
- The engine part already existed (`OpenRA.Mods.Common` `PointDefense`, `ProjectileInterception`, `JamsMissiles`);
  nothing in the engine was changed.
- **Trap one, guarded by the check:** every interceptor armament needs `FireDelay: 1`. The engine asks for an
  interception from inside the incoming missile's own tick; an interceptor launched in that same instant is added to
  the list of projectiles the engine is walking through, and the game stops ("Collection was modified"). With the
  one-tick delay it is launched from the unit's own tick. A fix in the engine itself would be to add the projectile
  at the end of the frame; not done, to keep the engine untouched.
- **Trap two, guarded by the check and by the measuring tools:** a `^` template may only inherit other templates,
  never a unit. The engine reads a map's own `Player` and `World` rules with a quick loader that keeps only `Player`,
  `World` and `^` nodes. A template that inherits a unit makes that loader fail on every map that has its own rules,
  and the map's lobby settings silently fall back to the defaults. On 8 December 2026 a new template that inherited
  the Harrier switched this whole layer off in the test map that way, and the lint did not see it. A template that
  needs a unit's rules is a mix-in instead: the unit inherits the unit and the template (see `docs/armed-drone.md`).
- Active protection needs an armed vehicle (an interceptor is an armament, and an armament needs an attack trait).

## Adding a unit or a weapon

- A new air-defence unit: add `Inherits@MISSILEDEFENSE: ^R2MissileDefense<Class>` under its name in
  `missile-defense.yaml` (a building also inherits `^R2MissileDefenseSite`). A tank with active protection inherits
  `^R2ActiveProtection`, a jammer `^R2MissileJammer`.
- A new rocket or missile: add its name and class to `missile-defense-weapons.yaml`.
- Then: `py -3 tools/missile-defense.py check`, the mod's lint, and `measure --only <unit>` for the numbers.

```sh
py -3 tools/missile-defense.py check                      # files agree with the game; prints the switch's state
py -3 tools/missile-defense.py table                      # who stops what, who fires what
py -3 tools/missile-defense.py measure --output <folder outside the repository>            # about half an hour
py -3 tools/missile-defense.py measure --switch off --output <the same folder>             # the proof run
```
