#!/usr/bin/env python3
"""The armed medium drone (^R2ArmedDrone in mods/rtsai/modern-factions/common.yaml): measure how it plays.

    python tools/armed-drone.py measure --engine ../OpenRA --output <scratch folder outside the repository>

Plays a headless game on a disposable copy of the blank map (written into the scratch folder's own support
directory; nothing is linked or copied into this repository). Three aircraft each attack a huge-health target 24
cells from their own airfield for three minutes:

    armed drone   a stand-in: the Harrier with ^R2ArmedDrone on top (no unit has the template yet)
    recon drone   the Kuzgun, one of the three drones the game has today: it hovers and never runs out
    jet           the F-15, the game's strike jet, for scale

The report says when each one fired, how long a trip home to rearm took, and how much damage arrived per minute.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LUA = ROOT / "tools" / "armed-drone.lua"
TEMPLATE = "^R2ArmedDrone"
CASES = [{"id": "armed drone", "actor": "pdtest-armeddrone", "pool": "primary"},
         {"id": "recon drone (Kuzgun)", "actor": "r2kuzgun", "pool": "primary"},
         {"id": "jet (F-15)", "actor": "r2f15sa", "pool": "strike"}]
TICKS_PER_SECOND = 25

_spec = importlib.util.spec_from_file_location("missile_defense", ROOT / "tools" / "missile-defense.py")
shared = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shared)


def fixture(target: Path, window: int, distance: int) -> None:
    """The missile-defence tool's blank test map, with this tool's rules and script in place of its own."""
    shared.fixture(target, [], window, False)
    (target / "missile-defense.lua").unlink()
    nl, tab = "\n", "\t"
    rules = nl.join([
        "World:", tab + "-StartGameNotification:", tab + "ScriptTriggers:", tab + "LuaScript:", tab * 2 + "Scripts: armed-drone.lua", "",
        "pdtarget:", tab + "Inherits: gapowr", tab + "Health:", tab * 2 + "HP: 3000000", tab + "Targetable:",
        tab * 2 + "TargetTypes: Ground, Water, Structure", tab + "Power:", tab * 2 + "Amount: 0", tab + "-Buildable:", "",
        "pdtest-armeddrone:", tab + "Inherits: orca", tab + f"Inherits@ARMEDDRONE: {TEMPLATE}", ""])
    (target / "test-rules.yaml").write_text(rules, encoding="utf-8", newline="\n")
    rows = ", ".join(f'{{ id = "{c["id"]}", actor = "{c["actor"]}", pool = "{c["pool"]}" }}' for c in CASES)
    script = (LUA.read_text(encoding="utf-8").replace("__CASES__", rows).replace("__WINDOW__", str(window))
              .replace("__DISTANCE__", str(distance)))
    (target / "armed-drone.lua").write_text(script, encoding="utf-8", newline="\n")


def measure(engine: Path, output: Path, window: int, distance: int) -> int:
    engine, output = Path(os.path.abspath(engine)), Path(os.path.abspath(output))
    binary = engine / "bin" / ("OpenRA.exe" if os.name == "nt" else "OpenRA")
    if not binary.is_file():
        raise SystemExit(f"No engine build at {binary}")
    run = output / "armed-drone"
    if run.exists():
        shutil.rmtree(run)  # only this tool's own scratch: plain files, no links
    support = run / "support"
    fixture(support / shared.user_map_dir() / "missile-defense-test", window, distance)
    print(f"{len(CASES)} aircraft for {window / TICKS_PER_SECOND:g} s of game time...", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OPENRA_AI_", "RTSAI_"))}
    command = [str(binary), f"Engine.EngineDir={engine}", f"Engine.ModSearchPaths={ROOT / 'mods'},{engine / 'mods'}",
               f"Engine.SupportDir={support}", "Game.Mod=rtsai", "Game.Platform=Null", "Game.FetchNews=false",
               "Launch.Map=missile-defense-test", "Launch.Benchmark=benchmark-"]
    with (run / "game.log").open("w", encoding="utf-8", errors="replace") as log:
        process = subprocess.Popen(command, cwd=engine / "bin", env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            process.wait(timeout=window / TICKS_PER_SECOND * 4 + 300)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=30)
    failed = shared.rules_failed(support)
    if failed:
        print(f"The test map's rules did not load in the lobby's quick loader: {failed}")
        return 2
    lua = support / "Logs" / "lua.log"
    text = lua.read_text(encoding="utf-8", errors="replace") if lua.is_file() else ""
    for line in text.splitlines():
        if "ADERR|" in line:
            print(line[line.find("ADERR|"):])
    samples: dict[str, list[tuple[int, int, int, int]]] = {}
    for line in text.splitlines():
        start = line.find("AD|")
        if start < 0 or "AD|done" in line:
            continue
        _, case, tick, damage, ammo, alive = line[start:].strip().split("|")
        samples.setdefault(case, []).append((int(tick), int(damage), int(ammo), int(alive)))
    if "AD|done" not in text or len(samples) != len(CASES):
        print(f"The run did not finish; see {run / 'game.log'} and {lua}")
        return 2
    report_text = report(samples, window, distance)
    (run / "results.md").write_text(report_text, encoding="utf-8")
    print(report_text)
    return 0


def report(samples: dict[str, list[tuple[int, int, int, int]]], window: int, distance: int) -> str:
    def secs(ticks: int) -> str:
        return f"{ticks / TICKS_PER_SECOND:.0f} s"

    lines = [f"One aircraft against a target {distance} cells from its airfield, {window / TICKS_PER_SECOND:g} s of game time.", "",
             "| Aircraft | First hit | Hits | Damage | Damage a minute | Magazine | Empty to next hit | Times rearmed | Survived |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for case, rows in samples.items():
        hits = [(t, d - prev) for (t, d, _, _), prev in zip(rows[1:], [r[1] for r in rows]) if d > prev]
        total = rows[-1][1]
        magazine = max(r[2] for r in rows)
        empties = [t for (t, _, ammo, _), prev in zip(rows[1:], [r[2] for r in rows]) if ammo == 0 and prev > 0]
        refills = [t for (t, _, ammo, _), prev in zip(rows[1:], [r[2] for r in rows]) if ammo == magazine and prev < magazine]
        trip = ""
        if empties:
            back = [t for t in refills if t > empties[0]]
            after = [t for t, _ in hits if back and t > back[0]]
            trip = secs(after[0] - empties[0]) if after else "not back in time"
        lines.append(f"| {case} | {secs(hits[0][0]) if hits else 'never'} | {len(hits)} | {total} | "
                     f"{total * 60 * TICKS_PER_SECOND / window:.0f} | {magazine if magazine >= 0 else 'none: never runs out'} | "
                     f"{trip} | {len(refills)} | {'yes' if rows[-1][3] else 'no'} |")
    lines += ["", "A hit is a second in which damage arrived (a burst inside one second counts once)."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("measure")
    p.add_argument("--engine", type=Path, default=ROOT.parent / "OpenRA")
    p.add_argument("--output", type=Path, required=True, help="A scratch folder outside the repository")
    p.add_argument("--window", type=int, default=4500, help="Ticks to play (25 a second)")
    p.add_argument("--distance", type=int, default=24, help="Cells from the airfield to the target")
    args = parser.parse_args(argv)
    if ROOT in Path(os.path.abspath(args.output)).parents or Path(os.path.abspath(args.output)) == ROOT:
        raise SystemExit("--output must be outside the repository")
    return measure(args.engine, args.output, args.window, args.distance)


if __name__ == "__main__":
    raise SystemExit(main())
