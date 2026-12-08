#!/usr/bin/env python3
"""The real-world arsenal (catalog/arsenal): real systems, and which game units stand for them. See its README.

  py -3 tools/arsenal.py check            # validate every file; exit 1 on an error
  py -3 tools/arsenal.py stats [--json]   # coverage: units linked, systems in the game, gaps
  py -3 tools/arsenal.py images [--write] # check every Wikimedia Commons picture and its licence (network);
                                          # --write records the licence, author and thumbnail it found
  py -3 tools/arsenal.py merge FILE [--factions a,b] [--dry-run]
                                          # take in a research file: new records are added, known ids replaced
  py -3 tools/arsenal.py link UNIT --fidelity F [--refs a,b] [--near a,b] [--note TEXT]
  py -3 tools/arsenal.py decide SYSTEM STAGE [--faction ID] [--unit ID] [--by NAME] [--note TEXT]   # STAGE none clears
  py -3 tools/arsenal.py watch [--country ID] [--json] [--days N]
                                          # the monthly watch: which countries are due a re-check, and which
                                          # records to read first (see "The monthly watch" in the README)
  py -3 tools/arsenal.py watch --mark ID[,ID]   # a re-check found nothing to change: set checked to today

A research file is {"country", "countryId", "checked", "trends", "systems": [...]}; one that spans countries gives each
record its own "countryId" instead. The website writes links.json and pipeline.json in the same format (RTSAI-Web
lib/arsenal/load.ts keyedFile), so keep write_keyed and that function in step.
"""
import argparse
import datetime
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

MOD = Path(__file__).resolve().parents[1]
ARSENAL = MOD / "catalog" / "arsenal"
SYSTEMS = ARSENAL / "systems"
FACTIONS = MOD / "catalog" / "factions.json"

CLASSES = {
    "soldier", "robot-ground", "mbt", "ifv", "apc", "mrap", "light-vehicle", "spg", "mlrs", "ballistic-missile",
    "cruise-missile", "hypersonic", "sam", "c-ram", "laser", "ew", "aps", "fighter", "strike-aircraft", "bomber",
    "attack-helicopter", "transport", "uav", "ucav", "loitering-munition", "fpv", "carrier", "warship",
    "fast-attack-craft", "usv", "uuv", "submarine", "landing-ship", "radar", "other",
}
DOMAINS = {"land", "air", "sea", "undersea"}
STATUSES = {"in-service", "combat-used", "testing", "unveiled", "announced", "cancelled"}
CONFIDENCE = {"high", "medium", "low"}
FIDELITY = {"real", "inspired", "generic", "fictional"}
STAGES = {"approved", "modelled", "drafted", "in-game", "skipped", "parked"}
BEHAVIOUR_STATES = {"ready", "template", "wire", "build"}
SYSTEM_FIELDS = ("id", "name", "also", "maker", "class", "domain", "status", "milestones", "what", "size", "look",
                 "game", "images", "sources", "confidence", "newSince2024")
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
COMMONS_FILE = re.compile(r"^https://commons\.wikimedia\.org/wiki/(File:.+)$")
STALE_DAYS = 120
WATCH_DAYS = 27  # under the shortest month, so a run on the same day every month always finds every country due
MOVING = ("announced", "unveiled", "testing")  # a status that is likely to have changed since the last look


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, doc) -> None:
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def write_keyed(path: Path, key: str, doc) -> None:
    """links.json and pipeline.json: one entry a line, so a diff shows which unit or system changed."""
    entries = doc[key]
    lines = ["{", '  "schema": 1,', '  "about": ' + json.dumps(doc.get("about", ""), ensure_ascii=False) + ","]
    if entries:
        lines.append(f'  "{key}": {{')
        keys = list(entries)
        for n, k in enumerate(keys):
            lines.append("    " + json.dumps(k) + ": " + json.dumps(entries[k], ensure_ascii=False) + ("," if n < len(keys) - 1 else ""))
        lines.append("  }")
    else:
        lines.append(f'  "{key}": {{}}')
    lines += ["}", ""]
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def load():
    """Everything, unvalidated: (countries, systems by id, links, behaviours, pipeline, catalog)."""
    countries = {p.stem: read(p) for p in sorted(SYSTEMS.glob("*.json"))}
    systems = {}
    for cid, doc in countries.items():
        for s in doc.get("systems", []):
            systems.setdefault(s.get("id"), (cid, s))
    return countries, systems, read(ARSENAL / "links.json"), read(ARSENAL / "behaviours.json"), \
        read(ARSENAL / "pipeline.json"), read(FACTIONS)


