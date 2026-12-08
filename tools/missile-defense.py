#!/usr/bin/env python3
"""Missile defence (mods/rtsai/modern-factions/missile-defense*.yaml): check it, show it, measure it.

    python tools/missile-defense.py check              # every name exists, kinds match, manifests list the files
    python tools/missile-defense.py table [--json]     # who stops what, and which units fire what
    python tools/missile-defense.py measure --engine ../OpenRA --output <scratch folder>

``measure`` plays a headless game on a disposable copy of the blank map (written into the scratch folder's own
support directory; nothing is linked or copied into this repository). Every launcher that fires an interceptable
rocket or missile shoots at a huge-health target, alone and three together, with no defender and with one defender
of each class beside the target. It reports how much of the damage each class stopped. ``--switch off`` plays the
same trials with the lobby switch off: nothing may be stopped.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mods" / "rtsai"
RULES = MOD / "modern-factions" / "missile-defense.yaml"
WEAPONS = MOD / "modern-factions" / "missile-defense-weapons.yaml"
TEXT = MOD / "modern-factions" / "missile-defense.ftl"
LUA = ROOT / "tools" / "missile-defense.lua"
MANIFESTS = ("rtsai", "rtsai-topdown", "rtsai-classic")
LAYER = ("ra2|modern-factions/missile-defense.yaml", "ra2|modern-factions/missile-defense-weapons.yaml",
         "ra2|modern-factions/missile-defense.ftl")
CLASSES = {"^R2MissileDefenseArea": "Area", "^R2MissileDefensePoint": "Point", "^R2MissileDefenseLayered": "Layered",
           "^R2MissileDefenseCloseIn": "Close-in", "^R2MissileDefenseBeam": "Beam", "^R2ActiveProtection": "Active protection"}
# One unit stands for its class in the measurements.
REPRESENTATIVE = {"Area": "r2sapatriot", "Point": "r2ilshield", "Layered": "r2ilbattery", "Close-in": "r2ilfrigate"}
# Classes that no unit has yet. They are measured through stand-ins that exist only in the disposable test map:
# a Grizzly tank with the laser beside the target, and a tank as the target that carries the active protection itself
# (it only reaches a cell and a half, so it protects its own vehicle, not a neighbour two cells away). The engine
# lets only an armed unit carry an interceptor, so the stand-ins are tanks; the tank target has its own undefended
# baseline, because a missile does different damage to a tank than to the usual target.
TEMPLATE_ONLY = {"Beam": "^R2MissileDefenseBeam", "Active protection": "^R2ActiveProtection"}
# The layer's jammer template (no unit has it yet), measured through a stand-in like the two classes above.
JAMMER_TEMPLATE = "^R2MissileJammer"
# The game's own jammers (JamsMissiles in the rosters; not part of this layer and not behind its switch), measured
# beside the classes so the two kinds of protection can be compared.
JAMMERS = {"Glass Jammer": "r2dirjammer", "Spectrum Relay": "r2spectrum"}
# One launcher per threat class for the every-defender proof.
SAMPLE = {"Rocket": "r2fajr", "Cruise": "r2coast", "Ballistic": "r2ymlr"}
TICKS_PER_SECOND = 25


# ---------------------------------------------------------------- MiniYAML, as far as these checks need it

def parse(path: Path) -> list:
    """[key, value, children] nodes of a MiniYAML file (tabs for depth, # comments)."""
    root: list = []
    stack = [(-1, root)]
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        depth = len(raw) - len(raw.lstrip("\t"))
        key, _, value = text.partition(":")
        node = [key.strip(), value.split(" #")[0].strip(), []]
        while stack[-1][0] >= depth:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((depth, node[2]))
    return root


def merge(into: list, nodes: list) -> None:
    for key, value, children in nodes:
        if key.startswith("-"):
            into[:] = [n for n in into if n[0] != key[1:]]
            continue
        hit = next((n for n in into if n[0] == key), None)
        if hit is None:
            into.append([key, value, json.loads(json.dumps(children))])
        else:
            if value:
                hit[1] = value
            merge(hit[2], children)


def manifest_files(section: str, manifest: str = "rtsai") -> list[str]:
    text = (ROOT / "mods" / manifest / "mod.yaml").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    found = re.search(rf"^{section}:\n((?:\t[^\n]*\n)+)", text, re.MULTILINE)
    return [line.strip() for line in found.group(1).splitlines()] if found else []


def load(section: str, skip: tuple[str, ...] = ()) -> dict[str, list]:
    """Every top-level node of the standalone manifest's section, merged across files in manifest order."""
    top: dict[str, list] = {}
    for entry in manifest_files(section):
        if not entry.startswith("ra2|") or entry in skip:
            continue
        path = MOD / entry.split("|", 1)[1]
        if path.is_file():
            for key, _, children in parse(path):
                merge(top.setdefault(key, []), children)
    return top


def resolve(top: dict[str, list], name: str, seen: tuple[str, ...] = ()) -> list:
    out: list = []
    own = top.get(name, [])
    for key, value, _ in own:
        if key.split("@")[0] == "Inherits" and value not in seen:
            merge(out, resolve(top, value, seen + (name,)))
    merge(out, [n for n in own if n[0].split("@")[0] != "Inherits"])
    return out


def field(nodes: list, key: str, default: str = "") -> str:
    return next((n[1] for n in nodes if n[0] == key), default)


def child(nodes: list, key: str) -> list:
    return next((n[2] for n in nodes if n[0] == key), [])


def cells(text: str) -> float:
    found = re.match(r"(\d+)c(\d+)", text or "")
    return int(found.group(1)) + int(found.group(2)) / 1024 if found else 0.0


# ---------------------------------------------------------------- the layer

def layer() -> dict:
    rules, weapons = parse(RULES), parse(WEAPONS)
    templates = {}
    for key, _, children in rules:
        if key in CLASSES:
            templates[CLASSES[key]] = {"weapon": field(child(children, "Armament@INTERCEPT"), "Weapon"),
                                       "fire_delay": int(field(child(children, "Armament@INTERCEPT"), "FireDelay", "0")),
                                       "stops": [t.strip() for t in field(child(children, "PointDefense"), "PointDefenseTypes").split(",")]}
    defenders = {}
    for key, _, children in rules:
        if key.startswith("^") or key == "Player":
            continue
        inherits = [value for k, value, _ in children if k.split("@")[0] == "Inherits"]
        cls = next((CLASSES[i] for i in inherits if i in CLASSES), None)
        defenders[key] = {"class": cls, "site": "^R2MissileDefenseSite" in inherits}
    interceptors, tags = {}, {}
    own = {key: children for key, _, children in weapons}
    for key, children in own.items():
        if key.startswith("^"):
            continue
        tag = field(child(children, "Projectile"), "PointDefenseType")
        if tag:
            tags[key] = {"class": tag, "kind": field(children, "Projectile")}
        else:
            resolved = resolve(own, key)
            interceptors[key] = {"reach": cells(field(resolved, "Range")), "volley": int(field(resolved, "Burst", "1")),
                                 "reload": int(field(resolved, "ReloadDelay", "0"))}
    switch = child(next((c for k, _, c in rules if k == "Player"), []), "LobbyPrerequisiteCheckbox@MISSILEDEFENSE")
    jam = next((n[2] for k, _, c in rules if k == JAMMER_TEMPLATE for n in c if n[0].split("@")[0] == "JamsMissiles"), None)
    jammer = {"reach": cells(field(jam, "Range")), "chance": int(field(jam, "Chance", "100")),
              "requires": field(jam, "RequiresCondition")} if jam else None
    for key in defenders:
        defenders[key]["jammer"] = any(k.split("@")[0] == "Inherits" and v == JAMMER_TEMPLATE
                                       for name, _, c in rules if name == key for k, v, _ in c)
    return {"templates": templates, "defenders": defenders, "interceptors": interceptors, "tags": tags, "jammer": jammer,
            "switch": {"enabled": field(switch, "Enabled") == "True", "visible": field(switch, "Visible", "True") == "True"}}


def game() -> tuple[dict, dict]:
    """The game's weapons and actors without this layer."""
    return load("Weapons", skip=LAYER), load("Rules", skip=LAYER)


def carriers(actors: dict[str, list], tags: dict) -> dict[str, list[dict]]:
    """Buildable units that fire an interceptable weapon: {actor: [{weapon, class}]}."""
    out: dict[str, list[dict]] = {}
    for name in actors:
        if name.startswith("^"):
            continue
        resolved = resolve(actors, name)
        if not child(resolved, "Buildable") or not any(n[0].startswith("Attack") and n[0] != "AttackMove" for n in resolved):
            continue
        fired = [field(n[2], "Weapon") for n in resolved if n[0].split("@")[0] == "Armament"]
        hits = [{"weapon": w, "class": tags[w]["class"]} for w in fired if w in tags]
        if hits:
            out[name] = hits
    return out


def columns() -> list[dict]:
    """What stands beside the target in each measured column: {name, defender, target}."""
    cols = [{"name": cls, "defender": unit, "target": "pdtarget", "baseline": "none"} for cls, unit in REPRESENTATIVE.items()]
    cols.append({"name": "Beam", "defender": "pdtest-beam", "target": "pdtarget", "baseline": "none"})
    cols.append({"name": "Active protection", "defender": "", "target": "pdtest-aps", "baseline": "none (tank)"})
    cols.append({"name": "Jammer", "defender": "pdtest-jammer", "target": "pdtarget", "baseline": "none"})
    cols += [{"name": name, "defender": unit, "target": "pdtarget", "baseline": "none"} for name, unit in JAMMERS.items()]
    return cols


BASELINES = [{"name": "none", "defender": "", "target": "pdtarget"}, {"name": "none (tank)", "defender": "", "target": "pdtest-tank"}]


def check() -> int:
    errors: list[str] = []
    data = layer()
    weapons, actors = game()
    for cls in CLASSES.values():
        template = data["templates"].get(cls)
        if not template or template["weapon"] not in data["interceptors"]:
            errors.append(f"class {cls}: no template or no interceptor weapon")
        elif template["fire_delay"] < 1:
            errors.append(f"class {cls}: the interceptor armament needs FireDelay: 1 or more (without it the game stops "
                          "the moment an interceptor is launched; see the note in missile-defense.yaml)")
    threat_classes = {t["class"] for t in data["tags"].values()}
    stopped = {s for t in data["templates"].values() for s in t["stops"]}
    for missing in sorted(threat_classes - stopped):
        errors.append(f"threat class {missing}: tagged on a weapon, but no defender class stops it")
    for unused in sorted(stopped - threat_classes):
        errors.append(f"threat class {unused}: a defender class stops it, but no weapon carries it")
    for name, tag in data["tags"].items():
        if name not in weapons:
            errors.append(f"{name}: tagged {tag['class']}, but the game has no such weapon")
            continue
        kind = field(resolve(weapons, name), "Projectile")
        if kind != tag["kind"]:
            errors.append(f"{name}: tagged as a {tag['kind']}, but the weapon's projectile is {kind or 'none'}")
        elif kind not in ("Missile", "Bullet"):
            errors.append(f"{name}: a {kind} cannot be intercepted (only Missile and Bullet projectiles can)")
    for name, defender in data["defenders"].items():
        if name not in actors:
            errors.append(f"{name}: given missile defence, but the game has no such unit")
            continue
        resolved = resolve(actors, name)
        if defender["class"] is None and not defender["jammer"]:
            errors.append(f"{name}: inherits no missile-defence class")
        if defender["class"] and not any(n[0].split("@")[0] == "Armament" for n in resolved):
            errors.append(f"{name}: has no weapon of its own (PointDefense needs an armed unit)")
        is_site = bool(child(resolved, "Building"))
        if is_site != defender["site"]:
            errors.append(f"{name}: {'a building must' if is_site else 'only a building may'} inherit ^R2MissileDefenseSite")
    for cls, actor in REPRESENTATIVE.items():
        if data["defenders"].get(actor, {}).get("class") != cls:
            errors.append(f"measurements use {actor} for {cls}, but it is not in that class")
    for cls in CLASSES.values():
        if cls not in REPRESENTATIVE and cls not in TEMPLATE_ONLY:
            errors.append(f"class {cls}: measurements have neither a unit nor a stand-in for it")
    for name, actor in JAMMERS.items():
        if actor not in actors or not any(n[0].split("@")[0] == "JamsMissiles" for n in resolve(actors, actor)):
            errors.append(f"measurements use {actor} as the {name}, but it does not jam missiles")
    jammer = data["jammer"]
    if not jammer:
        errors.append(f"{JAMMER_TEMPLATE}: missing, or it has no JamsMissiles")
    elif "missile-defense" not in jammer["requires"]:
        errors.append(f"{JAMMER_TEMPLATE}: its JamsMissiles must require the missile-defense condition (the switch)")
    # A template may only inherit templates. The engine reads a map's own Player and World rules with a quick loader
    # that keeps only Player, World and ^ nodes; a template that inherits a unit makes it fail on every map that has
    # its own rules, and their lobby settings silently fall back to the defaults. On 8 December 2026 that switched
    # this whole layer off in the test map (a new ^ template inherited the Harrier), and --check-yaml did not see it.
    for name, nodes in sorted(actors.items()):
        if name.startswith("^"):
            for key, value, _ in nodes:
                if key.split("@")[0] == "Inherits" and not value.startswith("^"):
                    errors.append(f"{name}: a template may only inherit templates, not the unit {value} (it breaks the "
                                  "lobby settings of every map with its own rules); make it a mix-in beside the unit")
    for manifest in MANIFESTS:
        text = (ROOT / "mods" / manifest / "mod.yaml").read_text(encoding="utf-8-sig")
        for entry in LAYER:
            if f"\t{entry}" not in text:
                errors.append(f"mods/{manifest}/mod.yaml does not list {entry}")
    if "checkbox-missile-defense" not in TEXT.read_text(encoding="utf-8"):
        errors.append("missile-defense.ftl has no checkbox-missile-defense text")
    for error in errors:
        print("error:", error)
    fired_by = carriers(actors, data["tags"])
    unfired = sorted(set(data["tags"]) - {h["weapon"] for hits in fired_by.values() for h in hits})
    switch = data["switch"]
    idle = sorted(cls for cls in data["templates"] if not any(d["class"] == cls for d in data["defenders"].values()))
    print(f"{len(data['defenders'])} defenders in {len(data['templates'])} classes ({len(idle)} with no unit yet: {', '.join(idle) or 'none'}); "
          f"{len(data['tags'])} interceptable weapons, "
          f"{len(fired_by)} units fire one ({len(unfired)} belong to strategic powers or are unused: {', '.join(unfired)}); "
          f"switch {'ON' if switch['enabled'] else 'off'} by default, {'shown' if switch['visible'] else 'hidden'} in the lobby; "
          f"{len(errors)} error(s)")
    return 1 if errors else 0


def table(as_json: bool) -> int:
    data = layer()
    weapons, actors = game()
    fired_by = carriers(actors, data["tags"])
    if as_json:
        classes = {cls: {**data["templates"][cls], **data["interceptors"][data["templates"][cls]["weapon"]],
                         "units": sorted(n for n, d in data["defenders"].items() if d["class"] == cls)} for cls in data["templates"]}
        threats: dict[str, dict] = {}
        for weapon, tag in data["tags"].items():
            threats.setdefault(tag["class"], {"weapons": [], "units": []})["weapons"].append(weapon)
        for actor, hits in fired_by.items():
            for hit in hits:
                if actor not in threats[hit["class"]]["units"]:
                    threats[hit["class"]]["units"].append(actor)
        print(json.dumps({"switch": data["switch"], "classes": classes, "threats": threats}, indent=1))
        return 0
    print("| Class | Stops | Reach | Per volley | Reload | Units |\n|---|---|---:|---:|---:|---|")
    for cls, template in data["templates"].items():
        shot = data["interceptors"][template["weapon"]]
        units = ", ".join(sorted(n for n, d in data["defenders"].items() if d["class"] == cls)) or "(none yet: template only)"
        print(f"| {cls} | {', '.join(template['stops'])} | {shot['reach']:g} cells | {shot['volley']} | {shot['reload'] / TICKS_PER_SECOND:g} s | {units} |")
    print("\n| Threat | Weapon | Fired by |\n|---|---|---|")
    for weapon, tag in sorted(data["tags"].items(), key=lambda item: (item[1]["class"], item[0])):
        units = ", ".join(sorted(a for a, hits in fired_by.items() if any(h["weapon"] == weapon for h in hits))) or "(a strategic power)"
        print(f"| {tag['class']} | {weapon} | {units} |")
    return 0


# ---------------------------------------------------------------- measuring

def plan(counts: list[int], only: set[str] | None) -> list[dict]:
    data = layer()
    weapons, actors = game()
    trials: list[dict] = []
    for attacker, hits in sorted(carriers(actors, data["tags"]).items()):
        if only and attacker not in only:
            continue
        reach = max(cells(field(resolve(weapons, h["weapon"]), "Range")) for h in hits)
        dist = max(4.0, min(12.0, reach - 1))
        threat = hits[0]["class"]
        for count in counts:
            for col in BASELINES + columns():
                trials.append({"id": f"{attacker}.{count}.{col['name']}", "attacker": attacker, "threat": threat, "count": count,
                               "class": col["name"], "defender": col["defender"], "target": col["target"], "dist": dist})
    if not only:
        # Every defender, once, against three launchers of a threat its class stops: proves each unit is wired.
        for name, defender in sorted(data["defenders"].items()):
            if name in REPRESENTATIVE.values() or not defender["class"]:
                continue
            threat = next((t for t in SAMPLE if t in data["templates"][defender["class"]]["stops"]), None)
            if threat is None:
                continue  # active protection covers its own vehicle: a defender beside the target proves nothing
            trials.append({"id": f"{SAMPLE[threat]}.3.unit-{name}", "attacker": SAMPLE[threat], "threat": threat, "count": 3,
                           "class": f"unit-{name}", "defender": name, "target": "pdtarget", "dist": 10.0})
    return trials


def fixture(target: Path, trials: list[dict], window: int, switch_on: bool) -> None:
    source = MOD / "maps" / "blank-shellmap"
    target.mkdir(parents=True)
    for item in source.iterdir():
        if item.is_file() and item.name != "map.yaml":
            shutil.copy2(item, target / item.name)
    text = (source / "map.yaml").read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    text = re.sub(r"^Title: [^\n]*$", "Title: missile-defense-test", text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^Visibility: [^\n]*$", "Visibility: Lobby", text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^Categories: [^\n]*$", "Categories: Conquest", text, count=1, flags=re.MULTILINE)
    players = ("\tPlayerReference@Multi0:\n\t\tName: Multi0\n\t\tPlayable: True\n\t\tFaction: america\n"
               "\t\tLockFaction: True\n\t\tLockSpawn: True\n\t\tSpawn: 1\n"
               "\tPlayerReference@AtkA:\n\t\tName: AtkA\n\t\tNonCombatant: True\n\t\tFaction: america\n"
               "\t\tColor: E04444\n\t\tEnemies: DefB\n"
               "\tPlayerReference@DefB:\n\t\tName: DefB\n\t\tNonCombatant: True\n\t\tFaction: russia\n"
               "\t\tColor: 4477EE\n\t\tEnemies: AtkA\n")
    text = text.replace("\nActors:\n", "\n" + players + "\nActors:\n\tActor0: mpspawn\n\t\tLocation: 15,-5\n\t\tOwner: Neutral\n", 1)
    text = re.sub(r"^Rules:\n(?:\t[^\n]*\n)*", "", text, flags=re.MULTILINE).rstrip("\n") + "\n\nRules: test-rules.yaml\n"
    (target / "map.yaml").write_text(text, encoding="utf-8", newline="\n")
    rules = ("World:\n\t-StartGameNotification:\n\tScriptTriggers:\n\tLuaScript:\n\t\tScripts: missile-defense.lua\n\n"
             f"Player:\n\tLobbyPrerequisiteCheckbox@MISSILEDEFENSE:\n\t\tEnabled: {'True' if switch_on else 'False'}\n\n"
             # The target: a power plant nothing can kill in the window, that every interceptable weapon may aim at.
             "pdtarget:\n\tInherits: gapowr\n\tHealth:\n\t\tHP: 3000000\n\tTargetable:\n\t\tTargetTypes: Ground, Water, Structure\n"
             "\tPower:\n\t\tAmount: 0\n\t-Buildable:\n\n"
             # Stand-ins for the classes no unit has yet (TEMPLATE_ONLY).
             f"pdtest-beam:\n\tInherits: mtnk\n\tInherits@TEST: {TEMPLATE_ONLY['Beam']}\n\t-Buildable:\n\n"
             f"pdtest-jammer:\n\tInherits: mtnk\n\tInherits@TEST: {JAMMER_TEMPLATE}\n\t-Buildable:\n\n"
             "pdtest-tank:\n\tInherits: mtnk\n\tHealth:\n\t\tHP: 3000000\n\t-Buildable:\n\n"
             f"pdtest-aps:\n\tInherits: pdtest-tank\n\tInherits@TEST: {TEMPLATE_ONLY['Active protection']}\n")
    (target / "test-rules.yaml").write_text(rules, encoding="utf-8", newline="\n")
    rows = ", ".join(f'{{ id = "{t["id"]}", attacker = "{t["attacker"]}", count = {t["count"]}, defender = "{t["defender"]}", '
                     f'target = "{t["target"]}", dist = {t["dist"]:g} }}' for t in trials)
    script = (LUA.read_text(encoding="utf-8").replace("__TRIALS__", rows).replace("__WINDOW__", str(window))
              .replace("__DEBUG__", "true" if os.environ.get("MISSILE_DEFENSE_DEBUG") else "false"))
    (target / "missile-defense.lua").write_text(script, encoding="utf-8", newline="\n")


def rules_failed(support: Path) -> str | None:
    """The engine's own message when the test map's rules did not load in the lobby's quick loader. The game then
    still runs, but with the default lobby settings: the switch is off whatever the map says, so every number would
    be a false "stops nothing"."""
    log = support / "Logs" / "debug.log"
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []
    for i, line in enumerate(lines):
        if "Failed to load rules for `missile-defense-test`" in line:
            return lines[i + 1].strip() if i + 1 < len(lines) else line
    return None


def user_map_dir() -> str:
    manifest = (MOD / "mod.yaml").read_text(encoding="utf-8-sig")
    found = re.search(r"^\t~\^SupportDir\|(maps/rtsai/[^:\n]+): User$", manifest, re.MULTILINE)
    if not found:
        raise SystemExit("mods/rtsai/mod.yaml has no user map folder")
    return found.group(1)


def measure(engine: Path, output: Path, counts: list[int], window: int, switch_on: bool, only: set[str] | None) -> int:
    engine, output = Path(os.path.abspath(engine)), Path(os.path.abspath(output))
    binary = engine / "bin" / ("OpenRA.exe" if os.name == "nt" else "OpenRA")
    if not binary.is_file():
        raise SystemExit(f"No engine build at {binary}")
    trials = plan(counts, only)
    run = output / ("run-on" if switch_on else "run-off")
    if run.exists():
        shutil.rmtree(run)  # only this tool's own scratch: plain files, no links
    support = run / "support"
    fixture(support / user_map_dir() / "missile-defense-test", trials, window, switch_on)
    rounds = -(-len(trials) // 12)
    seconds = rounds * (window + 175) / TICKS_PER_SECOND
    print(f"{len(trials)} trials in {rounds} rounds, about {seconds / 60:.0f} minutes at game speed...", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENRA_AI_", "RTSAI_"))}
    command = [str(binary), f"Engine.EngineDir={engine}", f"Engine.ModSearchPaths={ROOT / 'mods'},{engine / 'mods'}",
               f"Engine.SupportDir={support}", "Game.Mod=rtsai", "Game.Platform=Null", "Game.FetchNews=false",
               "Launch.Map=missile-defense-test", "Launch.Benchmark=benchmark-"]
    with (run / "game.log").open("w", encoding="utf-8", errors="replace") as log:
        process = subprocess.Popen(command, cwd=engine / "bin", env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            process.wait(timeout=seconds * 3 + 300)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=30)
    failed = rules_failed(support)
    if failed:
        print(f"The test map's rules did not load, so its switch setting was ignored and nothing here was measured: {failed}")
        return 2
    lua = support / "Logs" / "lua.log"
    text = lua.read_text(encoding="utf-8", errors="replace") if lua.is_file() else ""
    by_id = {t["id"]: t for t in trials}
    rows = []
    for line in text.splitlines():
        start = line.find("PD|")
        if start < 0 or "PD|done" in line:
            continue
        _, trial_id, damage, alive, defended = line[start:].strip().split("|")
        rows.append({**by_id[trial_id], "damage": int(damage), "launchers_alive": int(alive), "defender_alive": int(defended)})
    for line in text.splitlines():
        if "PDERR|" in line:
            print(line[line.find("PDERR|"):])
    if "PD|done" not in text or len(rows) != len(trials):
        print(f"Only {len(rows)} of {len(trials)} trials recorded; see {run / 'game.log'} and {lua}")
        return 2
    with (run / "results.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    report_text = report(rows, window, switch_on)
    (run / "results.md").write_text(report_text, encoding="utf-8")
    print(report_text)
    return 0


def report(rows: list[dict], window: int, switch_on: bool) -> str:
    base = {(r["attacker"], r["count"], r["class"]): r["damage"] for r in rows if r["class"].startswith("none")}
    baseline_of = {col["name"]: col["baseline"] for col in columns()}

    def stopped(row: dict) -> str:
        if row["damage"] < 0:
            return "error (no target)"
        undefended = base.get((row["attacker"], row["count"], baseline_of.get(row["class"], "none")), 0)
        if undefended <= 0:
            return "n/a"
        return f"{round(100 * (1 - row['damage'] / undefended))}%"

    data = layer()
    classes = [col["name"] for col in columns()]
    counts = sorted({r["count"] for r in rows if r["class"] in classes})
    lines = [f"Missile defence, switch {'on' if switch_on else 'OFF'}: share of the damage stopped in {window / TICKS_PER_SECOND:g} s "
             "(one defender beside the target; 0% = everything arrived).",
             "Beam, Active protection and Jammer have no unit yet and are measured through stand-ins (Active protection on a tank "
             "that is itself the target, against the damage the same tank takes without it). The Glass Jammer and the Spectrum "
             "Relay are the game's own units and do not depend on the switch.", "",
             "| Launcher | Threat | Launchers | Damage, no defender | " + " | ".join(classes) + " |",
             "|---|---|---:|---:|" + "---:|" * len(classes)]
    for attacker in sorted({r["attacker"] for r in rows if r["class"] in classes}, key=lambda a: (next(r["threat"] for r in rows if r["attacker"] == a), a)):
        for count in counts:
            mine = {r["class"]: r for r in rows if r["attacker"] == attacker and r["count"] == count}
            if "none" not in mine:
                continue
            threat = mine["none"]["threat"]
            cols = []
            for cls in classes:
                covered = cls not in data["templates"] or threat in data["templates"][cls]["stops"]
                cols.append((stopped(mine[cls]) if cls in mine else "") + ("" if covered else " (not its class)"))
            lines.append(f"| {attacker} | {threat} | {count} | {mine['none']['damage']} | " + " | ".join(cols) + " |")
    units = [r for r in rows if r["class"].startswith("unit-")]
    if units:
        lines += ["", "Every other defender, against three launchers of a threat its class stops:", "",
                  "| Defender | Class | Against | Stopped |", "|---|---|---|---:|"]
        for r in sorted(units, key=lambda r: r["defender"]):
            lines.append(f"| {r['defender']} | {data['defenders'][r['defender']]['class']} | {r['attacker']} ({r['threat']}) | {stopped(r)} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    table_parser = sub.add_parser("table")
    table_parser.add_argument("--json", action="store_true")
    p = sub.add_parser("measure")
    p.add_argument("--engine", type=Path, default=ROOT.parent / "OpenRA")
    p.add_argument("--output", type=Path, required=True, help="A scratch folder outside the repository")
    p.add_argument("--counts", default="1,3", help="Launchers per trial")
    p.add_argument("--window", type=int, default=600, help="Ticks each trial fires for")
    p.add_argument("--switch", choices=("on", "off"), default="on")
    p.add_argument("--only", default="", help="Comma-separated launcher units (default: all)")
    args = parser.parse_args(argv)
    if args.command == "check":
        return check()
    if args.command == "table":
        return table(args.json)
    if ROOT in Path(os.path.abspath(args.output)).parents or Path(os.path.abspath(args.output)) == ROOT:
        raise SystemExit("--output must be outside the repository")
    return measure(args.engine, args.output, [int(c) for c in args.counts.split(",")], args.window, args.switch == "on",
                   set(filter(None, args.only.split(","))) or None)


if __name__ == "__main__":
    raise SystemExit(main())
