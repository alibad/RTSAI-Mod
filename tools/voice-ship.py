#!/usr/bin/env python3
"""Ship the v2 personality voice lines (tools/voice-candidates.py) into the modern factions' voice sets.

The owner picked OpenAI gpt-4o-mini-tts for the Arabic dialects, Hebrew, Persian and Turkish on 20 Dec 2026 (Review
inbox bake-off, voice-bakeoff-<lang>); Mandarin stays on Chatterbox and English on Kokoro. The United
States, Poland, Orchid Shield, Russia and Ukraine joined on 23 Dec 2026 (native lines on OpenAI too). This copies every take of
each docs/voice-scripts set from the drafts folder into mods/rtsai/modern-factions/audio as
v2-<faction>-<set>-<lineId>-<lang>.wav, and points the sets at them:

  Select   = select + flavour lines      Move = move lines      Attack = attack lines
  Action   = ability lines (attack lines when the set has none)   Demolish = as Action   Build = select lines
  Die and every other event stay as they are. The engine has no "under fire" event, so feedback lines are not shipped
  (each set says so in a comment).

The base set (<faction>-voices.yaml or levant-voices.yaml) is native only; voice-language.yaml keeps __faction =
native and __en = English. The voice-language contract (standalone/audio/voice-language-contract.json) and
audio/PROVENANCE.json get the new pools and records. Files are 22.05 kHz mono 16-bit: the voice chains already cut
everything above 5.4-7.6 kHz, so 44.1 kHz would only double the download.

  python tools/voice-ship.py [--drafts D:/Generated/RTSAI/voice-candidates-20261215-v2] [--faction poland] [--set R2...Voice] [--dry-run]
  python tools/voice-ship.py --classic [--dry-run]   # the classic countries' <set>__<country> native sets

Rerunnable: it rewrites the same event lines and replaces the records of the sets it ships; other sets keep theirs.
A faction with no takes in the drafts folder is left alone. A set that is not in the contract yet (its base block only
inherits another faction's voice) gets its own blocks and contract entry.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MF = ROOT / "mods" / "rtsai" / "modern-factions"
AUDIO = MF / "audio"
CONTRACT = ROOT / "mods" / "rtsai" / "standalone" / "audio" / "voice-language-contract.json"
PREFIX = "ra2|modern-factions/audio/"

spec = importlib.util.spec_from_file_location("voice_candidates", ROOT / "tools" / "voice-candidates.py")
VC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(VC)


def short(faction: str, voice_set: str) -> str:
    name = voice_set.removeprefix("R2").removesuffix("Voice").lower()
    for cut in ("saudi", faction.replace("-", "")):
        name = name.removeprefix(cut)
    return name or "unit"


def key_language(native: str) -> str:
    """The language tag in a native take's key and file name; an English faction's own lines are the English takes."""
    return "en" if native.startswith("en") else native


def file_name(faction: str, voice_set: str, line_id: str, lang: str) -> str:
    return f"v2-{faction}-{short(faction, voice_set)}-{line_id}-{lang.lower()}"


def pools(script: dict, s: dict) -> dict[str, dict[str, list[str]]]:
    """event -> {"faction": [...], "english": [...]} as ra2| references without extension."""
    by_slot: dict[str, list[dict]] = {}
    for line in s["lines"]:
        by_slot.setdefault(line["slot"], []).append(line)
    plan = {"Select": ["select", "flavour"], "Move": ["move"], "Attack": ["attack"],
            "Action": ["ability"] if by_slot.get("ability") else ["attack"], "Build": ["select"]}
    plan["Demolish"] = plan["Action"]
    out = {}
    for event, slots in plan.items():
        lines = [l for slot in slots for l in by_slot.get(slot, [])]
        out[event] = {"faction": [PREFIX + file_name(script["faction"], s["voiceSet"], l["id"], key_language(script["nativeLanguage"])) for l in lines],
                      "english": [PREFIX + file_name(script["faction"], s["voiceSet"], l["id"], "en") for l in lines]}
    return out


def rewrite_block(text: str, header: str, events: dict[str, list[str]], note: str | None) -> str:
    """Replace the listed event lines inside the `header:` block (tab-indented MiniYaml); keep everything else."""
    m = re.search(rf"^{re.escape(header)}:\n((?:[\t#].*\n|\n(?=\t))*)", text, re.M)
    if not m:
        raise SystemExit(f"block {header} not found")
    body = m.group(1)
    lines = body.split("\n")
    out, seen = [], set()
    for row in lines:
        if row.startswith("\t# v2 voices"):
            continue
        k = re.match(r"^\t\t(\w+):", row)
        if k and k.group(1) in events:
            if k.group(1) not in seen:
                out.append(f"\t\t{k.group(1)}: {', '.join(events[k.group(1)])}")
                seen.add(k.group(1))
            continue
        out.append(row)
    missing = [e for e in events if e not in seen]
    if missing:  # events the block does not list yet go right after Voices:
        i = next(i for i, r in enumerate(out) if r.strip() == "Voices:")
        out[i + 1:i + 1] = [f"\t\t{e}: {', '.join(events[e])}" for e in missing]
    if note:
        out.insert(0, f"\t# v2 voices (owner pick 20 Dec 2026, tools/voice-ship.py). {note}")
    return text[:m.start(1)] + "\n".join(out) + text[m.end(1):]


NEW_FACTIONS = ("usa", "poland", "orchid", "rusfed", "ukr")  # got their own voices on 23 Dec 2026
NEW_SET_EVENTS = ("Select", "Move", "Attack", "Action")
DEATHS = "igidia, igidib, igidic"


def add_new_set(contract: dict, yaml_text: dict[Path, str], faction: str, vs: str) -> None:
    """Give a set that only borrowed another faction's voice its own base, __faction and __en blocks."""
    source, languages = MF / f"{faction}-voices.yaml", MF / "voice-language.yaml"
    text = yaml_text.get(source) or source.read_text(encoding="utf-8")
    block = (f"{vs}:\n\tInherits: ^InfantryDeath\n\tDefaultVariant: .wav\n\tVoices:\n"
             + "".join(f"\t\t{e}:\n" for e in NEW_SET_EVENTS) + f"\t\tDie: {DEATHS}\n")
    text, count = re.subn(rf"^{re.escape(vs)}:\n\tInherits: \w+__en\n", block, text, flags=re.M)
    if count != 1:
        raise SystemExit(f"{vs}: expected one borrowed block in {source.name}, found {count}")
    yaml_text[source] = text
    text = yaml_text.get(languages) or languages.read_text(encoding="utf-8")
    blocks = "\n".join(f"{vs}__{side}:\n\tInherits: {vs}\n\tVoices:\n" + "".join(f"\t\t{e}:\n" for e in NEW_SET_EVENTS)
                       for side in ("faction", "en"))
    head, mark, tail = text.partition(CLASSIC_BEGIN)
    yaml_text[languages] = head.rstrip("\n") + "\n\n" + blocks + ("\n" + mark + tail if mark else "")
    contract["voiceSets"][vs] = {"source": source.name, "events": {e: {} for e in NEW_SET_EVENTS}}