def check_system(s, at, archetypes, errors, warnings) -> None:
    """One record against the schema in catalog/arsenal/README.md."""
    sid = s.get("id", "?")
    for field in SYSTEM_FIELDS:
        if field not in s:
            errors.append(f"{at}: missing {field}")
    if not ID.fullmatch(str(sid)):
        errors.append(f"{at}: id must be lowercase words joined by dashes")
    if s.get("class") not in CLASSES:
        errors.append(f"{at}: class {s.get('class')!r} is not allowed")
    if s.get("domain") not in DOMAINS:
        errors.append(f"{at}: domain {s.get('domain')!r} is not allowed")
    if s.get("status") not in STATUSES:
        errors.append(f"{at}: status {s.get('status')!r} is not allowed")
    if s.get("confidence") not in CONFIDENCE:
        errors.append(f"{at}: confidence {s.get('confidence')!r} is not allowed")
    game = s.get("game") or {}
    if game.get("archetype") not in archetypes:
        errors.append(f"{at}: behaviour {game.get('archetype')!r} is not in behaviours.json")
    sources = s.get("sources") or []
    if not any(src.get("url") and DATE.fullmatch(str(src.get("date", ""))) for src in sources):
        errors.append(f"{at}: needs at least one source with a url and a date")
    for m in s.get("milestones") or []:
        if not DATE.fullmatch(str(m.get("date", ""))):
            errors.append(f"{at}: milestone date {m.get('date')!r} must be YYYY, YYYY-MM or YYYY-MM-DD")
    images = s.get("images") or []
    if not any(COMMONS_FILE.match(i.get("url", "")) or "dvidshub" in i.get("url", "") for i in images):
        warnings.append(f"{at}: no free reference picture")
    for i in images:
        if i.get("license", "").lower() == "unverified":
            warnings.append(f"{at}: picture licence unverified ({i.get('url')})")


