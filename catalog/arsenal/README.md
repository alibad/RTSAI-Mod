# The real-world arsenal

What real armies field today, and which game unit stands for which real system. It keeps the game's units tied to
real hardware, shows what is missing, and lets a newly unveiled system become a unit by adding a record, a behaviour
and a model. Owner request of 3 and 8 December 2026.

The game stays fiction: real hardware, a fictional war. The story rules in `docs/story-bible.md` hold (no real nation
is a villain, two real nations never share a battlefield in new content, generated art carries no flags, insignia or
lettering), and unit stories never retell real strikes.

## The files

| File | Holds |
|---|---|
| `systems/<country>.json` | One record per real system: what it is, its status with dated milestones, public size, how it looks small, free reference pictures, sources. `factions` names the game factions that draw on that country. |
| `links.json` | For every unit in `catalog/factions.json`: the real systems it stands for (`refs`), look-alikes to model from when there is no exact record (`near`), and how literal the unit is (`fidelity`). |
| `behaviours.json` | The reusable behaviours a system maps to (`game.archetype` in a record), whether the game has each one (`state`: ready, template, wire or build), the file its rules are in (`template`) and the template a unit inherits (`inherit`). The Forge installer gives a draft of a real system that template (RTSAI-Art `tools/forge/forge_arsenal_install.py`). |
| `pipeline.json` | Real systems on their way into the game, and the owner's yes or skip. A system with no entry is undecided. |

## The tool

`py -3 tools/arsenal.py <command>`:

| Command | Does |
|---|---|
| `check` | Validates every file against `catalog/factions.json`; exits 1 on an error. Warnings list research gaps. |
| `stats [--json]` | Coverage: units tied to a real system, systems in the game, gaps. |
| `images [--write] [--new]` | Checks every Wikimedia Commons picture against Commons; `--write` records its licence, author and thumbnail; `--new` asks only about pictures never checked (after a merge). Waits when Commons says it is asked too fast. |
| `merge FILE [--factions a,b] [--dry-run]` | Takes in a research file: new records are added, known ids replaced. Nothing is written if a record fails the check. |
| `link UNIT --fidelity F [--refs a,b] [--near a,b] [--note TEXT]` | Sets which real systems a unit stands for. |
| `decide SYSTEM STAGE [--faction ID] [--by NAME]` | Records the owner's answer for a system (`none` clears it). |
| `watch [--country ID] [--json] [--days N]` | The monthly watch: which countries are due a re-check, and each country's records in the order worth reading. |
| `watch --mark ID[,ID]` | A re-check found nothing to change: sets the country's `checked` date to today. |

The website shows all of it on the Arsenal wall in the admin's Story & Research workspace (`RTSAI-Web`,
`docs/arsenal.md`). Its bundled copy is refreshed with `npm run sync:arsenal` there; in the local app the wall reads
these files live and saves the owner's decisions and links straight back to `pipeline.json` and `links.json`.

## Fidelity

| Value | Meaning | Example |
|---|---|---|
| `real` | The unit carries the real system's name. | Karrar Battle Tank, Patriot Battery |
| `inspired` | Clearly one real system under a name of our own. | Bozkir Battle Tank is the Altay |
| `generic` | A type with no single real counterpart. `refs` may still name the closest real system. | Rifle Team |
| `fictional` | Invented for the story: heroes and the Obsidian Directorate. No `refs`; `near` may name a look reference. | Shadow One |

A `real` or `inspired` unit with no `refs` is a research gap: the check lists it as a warning until a record exists.

## A system record

```json
{
  "id": "turkey-tb2",
  "name": "Bayraktar TB2",
  "also": ["other names"],
  "maker": "Baykar",
  "class": "ucav",
  "domain": "air",
  "status": "combat-used",
  "milestones": [{"date": "2014-08", "what": "first flight"}],
  "what": "One or two plain sentences: what it is and does.",
  "size": {"length_m": 6.5, "width_or_span_m": 12.0, "height_m": 2.2, "note": "approx public figures"},
  "look": "How to recognise it at 32 to 64 pixels: shape, proportions, 3 to 5 signature parts, typical paint.",
  "game": {"role": "cheap armed drone", "archetype": "armed-drone", "counter": "what should beat it"},
  "images": [{"url": "https://commons.wikimedia.org/wiki/File:...", "license": "CC BY-SA 4.0", "what": "side view"}],
  "sources": [{"url": "https://...", "title": "...", "date": "2026-11-19"}],
  "confidence": "high",
  "newSince2024": false
}
```