CLASSIC_SCRIPTS = ROOT / "docs" / "voice-scripts" / "classic"
CLASSIC_BEGIN = "# --- classic countries' native voices: generated by tools/voice-ship.py --classic; do not edit by hand ---"
CLASSIC_END = "# --- end of classic countries' native voices ---"


def classic(args, ffmpeg: str) -> int:
    """<set>__<country> native sets for the classic RA2 countries (RTSAIVoiced picks them with the faction-language
    setting); the base sets and their English pools stay RA2's originals. Owner's yes, 21 Dec 2026."""
    drafts = args.drafts
    manifest = VC.load_manifest(drafts)
    base_text = (ROOT / "mods" / "rtsai" / "audio" / "voices.yaml").read_text(encoding="utf-8")
    prov = json.loads((AUDIO / "PROVENANCE.json").read_text(encoding="utf-8"))
    records = [r for r in prov["voice_lines"] if not r["filename"].startswith("v2c-")]
    blocks, new_records, missing = [], [], []
    VC.SCRIPTS = CLASSIC_SCRIPTS
    for script in VC.load_scripts():
        country, native = script["faction"], script["nativeLanguage"]
        for s in script["sets"]:
            vs = s["voiceSet"]
            m = re.search(rf"^{vs}:\n((?:\t.*\n|#.*\n)+)", base_text, re.M)
            if not m:
                raise SystemExit(f"{vs} is not in mods/rtsai/audio/voices.yaml")
            base_events = set(re.findall(r"^\t\t(\w+):", m.group(1), re.M)) - {"america", "germany", "england", "france",
                                                                              "korea", "cuba", "libya", "iraq", "russia"}
            by_slot: dict[str, list[dict]] = {}
            for line in s["lines"]:
                by_slot.setdefault(line["slot"], []).append(line)
            act = ["ability"] if by_slot.get("ability") else ["attack"]
            plan = {"Select": ["select", "flavour"], "Move": ["move"], "Attack": ["attack"], "Feedback": ["feedback"],
                    "Action": act, "Deploy": act, "Build": ["select"]}
            events, used = {}, set()
            for event, slots in plan.items():
                lines = [l for slot in slots for l in by_slot.get(slot, [])]
                if event in base_events and lines:
                    events[event] = lines
                    used |= {l["id"] for l in lines}
            for line in s["lines"]:
                if line["id"] not in used:
                    continue
                key = f"{country}/{vs}/{line['id']}-{native}"
                wav, rec = drafts / "wav" / (key + ".wav"), manifest.get(key)
                if not wav.exists() or not rec or "error" in rec:
                    missing.append(key)
                    continue
                name = f"v2c-{country}-{vs.removesuffix('Voice').lower()}-{line['id']}-{native.lower()}.wav"
                dest = AUDIO / name
                if not args.dry_run:
                    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-ar", "22050", "-ac", "1",
                                    "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                                    str(dest)], check=True)
                sha = hashlib.sha256(dest.read_bytes()).hexdigest() if dest.exists() else ""
                new_records.append({
                    "filename": name, "language": native, "text": rec.get("text"), "translation": line["en"],
                    "role": s["persona"]["name"], "slot": line["slot"], "voiceSet": f"{vs}__{country}",
                    "engine": rec.get("engine"), "engine_id": rec.get("engine_id"), "model": rec.get("model"),
                    "license": rec.get("license"), "voice": rec.get("voice"), "qa": rec.get("qa"), "takes": rec.get("takes"),
                    "processing": rec.get("processing"), "cost_usd_estimate": rec.get("usd_estimate"),
                    "sample_rate": 22050, "channels": 1, "sample_width_bits": 16, "sha256": sha,
                    "synthetic_voice_disclosed": True, "human_approved": False,
                    "source": f"{drafts.name}/wav/{key}.wav (owner's yes 21 Dec 2026, Review inbox voice-classic-*)",
                    "shipped_at": dt.date.today().isoformat(), "generator": "tools/voice-candidates.py + tools/voice-ship.py --classic"})
            ref = lambda l: PREFIX + f"v2c-{country}-{vs.removesuffix('Voice').lower()}-{l['id']}-{native.lower()}"
            rows = [f"{vs}__{country}:", f"\tInherits: {vs}"]
            if "Prefixes:" in m.group(1) or vs == "EngineerVoice":  # RA2's per-side file prefixes (iena/iens) must not touch these
                # A list replaces the inherited one: keep ^InfantryDeath's own (Zapped, Burned, Melted, PsyCrush).
                inherited = ["Zapped", "Burned", "Melted", "PsyCrush"]
                rows.append(f"\tDisablePrefixes: {', '.join(inherited + [e for e in events if e not in inherited])}")
            rows.append("\tVoices:")
            rows += [f"\t\t{e}: {', '.join(ref(l) for l in ls)}" for e, ls in events.items()]
            blocks.append("\n".join(rows))
    if missing:
        print("missing takes (left out):", *missing[:20], sep="\n  ")
    path = MF / "voice-language.yaml"
    text = path.read_text(encoding="utf-8")
    text = re.sub(rf"\n*{re.escape(CLASSIC_BEGIN)}.*?{re.escape(CLASSIC_END)}\n?", "\n", text, flags=re.S).rstrip("\n")
    section = (f"\n\n{CLASSIC_BEGIN}\n# Native lines for the classic countries (OpenAI gpt-4o-mini-tts, synthetic). With the faction-language\n"
               "# setting RTSAIVoiced prefers <set>__<country>; the base sets and English stay RA2's originals.\n\n"
               + "\n\n".join(blocks) + f"\n{CLASSIC_END}\n")
    prov["voice_lines"] = records + new_records
    prov["updated"] = dt.date.today().isoformat()
    if args.dry_run:
        print(f"dry run: {len(blocks)} country sets, {len(new_records)} files")
        return 0
    path.write_text(text + section, encoding="utf-8", newline="\n")
    (AUDIO / "PROVENANCE.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    size = sum((AUDIO / r["filename"]).stat().st_size for r in new_records)
    print(f"shipped {len(blocks)} country sets, {len(new_records)} files ({size / 1e6:.0f} MB)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--drafts", type=Path, default=Path("D:/Generated/RTSAI/voice-candidates-20261215-v2"))
    ap.add_argument("--faction", action="append")
    ap.add_argument("--set", action="append")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--classic", action="store_true",
                    help="the classic countries: <set>__<country> native sets from --drafts (default voice-classic-20261220)")
    args = ap.parse_args()
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")
    if args.classic:
        if args.drafts == Path("D:/Generated/RTSAI/voice-candidates-20261215-v2"):
            args.drafts = Path("D:/Generated/RTSAI/voice-classic-20261220")
        return classic(args, ffmpeg)
    manifest = VC.load_manifest(args.drafts)
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    prov = json.loads((AUDIO / "PROVENANCE.json").read_text(encoding="utf-8"))
    yaml_text: dict[Path, str] = {}
    scripts = [(script, [s for s in script["sets"] if (not args.set or s["voiceSet"] in args.set)
                         and any(k.startswith(f"{script['faction']}/{s['voiceSet']}/") for k in manifest)])
               for script in VC.load_scripts(args.faction)]
    replaced = tuple(f"v2-{script['faction']}-{short(script['faction'], s['voiceSet'])}-" for script, sets in scripts for s in sets)
    clips = [c for c in contract["clips"] if not c["file"].startswith(replaced)]
    records = [r for r in prov["voice_lines"] if not r["filename"].startswith(replaced)]
    new_clips, new_records, shipped, missing_takes = [], [], [], []
    for script, sets in scripts:
        native = key_language(script["nativeLanguage"])
        for s in sets:
            vs = s["voiceSet"]
            if vs not in contract["voiceSets"]:
                add_new_set(contract, yaml_text, script["faction"], vs)
            source = MF / contract["voiceSets"][vs]["source"]
            ev = pools(script, s)
            pick = ("23 Dec 2026, not reviewed by a native speaker" if script["faction"] in NEW_FACTIONS
                    else "owner pick 20 Dec 2026, Review inbox voice2-*")
            used = {l["id"] for l in s["lines"] if l["slot"] != "feedback"}
            unused = [l for l in s["lines"] if l["slot"] == "feedback"]
            for line in s["lines"]:
                if line["id"] not in used:
                    continue
                for lang in dict.fromkeys(("en", native)):
                    key = f"{script['faction']}/{vs}/{line['id']}-{lang}"
                    wav = args.drafts / "wav" / (key + ".wav")
                    rec = manifest.get(key)
                    if not wav.exists() or not rec or "error" in rec:
                        missing_takes.append(key)
                        continue
                    name = file_name(script["faction"], vs, line["id"], lang) + ".wav"
                    dest = AUDIO / name
                    if not args.dry_run:
                        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav), "-ar", "22050",
                                        "-ac", "1", "-c:a", "pcm_s16le", "-map_metadata", "-1", "-fflags", "+bitexact",
                                        "-flags:a", "+bitexact", str(dest)], check=True)
                    sha = hashlib.sha256(dest.read_bytes()).hexdigest() if dest.exists() else ""
                    openai = rec.get("engine_id") == "openai"
                    voice = rec.get("voice") or {}
                    new_clips.append({"file": name, "language": "en-US" if lang == "en" else native, "speaker": vs,
                                      "voice": voice.get("openai_voice") or voice.get("kokoro_voicepacks"), "sha256": sha,
                                      "engine": rec.get("engine_id"), "model": rec.get("model"), "text": rec.get("text"),
                                      "humanApproved": False})
                    new_records.append({
                        "filename": name, "language": "en-US" if lang == "en" else native, "text": rec.get("text"),
                        "translation": line["en"], "role": s["persona"]["name"], "slot": line["slot"], "voiceSet": vs,
                        "engine": rec.get("engine"), "engine_id": rec.get("engine_id"), "model": rec.get("model"),
                        "model_revision": rec.get("model_revision"), "license": rec.get("license"), "voice": voice,
                        "qa": rec.get("qa"), "takes": rec.get("takes"), "processing": rec.get("processing"),
                        "cost_usd_estimate": rec.get("usd_estimate") if openai else 0,
                        "sample_rate": 22050, "channels": 1, "sample_width_bits": 16, "sha256": sha,
                        "synthetic_voice_disclosed": True, "human_approved": False,
                        "source": f"{args.drafts.name}/wav/{key}.wav ({pick})",
                        "shipped_at": dt.date.today().isoformat(), "generator": "tools/voice-candidates.py + tools/voice-ship.py"})
            # YAML: base set native only, __faction native, __en English.
            note = ("Feedback lines (no engine event) not shipped: " + "; ".join(f"{l['id']} \"{l['en']}\"" for l in unused)
                    if unused else None)
            for path, header, pool, n in ((source, vs, "faction", note), (MF / "voice-language.yaml", vs + "__faction", "faction", None),
                                          (MF / "voice-language.yaml", vs + "__en", "english", None)):
                text = yaml_text.get(path) or path.read_text(encoding="utf-8")
                yaml_text[path] = rewrite_block(text, header, {e: p[pool] for e, p in ev.items()
                                                               if e in contract["voiceSets"][vs]["events"]}, n)
            for e in contract["voiceSets"][vs]["events"]:
                contract["voiceSets"][vs]["events"][e] = ev[e]
            shipped.append(vs)
    if missing_takes:
        print("missing takes (left out):", *missing_takes[:20], sep="\n  ")
    contract["clips"] = clips + new_clips
    prov["voice_lines"] = records + new_records
    prov["updated"] = dt.date.today().isoformat()
    prov["engines"]["openai"] = {
        "engine": "OpenAI text-to-speech (gpt-4o-mini-tts)", "model": VC.OPENAI_TTS_MODEL,
        "voices": "OpenAI's stock synthetic voices (no cloning; no real person imitated)",
        "license": "OpenAI API terms: the customer owns the output and may use it commercially; disclose that the voice is AI",
        "license_evidence": "https://openai.com/policies/terms-of-use (Content: output assigned to the customer); "
                            "https://platform.openai.com/docs/guides/text-to-speech (disclose AI-generated voices)",
        "used_for": "v2-* native lines in Arabic (ar-LB, ar-YE, ar-SA), Hebrew, Persian and Turkish, owner's pick on 20 Dec 2026; Polish, "
                    "Ukrainian, Russian and Taiwanese Mandarin (zh-TW) since 23 Dec 2026"}
    if "v2-*" not in prov["policy"]:
        prov["policy"] += (" Exception since 20 Dec 2026 (owner's choice): the v2-* Arabic, Hebrew, Persian and Turkish lines "
                           "come from OpenAI's API with its stock synthetic voices, not a local engine; nothing is cloned.")
    if "zh-TW" not in prov["policy"]:
        prov["policy"] += (" Since 23 Dec 2026 the same holds for the v2-* lines of Poland (pl-PL), Ukraine (uk-UA), the "
                           "Russian Federation (ru-RU) and Orchid Shield (zh-TW).")
    if args.dry_run:
        print(f"dry run: {len(shipped)} sets, {len(new_records)} files")
        return 0
    for path, text in yaml_text.items():
        path.write_text(text, encoding="utf-8", newline="\n")
    CONTRACT.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (AUDIO / "PROVENANCE.json").write_text(json.dumps(prov, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    size = sum((AUDIO / r["filename"]).stat().st_size for r in new_records)
    print(f"shipped {len(shipped)} sets, {len(new_records)} files ({size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