def validate():
    errors, warnings = [], []
    countries, systems, links, behaviours, pipeline, catalog = load()
    units = {u["id"]: u for u in catalog["units"]}
    factions = {f["id"] for f in catalog["factions"]}
    archetypes = {a["id"]: a for a in behaviours.get("archetypes", [])}
    today = datetime.date.today()

    seen = {}
    for cid, doc in countries.items():
        where = f"systems/{cid}.json"
        if doc.get("countryId") != cid:
            errors.append(f"{where}: countryId is {doc.get('countryId')!r}, expected {cid!r}")
        for f in doc.get("factions", []):
            if f not in factions:
                errors.append(f"{where}: faction {f!r} is not in catalog/factions.json")
        checked = doc.get("checked", "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked):
            errors.append(f"{where}: checked must be YYYY-MM-DD")
        elif (today - datetime.date.fromisoformat(checked)).days > STALE_DAYS:
            warnings.append(f"{where}: last checked {checked}, more than {STALE_DAYS} days ago")
        for s in doc.get("systems", []):
            sid = s.get("id", "?")
            at = f"{where} {sid}"
            if sid in seen:
                errors.append(f"{at}: id also used in systems/{seen[sid]}.json")
            seen[sid] = cid
            check_system(s, at, archetypes, errors, warnings)

    linked = links.get("units", {})
    for uid in units:
        if uid not in linked:
            errors.append(f"links.json: unit {uid} ({units[uid]['name']}) has no entry")
    for uid, link in linked.items():
        at = f"links.json {uid}"
        if uid not in units:
            errors.append(f"{at}: not a unit in catalog/factions.json")
            continue
        if link.get("fidelity") not in FIDELITY:
            errors.append(f"{at}: fidelity {link.get('fidelity')!r} is not allowed")
        for key in ("refs", "near"):
            for ref in link.get(key, []):
                if ref not in systems:
                    errors.append(f"{at}: {key} {ref!r} is not a system in the arsenal")
        if link.get("fidelity") == "fictional" and link.get("refs"):
            errors.append(f"{at}: a fictional unit cannot stand for a real system (use near for a look reference)")
        if link.get("fidelity") in ("real", "inspired") and not link.get("refs"):
            warnings.append(f"{at} ({units[uid]['name']}): {link['fidelity']} but no record of the real system yet")

    for a in behaviours.get("archetypes", []):
        at = f"behaviours.json {a.get('id')}"
        if a.get("state") not in BEHAVIOUR_STATES:
            errors.append(f"{at}: state {a.get('state')!r} is not allowed")
        template = a.get("template")
        if template and not (MOD / template).exists():
            errors.append(f"{at}: template {template} does not exist")
        inherit = a.get("inherit")
        if inherit:
            lines = (MOD / template).read_text(encoding="utf-8").splitlines() if template and (MOD / template).exists() else []
            start = next((i for i, line in enumerate(lines) if line.startswith(inherit + ":")), None)
            if start is None:
                errors.append(f"{at}: {template} does not define {inherit}")
            else:
                for line in lines[start + 1:]:
                    if line and not line.startswith(("\t", "#")):
                        break
                    key, _, value = line.strip().partition(":")
                    if line.startswith("\tInherits") and not line.startswith("\t\t") and not value.strip().startswith("^"):
                        errors.append(f"{at}: {inherit} inherits the unit {value.strip()}; a template may only inherit "
                                      "templates (it breaks the lobby settings of every map with its own rules)")
        if a.get("state") == "ready" and not (template or a.get("actors")):
            warnings.append(f"{at}: ready, but names no template and no unit that shows it")

    for sid, item in pipeline.get("items", {}).items():
        at = f"pipeline.json {sid}"
        if sid not in systems:
            errors.append(f"{at}: not a system in the arsenal")
        if item.get("stage") not in STAGES:
            errors.append(f"{at}: stage {item.get('stage')!r} is not allowed")
        if item.get("faction") and item["faction"] not in factions:
            errors.append(f"{at}: faction {item['faction']!r} is not in catalog/factions.json")
        if item.get("unit") and item["unit"] not in units:
            errors.append(f"{at}: unit {item['unit']!r} is not in catalog/factions.json")
    return errors, warnings


def stats():
    countries, systems, links, behaviours, pipeline, catalog = load()
    units = catalog["units"]
    linked = links["units"]
    by_fidelity = {}
    for u in units:
        f = linked.get(u["id"], {}).get("fidelity", "missing")
        by_fidelity[f] = by_fidelity.get(f, 0) + 1
    in_game = {ref for link in linked.values() for ref in link.get("refs", [])}
    state = {a["id"]: a["state"] for a in behaviours["archetypes"]}
    not_in_game = [s for sid, (_, s) in systems.items() if sid not in in_game]
    return {
        "systems": len(systems),
        "countries": len(countries),
        "newSince2024": sum(1 for _, s in systems.values() if s.get("newSince2024")),
        "withFreePicture": sum(1 for _, s in systems.values() if any(COMMONS_FILE.match(i.get("url", "")) or "dvidshub" in i.get("url", "") for i in s.get("images", []))),
        "units": len(units),
        "unitsWithARealSystem": sum(1 for u in units if linked.get(u["id"], {}).get("refs")),
        "unitsByFidelity": by_fidelity,
        "researchGaps": sorted(u["id"] for u in units if linked.get(u["id"], {}).get("fidelity") in ("real", "inspired") and not linked[u["id"]].get("refs")),
        "systemsInTheGame": len(in_game),
        "systemsNotInTheGame": len(not_in_game),
        "notInTheGameByBehaviourState": {k: sum(1 for s in not_in_game if state.get(s["game"]["archetype"]) == k) for k in ("ready", "template", "wire", "build")},
        "pipeline": {stage: sum(1 for i in pipeline["items"].values() if i.get("stage") == stage) for stage in sorted(STAGES)},
    }


def commons(titles):
    """Commons files, 50 per request: {title: {exists, license, author, thumb, w, h}}. thumb is a 640-pixel-wide copy."""
    out = {}
    for start in range(0, len(titles), 50):
        batch = titles[start:start + 50]
        query = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "redirects": 1,
                                        "iiprop": "extmetadata|url|size", "iiurlwidth": 640,
                                        "iiextmetadatafilter": "LicenseShortName|Artist|AttributionRequired", "titles": "|".join(batch)})
        request = urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + query, headers={"User-Agent": "arsenal-catalog-check/1.0"})
        for attempt in range(6):
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    body = json.loads(response.read().decode("utf-8"))
                break
            except Exception as error:  # noqa: BLE001 - network: wait and try again
                if attempt == 5:
                    raise
                # Commons answers 429 when asked too fast: wait as long as it says, or a minute and then longer.
                asked_to_wait = getattr(error, "headers", None) and error.headers.get("Retry-After")
                busy = getattr(error, "code", None) == 429
                time.sleep(min(600, int(asked_to_wait)) if asked_to_wait and asked_to_wait.isdigit() else (60 if busy else 5) * (attempt + 1))
        result = body.get("query", {})
        # The API answers under the normalised, redirect-followed title: map each back to the title we asked for.
        asked = {t: t for t in batch}
        for step in result.get("normalized", []) + result.get("redirects", []):
            if step["from"] in asked:
                asked[step["to"]] = asked[step["from"]]
        for page in result.get("pages", {}).values():
            title = asked.get(page.get("title"), page.get("title"))
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()
            out[title] = {"exists": "imageinfo" in page, "license": (meta.get("LicenseShortName") or {}).get("value", ""),
                          "author": re.sub(r"\s+", " ", artist)[:120], "thumb": info.get("thumburl", "").split("?")[0],
                          "w": info.get("thumbwidth") or info.get("width") or 0, "h": info.get("thumbheight") or info.get("height") or 0}
        time.sleep(2)
    return out