- `id` is `<country>-<short-name>`, lowercase with dashes, and never changes once a unit links to it.
- `class`: soldier, robot-ground, mbt, ifv, apc, mrap, light-vehicle, spg, mlrs, ballistic-missile, cruise-missile,
  hypersonic, sam, c-ram, laser, ew, aps, fighter, strike-aircraft, bomber, attack-helicopter, transport, uav, ucav,
  loitering-munition, fpv, carrier, warship, fast-attack-craft, usv, uuv, submarine, landing-ship, radar, other.
- `domain`: land, air, sea, undersea. `status`: in-service, combat-used, testing, unveiled, announced, cancelled.
- `game.archetype` is an id in `behaviours.json`.
- Dates are `YYYY`, `YYYY-MM` or `YYYY-MM-DD`. Every record needs at least one source with a date.
- `confidence`: high, medium or low. Say what is unclear in `what`.

## Rules for the research

- Public, encyclopedic information only: official releases, reputable defence press, Wikipedia for stable facts.
  Nothing operational, and nothing about building or modifying weapons.
- Neutral and factual. Combat use is a dated fact, never celebrated.
- Pictures are Wikimedia Commons file pages or US government public-domain pages, with the licence seen on the page.
  Never invent a file name. Reference pictures are for modelling; only free-licensed ones, with credit, may be shown.
- Set `checked` in the country file to the date the records were last verified.

## How a new system becomes a unit

1. Add its record to `systems/<country>.json` (the monthly watch does this, or anyone by hand).
2. It shows on the Arsenal wall as "not in the game", with a suggested faction, behaviour and art route.
3. The owner answers it on the Arsenal wall (yes, skip or park). Yes adds a `pipeline.json` entry with
   `stage: approved`.
4. The model is fitted to the record (`size`, `look`) and passes the likeness check: `modelled`.
5. It gets its behaviour template and plays in the Studio and the Battle simulator's Experimental list: `drafted`.
   Drafts never enter a faction's build menu on their own (owner, 22 November 2026).
6. When the owner keeps it, it becomes a unit in `catalog/factions.json`, its link goes into `links.json`, and the
   pipeline entry becomes `in-game`.

A pipeline entry: `"turkey-tb3": {"stage": "approved", "faction": "turkey", "unit": null, "date": "2026-12-08", "by": "owner", "note": ""}`.
Stages: `approved`, `modelled`, `drafted`, `in-game`, `skipped`, `parked`.

## The monthly watch

Real arsenals change every month: a prototype enters service, a new drone is unveiled, a system is used for the first
time. The watch keeps the records true without anyone having to remember. A scheduled task in the owner's Claude app
("Arsenal monthly watch", the 8th of every month) runs these steps; anyone can run them by hand.

1. `py -3 tools/arsenal.py watch` lists the countries that are due: a country is due once its `checked` date is 27
   days old.
2. For each due country, `watch --country ID` gives its records in reading order: the ones whose status is still
   moving (announced, unveiled, testing) first, then the ones a game unit stands for, then the rest. Re-read each
   record's sources and look for news since `checked`: a status that moved, a new dated milestone, a new system.
3. What changed goes into a research file that holds only the changed and the new records, outside the repository
   (`D:\Generated\RTSAI\arsenal-watch-<date>\<country>.json`). `merge FILE --dry-run` shows what it would do.
4. The run reports the changes, one line each: what changed, the dated source, and the game unit it touches, if any.
   **It commits nothing.** The owner says yes or no to each change.
5. On a yes: `merge` the approved records, `images --write --new`, `check`, commit and push here; then
   `npm run sync:arsenal` in `RTSAI-Web` (committed there; pushing that repository deploys the site, so it waits for
   the owner).
6. Countries where nothing changed: `watch --mark id,id` sets their `checked` date, in the same commit.

The watch only ever touches the records. A change to a unit, a behaviour or a model is a separate decision, made on
the Arsenal wall.