def images(write_back: bool, only_new: bool = False) -> int:
    """Check each Commons picture's licence. only_new: just the pictures never checked (after a merge)."""
    countries = {p: read(p) for p in sorted(SYSTEMS.glob("*.json"))}
    wanted = {}
    for doc in countries.values():
        for s in doc["systems"]:
            for image in s.get("images", []):
                m = COMMONS_FILE.match(image.get("url", ""))
                if m and not (only_new and image.get("licenseChecked") and image.get("thumb")):
                    wanted.setdefault(urllib.parse.unquote(m.group(1)).replace("_", " "), []).append((s["id"], image))
    found = commons(sorted(wanted))
    problems = 0
    today = datetime.date.today().isoformat()
    for title, uses in sorted(wanted.items()):
        info = found.get(title)
        for sid, image in uses:
            if not info or not info["exists"]:
                print(f"MISSING  {sid}: {title}")
                problems += 1
                continue
            recorded = image.get("license", "")
            if write_back:
                image["license"] = info["license"] or recorded
                if info["author"]:
                    image["author"] = info["author"]
                if info["thumb"]:
                    image["thumb"], image["w"], image["h"] = info["thumb"], info["w"], info["h"]
                image["licenseChecked"] = today
            elif info["license"] and recorded.lower().replace(" ", "") != info["license"].lower().replace(" ", ""):
                print(f"LICENCE  {sid}: recorded {recorded!r}, Commons says {info['license']!r} ({title})")
                problems += 1
    if write_back:
        for path, doc in countries.items():
            write(path, doc)
    print(f"{len(wanted)} Commons pictures checked, {problems} problem(s){', files updated' if write_back else ''}")
    return 1 if problems else 0


def merge(source: Path, factions, dry_run: bool) -> int:
    """Take in a research file. Records keep the order they arrive in; a known id is replaced where it stands."""
    incoming = read(source)
    catalog = read(FACTIONS)
    archetypes = {a["id"] for a in read(ARSENAL / "behaviours.json")["archetypes"]}
    known = {f["id"] for f in catalog["factions"]}
    by_country = {}
    for record in incoming.get("systems", []):
        record = dict(record)
        cid = record.pop("countryId", None) or incoming.get("countryId")
        if not cid or not ID.fullmatch(str(cid)):
            print(f"ERROR: {record.get('id')}: no countryId")
            return 1
        by_country.setdefault(cid, []).append(record)
    errors, warnings = [], []
    existing_ids = {}
    for path in sorted(SYSTEMS.glob("*.json")):
        for s in read(path)["systems"]:
            existing_ids[s["id"]] = path.stem
    plans = []
    for cid, records in by_country.items():
        path = SYSTEMS / f"{cid}.json"
        doc = read(path) if path.exists() else None
        if doc is None:
            if not factions and cid != incoming.get("countryId"):
                errors.append(f"{cid}: no systems/{cid}.json to add to")
                continue
            for f in factions:
                if f not in known:
                    errors.append(f"{cid}: faction {f!r} is not in catalog/factions.json")
            doc = {"country": incoming.get("country", cid), "countryId": cid, "factions": list(factions),
                   "checked": incoming.get("checked", ""), "trends": incoming.get("trends", []), "systems": []}
        elif cid == incoming.get("countryId"):
            doc["checked"] = incoming.get("checked", doc["checked"])
            if incoming.get("trends"):
                doc["trends"] = incoming["trends"]
        added, replaced = [], []
        index = {s["id"]: n for n, s in enumerate(doc["systems"])}
        for record in records:
            sid = record.get("id", "?")
            check_system(record, f"{source.name} {sid}", archetypes, errors, warnings)
            if existing_ids.get(sid, cid) != cid:
                errors.append(f"{source.name} {sid}: id already used in systems/{existing_ids[sid]}.json")
            if sid in index:
                doc["systems"][index[sid]] = record
                replaced.append(sid)
            else:
                index[sid] = len(doc["systems"])
                doc["systems"].append(record)
                added.append(sid)
        plans.append((path, doc, added, replaced))
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:", e)
    if errors:
        print(f"{len(errors)} error(s); nothing written")
        return 1
    for path, doc, added, replaced in plans:
        if not dry_run:
            write(path, doc)
        print(f"{path.name}: {len(added)} added, {len(replaced)} replaced, {len(doc['systems'])} in all{' (dry run)' if dry_run else ''}")
        for sid in added:
            print("  +", sid)
    return 0


def split(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def set_link(unit, fidelity, refs, near, note) -> int:
    doc = read(ARSENAL / "links.json")
    entry = {"fidelity": fidelity, "refs": refs}
    if near:
        entry["near"] = near
    if note:
        entry["note"] = note
    doc["units"][unit] = entry
    write_keyed(ARSENAL / "links.json", "units", doc)
    return report()


def decide(system, stage, faction, unit, by, note) -> int:
    doc = read(ARSENAL / "pipeline.json")
    if stage == "none":
        doc["items"].pop(system, None)
    else:
        old = doc["items"].get(system, {})
        doc["items"][system] = {"stage": stage, "faction": faction or old.get("faction"), "unit": unit or old.get("unit"),
                                "date": datetime.date.today().isoformat(), "by": by, "note": note if note is not None else old.get("note", "")}
    write_keyed(ARSENAL / "pipeline.json", "items", doc)
    return report()


def watch(days: int, only=None) -> dict:
    """The monthly watch: which countries are due a re-check, and their records in the order worth reading."""
    countries, systems, links, behaviours, pipeline, catalog = load()
    today = datetime.date.today()
    stands_for = {}
    for unit, link in links["units"].items():
        for ref in link.get("refs", []):
            stands_for.setdefault(ref, []).append(unit)
    out = {"today": today.isoformat(), "every": days, "countries": []}
    for cid, doc in countries.items():
        if only and cid != only:
            continue
        checked = doc.get("checked", "")
        age = (today - datetime.date.fromisoformat(checked)).days if re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked) else None
        rows = []
        for s in doc.get("systems", []):
            why, rank = [], 3
            if s.get("status") in MOVING:
                why.append(f"still {s['status']}")
                rank = 0
            if s["id"] in stands_for:
                why.append("in the game as " + ", ".join(stands_for[s["id"]]))
                rank = min(rank, 1)
            elif s["id"] in pipeline["items"]:
                why.append(f"in the pipeline ({pipeline['items'][s['id']].get('stage')})")
                rank = min(rank, 1)
            if s.get("confidence") == "low":
                why.append("low confidence")
                rank = min(rank, 2)
            if not s.get("images"):
                why.append("no picture")
                rank = min(rank, 2)
            dates = [m.get("date", "") for m in s.get("milestones", [])]
            rows.append({"id": s["id"], "name": s["name"], "status": s.get("status"), "rank": rank, "why": why,
                         "lastMilestone": max(dates, default=""),
                         "sources": [x.get("url") for x in s.get("sources", []) if x.get("url")]})
        rows.sort(key=lambda r: (r["rank"], r["id"]))
        out["countries"].append({
            "id": cid, "country": doc.get("country", cid), "checked": checked, "days": age,
            "due": age is None or age >= days,
            "nextDue": (datetime.date.fromisoformat(checked) + datetime.timedelta(days=days)).isoformat() if age is not None else None,
            "moving": sum(1 for r in rows if r["rank"] == 0), "inTheGame": sum(1 for r in rows if any(w.startswith("in the") for w in r["why"])),
            "systems": rows})
    return out


def print_watch(result: dict, detail: bool) -> None:
    print(f"Monthly watch on {result['today']}: a country is due once its last check is {result['every']} days old.\n")
    print("| Country | Last checked | Days | Due | Records | Still moving | In the game |\n|---|---|---:|---|---:|---:|---:|")
    for c in result["countries"]:
        print(f"| {c['country']} ({c['id']}) | {c['checked'] or 'never'} | {c['days'] if c['days'] is not None else ''} | "
              f"{'DUE' if c['due'] else 'on ' + c['nextDue']} | {len(c['systems'])} | {c['moving']} | {c['inTheGame']} |")
    due = [c for c in result["countries"] if c["due"]]
    print(f"\n{len(due)} of {len(result['countries'])} due now" + (": " + ", ".join(c["id"] for c in due) if due else "") + ".")
    if not detail:
        print("Add --country ID for that country's records in reading order.")
        return
    for c in result["countries"]:
        print(f"\n{c['country']}: read in this order (records that are still moving first, then the ones the game uses).\n")
        print("| Record | Status | Last dated event | Why look |\n|---|---|---|---|")
        for r in c["systems"]:
            print(f"| {r['name']} ({r['id']}) | {r['status']} | {r['lastMilestone']} | {'; '.join(r['why'])} |")


def mark_checked(ids) -> int:
    today = datetime.date.today().isoformat()
    for cid in ids:
        path = SYSTEMS / f"{cid}.json"
        if not path.is_file():
            print(f"ERROR: no country file {path.name}")
            return 1
        doc = read(path)
        doc["checked"] = today
        write(path, doc)
        print(f"{cid}: checked {today}")
    return report()


def report(show_warnings: bool = False) -> int:
    errors, warnings = validate()
    if show_warnings:
        for w in warnings:
            print("warning:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s)")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    stats_parser = sub.add_parser("stats")
    stats_parser.add_argument("--json", action="store_true")
    images_parser = sub.add_parser("images")
    images_parser.add_argument("--write", action="store_true")
    images_parser.add_argument("--new", action="store_true", help="only pictures never checked")
    merge_parser = sub.add_parser("merge")
    merge_parser.add_argument("file", type=Path)
    merge_parser.add_argument("--factions", default="")
    merge_parser.add_argument("--dry-run", action="store_true")
    link_parser = sub.add_parser("link")
    link_parser.add_argument("unit")
    link_parser.add_argument("--fidelity", required=True, choices=sorted(FIDELITY))
    link_parser.add_argument("--refs", default="")
    link_parser.add_argument("--near", default="")
    link_parser.add_argument("--note", default="")
    decide_parser = sub.add_parser("decide")
    decide_parser.add_argument("system")
    decide_parser.add_argument("stage", choices=sorted(STAGES) + ["none"])
    decide_parser.add_argument("--faction")
    decide_parser.add_argument("--unit")
    decide_parser.add_argument("--by", default="owner")
    decide_parser.add_argument("--note")
    watch_parser = sub.add_parser("watch")
    watch_parser.add_argument("--country")
    watch_parser.add_argument("--days", type=int, default=WATCH_DAYS)
    watch_parser.add_argument("--json", action="store_true")
    watch_parser.add_argument("--mark", default="", help="countries re-checked with nothing to change: set checked to today")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.command == "watch":
        if args.mark:
            return mark_checked(split(args.mark))
        result = watch(args.days, args.country)
        if args.country and not result["countries"]:
            print(f"ERROR: no country {args.country}")
            return 1
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_watch(result, bool(args.country))
        return 0

    if args.command == "check":
        return report(show_warnings=True)
    if args.command == "merge":
        return merge(args.file, split(args.factions), args.dry_run)
    if args.command == "link":
        return set_link(args.unit, args.fidelity, split(args.refs), split(args.near), args.note)
    if args.command == "decide":
        return decide(args.system, args.stage, args.faction, args.unit, args.by, args.note)
    if args.command == "stats":
        result = stats()
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            for key, value in result.items():
                print(f"{key}: {value}")
        return 0
    return images(args.write, args.new)


if __name__ == "__main__":
    sys.exit(main())
