#!/usr/bin/env python3
"""Candidate voice packs with personality for the modern factions, for the owner's Review inbox.

The scripts are docs/voice-scripts/<faction>.json (one persona per voice set; select, move, attack, feedback and
flavour lines, each in English and the faction's language). This tool speaks them with the same licensed local
engines as the shipped sets (companion/scripts/voice_engines.py: Kokoro for English, Chatterbox for Mandarin, Whisper
QA) plus OpenAI gpt-4o-mini-tts with a dialect and persona instruction for Arabic, Hebrew, Persian and Turkish (picked
after the 14 Dec bake-off; `--engine local` brings back Chatterbox and MOSS there) and, since 23 Dec, for Polish,
Ukrainian, Russian and Taiwanese Mandarin (a faction whose language is English gets the English takes only), and films one short clip per voice
set for /admin/review. The OpenAI key comes from OPENAI_API_KEY or AI/betenshi-console/.env.

Nothing here touches the game. Drafts stay outside git (default D:/Generated/RTSAI/voice-candidates-20261206) until
the owner approves them; shipping approved lines is a later step through the usual voice YAML.

  python tools/voice-candidates.py generate [--faction yemen] [--set R2YemenghostVoice] [--device cuda]
      [--reuse-from D:/Generated/RTSAI/voice-candidates-20261206] [--engine openai|local]
  python tools/voice-candidates.py films --cards <folder of card PNGs>
  python tools/voice-candidates.py list

Run `generate` in the voice environment described in voice_engines.py (GPU recommended; read
AI/logs/gpu-claim.txt first). It is resumable: lines whose WAV exists are skipped. `films` needs ffmpeg only and
writes <out>/review/clips.json for `node tools/review.mjs add <out>/review` in RTSAI-Web.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "docs" / "voice-scripts"
DEFAULT_OUT = Path(os.environ.get("RTSAI_VOICE_CANDIDATES", "D:/Generated/RTSAI/voice-candidates-20261215-v2"))
ICONS = ROOT / "mods" / "rtsai" / "modern-factions" / "icons"

# A distinct synthetic speaker per voice set (Kokoro voicepacks or their mean; no real person), so each persona sounds
# like a different person. The observer's Hebrew is written in the feminine, so she gets a female blend.
SET_SPEAKERS: dict[str, tuple[tuple[str, ...], str]] = {
    "R2ChinainfantryVoice": (("am_puck", "am_liam"), "a"),
    "R2ChinavehicleVoice": (("am_fenrir", "am_onyx"), "a"),
    "R2ChinaairVoice": (("am_eric",), "a"),
    "R2ChinanavalVoice": (("bm_george", "am_santa"), "b"),
    "R2ChinaredspearVoice": (("am_onyx", "am_echo"), "a"),
    "R2IraninfantryVoice": (("am_michael", "am_liam"), "a"),
    "R2IranvehicleVoice": (("am_michael", "bm_george"), "b"),
    "R2IrandroneVoice": (("am_puck", "am_echo"), "a"),
    "R2IranairVoice": (("am_eric", "bm_lewis"), "b"),
    "R2IrannavalVoice": (("bm_daniel", "am_santa"), "b"),
    "R2IranshadowVoice": (("bm_fable", "am_onyx"), "b"),
    "R2IsraelinfantryVoice": (("am_puck", "bm_lewis"), "a"),
    "R2IsraelvehicleVoice": (("am_onyx", "am_adam"), "a"),
    "R2IsraelairVoice": (("am_eric", "am_adam"), "a"),
    "R2IsraelnavalVoice": (("bm_george", "am_michael"), "b"),
    "R2IsraelobserverVoice": (("af_nicole", "bf_emma"), "a"),
    "R2IsraelreconVoice": (("am_echo", "bm_daniel"), "a"),
    "R2LebanoninfantryVoice": (("am_fenrir", "am_michael"), "a"),
    "R2LebanonvehicleVoice": (("bm_george", "am_puck"), "b"),
    "R2LebanonnavalVoice": (("am_santa", "bm_lewis"), "b"),
    "R2LebanonspotterVoice": (("bm_daniel", "am_echo"), "b"),
    "R2LebanonscoutVoice": (("am_liam", "am_fenrir"), "a"),
    "R2LebanonfpvVoice": (("am_puck",), "a"),
    "R2LebanondroneVoice": (("am_onyx", "bm_fable"), "b"),
    "R2SaudiinfantryVoice": (("bm_george",), "b"),
    "R2SaudijtacVoice": (("am_liam", "bm_lewis"), "b"),
    "R2SaudifalconVoice": (("bm_fable", "am_onyx"), "b"),
    "R2SaudivehicleVoice": (("am_adam", "am_eric"), "a"),
    "R2SaudiairVoice": (("am_eric", "bm_daniel"), "a"),
    "R2SaudinavalVoice": (("bm_fable", "am_santa"), "b"),
    "R2TurkeyairVoice": (("am_eric", "am_puck"), "a"),
    "R2TurkeygreywolfVoice": (("bm_george", "am_onyx"), "b"),
    "R2TurkeyinfantryVoice": (("am_liam", "am_puck"), "a"),
    "R2TurkeynavalVoice": (("am_santa", "bm_george"), "b"),
    "R2TurkeyvehicleVoice": (("am_fenrir",), "a"),
    "R2YemeninfantryVoice": (("am_fenrir", "bm_fable"), "a"),
    "R2YemenvehicleVoice": (("am_puck", "am_fenrir"), "a"),
    "R2YemennavalVoice": (("bm_lewis", "am_santa"), "b"),
    "R2YemendroneVoice": (("am_liam", "am_echo"), "a"),
    "R2YemenspotterVoice": (("bm_daniel", "am_puck"), "b"),
    "R2YemenghostVoice": (("bm_fable", "am_echo"), "b"),
    # United States, Poland, Orchid Shield, Russian Federation and Ukraine (23 Dec 2026).
    "R2UsaairVoice": (("am_michael", "am_eric"), "a"),
    "R2UsavehicleVoice": (("am_onyx", "am_fenrir"), "a"),
    "R2PolandvehicleVoice": (("bm_george", "am_fenrir"), "b"),
    "R2OrchidinfantryVoice": (("am_liam", "am_eric"), "a"),
    "R2OrchidvehicleVoice": (("bm_lewis", "am_michael"), "a"),
    "R2OrchiddroneVoice": (("af_bella", "af_nicole"), "a"),
    "R2OrchidnavalVoice": (("bm_daniel", "bm_george"), "b"),
    "R2RusfedinfantryVoice": (("am_echo", "am_onyx"), "a"),
    "R2RusfedvehicleVoice": (("am_onyx", "bm_george"), "b"),
    "R2RusfeddroneVoice": (("bm_fable", "am_liam"), "b"),
    "R2RusfedairVoice": (("bm_lewis", "am_adam"), "b"),
    "R2RusfednavalVoice": (("am_onyx", "am_santa"), "b"),
    "R2UkrinfantryVoice": (("am_michael", "am_fenrir"), "a"),
    "R2UkrvehicleVoice": (("am_santa", "am_fenrir"), "b"),
    "R2UkrdroneVoice": (("af_heart", "bf_emma"), "a"),
    "R2UkrfpvVoice": (("am_puck", "am_adam"), "a"),
    "R2UkrnavalVoice": (("bm_daniel", "am_michael"), "b"),
}

# Native languages spoken by OpenAI gpt-4o-mini-tts with a dialect and persona instruction (owner chose OpenAI for
# these after the 14 Dec bake-off, voice-bakeoff-*). Mandarin stays on Chatterbox and English on Kokoro.
OPENAI_TTS_MODEL = "gpt-4o-mini-tts-2025-12-15"
OPENAI_PRICE = {"text_in": 0.60, "audio_out": 12.00}  # USD per million tokens; audio ~1,250 tokens a minute (estimate)
OPENAI_DIALECT: dict[str, str] = {
    "ar-LB": "Lebanese Levantine Arabic (shami, as spoken in Mount Lebanon), not Modern Standard Arabic",
    "ar-YE": "Yemeni Arabic (Sanaani dialect), not Modern Standard Arabic",
    "ar-SA": "Saudi Arabic (Najdi dialect, as spoken in Riyadh), not Modern Standard Arabic",
    "he-IL": "native modern Israeli Hebrew",
    "fa-IR": "native Tehrani Persian (Farsi)",
    "tr-TR": "native Istanbul Turkish",
    # The classic countries (docs/voice-scripts/classic, 20 Dec 2026).
    "de-DE": "native standard German (Hochdeutsch)",
    "fr-FR": "native standard metropolitan French",
    "ko-KR": "native standard Seoul Korean",
    "ru-RU": "native Moscow Russian",
    "pl-PL": "native standard Polish (as spoken in Warsaw)",
    "uk-UA": "native Kyiv Ukrainian, with Ukrainian vowels and a soft h for г, not a Russian accent",
    "zh-TW": "Taiwanese Mandarin (Guoyu as spoken in Taipei: soft consonants, no Beijing r-colouring)",
    "es-CU": "Cuban Spanish as spoken in Havana (soft, dropped s's), not Castilian or neutral Latin American Spanish",
    "ar-IQ": "Baghdadi Iraqi Arabic (q said as g, k often as ch), not Modern Standard Arabic",
    "ar-LY": "Tripoli Libyan Arabic (q said as g), not Modern Standard Arabic",
}
# One fixed OpenAI voice per set, matched to its persona (age, warmth, pace); the observer is a woman.
SET_OPENAI_VOICE: dict[str, str] = {
    "R2IraninfantryVoice": "verse", "R2IranvehicleVoice": "onyx", "R2IrandroneVoice": "echo",
    "R2IranairVoice": "ash", "R2IrannavalVoice": "ballad", "R2IranshadowVoice": "cedar",
    "R2IsraelinfantryVoice": "verse", "R2IsraelvehicleVoice": "onyx", "R2IsraelairVoice": "ash",
    "R2IsraelnavalVoice": "ballad", "R2IsraelobserverVoice": "marin", "R2IsraelreconVoice": "fable",
    "R2LebanoninfantryVoice": "cedar", "R2LebanonvehicleVoice": "ash", "R2LebanonnavalVoice": "ballad",
    "R2LebanonspotterVoice": "fable", "R2LebanonscoutVoice": "verse", "R2LebanonfpvVoice": "echo",
    "R2LebanondroneVoice": "onyx",
    "R2SaudiinfantryVoice": "cedar", "R2SaudijtacVoice": "ash", "R2SaudifalconVoice": "onyx",
    "R2SaudivehicleVoice": "verse", "R2SaudiairVoice": "alloy", "R2SaudinavalVoice": "ballad",
    "R2TurkeyairVoice": "verse", "R2TurkeygreywolfVoice": "cedar", "R2TurkeyinfantryVoice": "echo",
    "R2TurkeynavalVoice": "onyx", "R2TurkeyvehicleVoice": "ash",
    "R2YemeninfantryVoice": "onyx", "R2YemenvehicleVoice": "echo", "R2YemennavalVoice": "ballad",
    "R2YemendroneVoice": "verse", "R2YemenspotterVoice": "ash", "R2YemenghostVoice": "cedar",
    "R2PolandvehicleVoice": "onyx",
    "R2OrchidinfantryVoice": "echo", "R2OrchidvehicleVoice": "cedar", "R2OrchiddroneVoice": "coral",
    "R2OrchidnavalVoice": "ballad",
    "R2RusfedinfantryVoice": "ash", "R2RusfedvehicleVoice": "onyx", "R2RusfeddroneVoice": "fable",
    "R2RusfedairVoice": "cedar", "R2RusfednavalVoice": "ballad",
    "R2UkrinfantryVoice": "cedar", "R2UkrvehicleVoice": "onyx", "R2UkrdroneVoice": "nova", "R2UkrfpvVoice": "echo",
    "R2UkrnavalVoice": "ballad",
}
# The classic countries share RA2's set names, so their voices are keyed <faction>/<set>. Iraq has nine sets for eight
# male voices: the Flak Troopers share the conscripts' voice (both young Baghdadi men).
CLASSIC_OPENAI_VOICE: dict[str, str] = {
    "cuba/ConscriptVoice": "echo", "cuba/EngineerVoice": "ballad", "cuba/SovietVehicleVoice": "ash",
    "cuba/SovietNavalVoice": "fable", "cuba/FlakTrooperVoice": "alloy", "cuba/TeslaTrooperVoice": "cedar",
    "cuba/CrazyIvanVoice": "verse", "cuba/KirovVoice": "onyx",
    "france/GIVoice": "echo", "france/EngineerVoice": "cedar", "france/AlliedVehicleVoice": "fable",
    "france/AlliedNavalVoice": "ballad", "france/HarrierVoice": "ash", "france/RocketeerVoice": "verse",
    "germany/GIVoice": "echo", "germany/EngineerVoice": "ballad", "germany/AlliedVehicleVoice": "cedar",
    "germany/AlliedNavalVoice": "onyx", "germany/HarrierVoice": "ash", "germany/RocketeerVoice": "verse",
    "iraq/ConscriptVoice": "echo", "iraq/EngineerVoice": "ballad", "iraq/SovietVehicleVoice": "cedar",
    "iraq/SovietNavalVoice": "fable", "iraq/FlakTrooperVoice": "echo", "iraq/TeslaTrooperVoice": "ash",
    "iraq/CrazyIvanVoice": "verse", "iraq/KirovVoice": "onyx", "iraq/DesolatorVoice": "alloy",
    "korea/GIVoice": "echo", "korea/EngineerVoice": "verse", "korea/AlliedVehicleVoice": "ash",
    "korea/AlliedNavalVoice": "ballad", "korea/HarrierVoice": "fable", "korea/RocketeerVoice": "alloy",
    "korea/BlackEagleVoice": "cedar",
    "libya/ConscriptVoice": "echo", "libya/EngineerVoice": "ballad", "libya/SovietVehicleVoice": "cedar",
    "libya/SovietNavalVoice": "ash", "libya/FlakTrooperVoice": "alloy", "libya/TeslaTrooperVoice": "verse",
    "libya/CrazyIvanVoice": "fable", "libya/KirovVoice": "onyx",
    "russia/ConscriptVoice": "echo", "russia/EngineerVoice": "ballad", "russia/SovietVehicleVoice": "cedar",
    "russia/SovietNavalVoice": "fable", "russia/FlakTrooperVoice": "alloy", "russia/TeslaTrooperVoice": "ash",
    "russia/CrazyIvanVoice": "verse", "russia/KirovVoice": "onyx",
}
FEMALE_SETS = {"R2IsraelobserverVoice", "R2OrchiddroneVoice", "R2UkrdroneVoice"}
MALE_VOICES = ("ash", "fable", "cedar", "alloy", "verse", "onyx", "echo", "ballad")
FEMALE_VOICES = ("marin", "coral", "shimmer", "nova", "sage")


def openai_voice(script: dict, s: dict) -> str:
    """The set's fixed voice; a set with none listed gets a fallback from the persona's age, one
    not yet used by another set of the same faction where possible. Deterministic: same scripts, same voices."""
    if s["voiceSet"] in SET_OPENAI_VOICE:
        return SET_OPENAI_VOICE[s["voiceSet"]]
    if f"{script['faction']}/{s['voiceSet']}" in CLASSIC_OPENAI_VOICE:
        return CLASSIC_OPENAI_VOICE[f"{script['faction']}/{s['voiceSet']}"]
    who = (s["persona"].get("who", "") + " " + s["persona"].get("name", "")).lower()
    if s["voiceSet"] in FEMALE_SETS or any(w in who for w in (" she ", " her ", "woman", "female")):
        order = FEMALE_VOICES
    elif re.search(r"sixt|fift|grey|weathered|veteran|(?<!year-)\bold\b", who):
        order = ("onyx", "ballad", "cedar", "fable", "ash", "alloy", "verse", "echo")
    elif re.search(r"nineteen|twent|teen|young|\bboy", who):
        order = ("echo", "verse", "ash", "alloy", "fable", "cedar", "onyx", "ballad")
    else:
        order = MALE_VOICES
    taken = set()
    for other in script["sets"]:
        if other is s:
            break
        taken.add(openai_voice(script, other))
    return next((v for v in order if v not in taken), order[0])

# Crews talk over radio; infantry and the single-unit specialists are heard in the field.
RADIO_WORDS = ("vehicle", "air", "naval", "drone", "fpv")
RADIO = ("highpass=f=220,lowpass=f=5400,acompressor=threshold=-20dB:ratio=2.7:attack=6:release=90,"
         "loudnorm=I=-18:TP=-2:LRA=7")
FIELD = ("highpass=f=110,lowpass=f=7600,acompressor=threshold=-22dB:ratio=2.2:attack=5:release=80,"
         "loudnorm=I=-17:TP=-1.5:LRA=8")
SLOT_ORDER = ("select", "move", "attack", "ability", "feedback", "flavour")
FRONT = "look-and-sound"


def unit_names() -> dict[str, str]:
    import re
    names = {}
    for ftl in (ROOT / "mods" / "rtsai" / "modern-factions").glob("*messages.ftl"):
        for m in re.finditer(r"^[a-z0-9]+-(r2[a-z0-9]+)-name = (.+)$", ftl.read_text(encoding="utf-8"), re.M):
            names[m.group(1)] = m.group(2).strip()
    return names


def load_scripts(factions: list[str] | str | None = None) -> list[dict]:
    if isinstance(factions, str):
        factions = [factions]
    out = []
    for path in sorted(SCRIPTS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if factions and data["faction"] not in factions:
            continue
        out.append(data)
    return out


def faction_manifest(out: Path, faction: str) -> Path:
    return out / "manifests" / f"{faction}.json"


def load_manifest(out: Path) -> dict[str, dict]:
    """Every take's record. Each generate process writes one file per faction (manifests/<faction>.json), so several
    processes can run at once; the older single manifest.json is still read. A record whose WAV rendered wins over an
    error record for the same take."""
    merged: dict[str, dict] = {}
    files = [out / "manifest.json"] + sorted((out / "manifests").glob("*.json"))
    for path in files:
        if not path.exists():
            continue
        for key, rec in json.loads(path.read_text(encoding="utf-8")).get("lines", {}).items():
            if key not in merged or "error" in merged[key] or "error" not in rec:
                merged[key] = rec
    return merged


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def is_radio(voice_set: str) -> bool:
    name = voice_set.lower()
    return any(word in name for word in RADIO_WORDS)


def speaker_id(voice_set: str) -> str:
    return "cand-" + voice_set.lower()


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as f:
        return f.getnframes() / f.getframerate()


def openai_key() -> str:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    env = ROOT.parents[2] / "AI" / "betenshi-console" / ".env"
    for row in env.read_text(encoding="utf-8").splitlines() if env.exists() else []:
        if row.startswith("OPENAI_API_KEY="):
            return row.split("=", 1)[1].strip().strip('"')
    sys.exit("no OPENAI_API_KEY (environment or AI/betenshi-console/.env)")


def openai_direction(script: dict, s: dict, language: str) -> str:
    p = s["persona"]
    who = "The speaker is a woman. " if s["voiceSet"] in FEMALE_SETS else ""
    return (f"Speak {OPENAI_DIALECT[language]}, with a native speaker's accent and rhythm. {who}You are {p['name']}: "
            f"{p['who']} Faction voice: {script.get('voiceDirection', '')} This is a short unit voice line in a "
            f"real-time strategy game, heard {'over a field radio' if is_radio(s['voiceSet']) else 'in the field'}; "
            f"delivery: {p.get('delivery', 'natural')}. Say only the given words.")


def openai_speech(key: str, text: str, voice: str, instructions: str):
    """24 kHz mono float audio from the speech endpoint; waits and retries on rate limits and server errors."""
    import numpy as np
    body = json.dumps({"model": OPENAI_TTS_MODEL, "voice": voice, "input": text, "instructions": instructions,
                       "response_format": "pcm"}).encode()
    for attempt in range(12):
        req = urllib.request.Request("https://api.openai.com/v1/audio/speech", data=body,
                                     headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                pcm = r.read()
            return np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0, 24000
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"OpenAI {error.code}: {error.read()[:300]!r}") from None
            wait = min(120, float(error.headers.get("retry-after") or 0) or 2 ** attempt)
        except (urllib.error.URLError, TimeoutError) as error:
            wait = min(120, 2 ** attempt)
            print(f"  network: {error}", flush=True)
        print(f"  OpenAI busy; waiting {wait:.0f}s", flush=True)
        time.sleep(wait)
    raise RuntimeError("OpenAI kept refusing (rate limit) after 12 tries")


def simplified_map(script: dict) -> dict[int, int]:
    """Traditional -> simplified for the characters of a Taiwanese script (its lines carry both spellings), because
    Whisper answers Mandarin in either one and the error rate must not count that as a mistake."""
    pairs = {}
    for s in script["sets"]:
        for line in s["lines"]:
            pairs.update({ord(a): ord(b) for a, b in zip(line.get("native", ""), line.get("simplified", "")) if a != b})
    return pairs


def render_openai(synth, key: str, script: dict, s: dict, text: str, language: str, raw: Path,
                  tries: int = 3) -> dict:
    """Speak with gpt-4o-mini-tts, Whisper-check each take, keep the best of up to `tries` (stop at CER <= 0.05)."""
    import voice_engines as V
    fold = simplified_map(script)
    import soundfile as sf
    import numpy as np
    voice = openai_voice(script, s)
    instructions = openai_direction(script, s, language)
    lang = language.split("-")[0]
    takes, usd = [], 0.0
    for _ in range(tries):
        audio, rate = openai_speech(key, text, voice, instructions)
        usd += ((len(text) + len(instructions)) / 3 * OPENAI_PRICE["text_in"]
                + len(audio) / rate * 1250 / 60 * OPENAI_PRICE["audio_out"]) / 1e6
        take = synth._take(audio, rate, None, text, lang)
        if fold:
            take.cer = V.character_error_rate(V.normalize_for_cer(text.translate(fold), lang),
                                              V.normalize_for_cer(take.transcript.translate(fold), lang))
        takes.append(take)
        if takes[-1].cer <= 0.05:
            break
    best = min(takes, key=lambda take: (round(take.cer / 0.05), take.duration))
    peak = float(np.max(np.abs(best.audio))) or 1.0
    raw.parent.mkdir(parents=True, exist_ok=True)
    sf.write(raw, best.audio * (0.89 / peak), best.rate, subtype="FLOAT")
    return {"engine": "OpenAI text-to-speech", "engine_id": "openai", "model": OPENAI_TTS_MODEL,
            "license": "OpenAI API terms (output owned by the customer; disclose that the voice is AI)",
            "voice": {"openai_voice": voice, "instructions": instructions}, "language": language, "text": text,
            "takes": len(takes), "usd_estimate": round(usd, 6),
            "qa": {"asr_transcript": best.transcript, "cer": round(best.cer, 3)}}


def take_languages(native_lang: str, native_only: bool = False) -> tuple[str, ...]:
    """The takes a line needs: English and the faction's language, or English once when that is the faction's own."""
    if native_lang.startswith("en"):
        return ("en",)
    return ("native",) if native_only else ("en", "native")


def generate(args) -> int:
    sys.path.insert(0, str(ROOT / "companion" / "scripts"))
    import voice_engines as V  # noqa: E402

    for voice_set, (packs, accent) in SET_SPEAKERS.items():
        V.SPEAKERS[speaker_id(voice_set)] = V.Speaker(packs, accent)
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")
    out: Path = args.out
    synth = V.Synthesizer(device=args.device, seeds=args.seeds)
    api_key = openai_key() if args.engine == "openai" else None
    reuse = load_manifest(args.reuse_from) if args.reuse_from else {}
    scripts = load_scripts(args.faction)
    if args.reverse:
        scripts.reverse()
    manifests: dict[str, dict] = {}
    locks = out / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    try:
        for script in scripts:
            native_lang = script["nativeLanguage"]
            manifest_path = faction_manifest(out, script["faction"])
            manifest = manifests[script["faction"]] = (json.loads(manifest_path.read_text(encoding="utf-8"))
                                                       if manifest_path.exists() else {"lines": {}})
            for s in script["sets"]:
                if args.set and s["voiceSet"] not in args.set:
                    continue
                expressive_set = bool(s["persona"].get("expressive"))
                for line in s["lines"]:
                    for lang in take_languages(native_lang, args.native_only):
                        language = "en-US" if lang == "en" else native_lang
                        key = f"{script['faction']}/{s['voiceSet']}/{line['id']}-{'en' if lang == 'en' else language}"
                        dest = out / "wav" / (key + ".wav")
                        if dest.exists() and not args.force:
                            continue
                        # Another generate process may be on this take: skip it unless its lock is over 30 minutes old.
                        lock = locks / (key.replace("/", "__") + ".lock")
                        if lock.exists() and time.time() - lock.stat().st_mtime > 1800:
                            lock.unlink(missing_ok=True)
                        try:
                            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                        except FileExistsError:
                            continue
                        os.write(fd, str(os.getpid()).encode())
                        os.close(fd)
                        try:
                            if dest.exists() and not args.force:
                                continue
                            script_text = line["en"] if lang == "en" else line["native"]
                            tts_text = line.get("native_tts") if lang == "native" and line.get("native_tts") else script_text
                            expressive = expressive_set or line["slot"] == "feedback"
                            raw = out / "raw" / (key + ".wav")
                            raw.parent.mkdir(parents=True, exist_ok=True)
                            use_openai = bool(api_key) and language in OPENAI_DIALECT
                            old = args.reuse_from / "wav" / (key + ".wav") if args.reuse_from else None
                            if not use_openai and old and old.exists() and "error" not in reuse.get(key, {"error": 1}):
                                # Same engine as before (English on Kokoro, Mandarin on Chatterbox): copy that take.
                                dest.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copyfile(old, dest)
                                manifest["lines"][key] = {**reuse[key], "reused_from": str(args.reuse_from)}
                                write_json(manifest_path, manifest)
                                continue
                            print(f"{key}: {script_text}", flush=True)
                            try:
                                if use_openai:
                                    # The plain script, not native_tts: its pointing (niqqud) is for the local engines.
                                    record = render_openai(synth, api_key, script, s, script_text, language, raw)
                                else:
                                    record = synth.render(tts_text, language, speaker_id(s["voiceSet"]), raw,
                                                          expressive=expressive, script=script_text)
                            except Exception as error:  # keep going; the manifest says what failed
                                print(f"  FAILED: {error}", flush=True)
                                manifest["lines"][key] = {"error": str(error), "text": script_text}
                                write_json(manifest_path, manifest)
                                continue
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            chain = RADIO if is_radio(s["voiceSet"]) else FIELD
                            part = dest.with_name(dest.stem + ".part.wav")
                            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-af",
                                            chain, "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(part)], check=True)
                            os.replace(part, dest)
                            record.update({"faction": script["faction"], "voiceSet": s["voiceSet"], "lineId": line["id"],
                                           "slot": line["slot"], "en": line["en"], "processing": "ffmpeg " + chain,
                                           "seconds": round(wav_seconds(dest), 3), "synthetic_voice_disclosed": True,
                                           "status": "candidate, not approved"})
                            manifest["lines"][key] = record
                            write_json(manifest_path, manifest)
                        finally:
                            lock.unlink(missing_ok=True)
    finally:
        synth.close()
    lines = {k: v for k, v in load_manifest(out).items() if k.split("/")[0] in {s["faction"] for s in scripts}}
    bad = {k: v for k, v in lines.items() if "error" in v or (v.get("qa") or {}).get("cer", 0) > 0.25}
    usd = sum(v.get("usd_estimate", 0) for v in lines.values() if not v.get("reused_from"))
    print(f"done: {len(lines)} lines, {len(bad)} failed or doubtful (CER > 0.25); OpenAI about ${usd:.3f}")
    return 0


def native_engine(manifest: dict, faction: str, voice_set: str, language: str) -> str:
    for key, rec in manifest.items():
        if key.startswith(f"{faction}/{voice_set}/") and key.endswith("-" + language):
            if rec.get("engine_id") == "openai":
                return f"OpenAI gpt-4o-mini-tts ({rec['voice']['openai_voice']})"
            return str(rec.get("engine", "local"))
    return "?"


def films(args) -> int:
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")
    out: Path = args.out
    cards: Path = args.cards
    review = out / "review"
    review.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(out)
    gap = 0.35
    names = unit_names()
    factions = {f["id"]: f["name"] for f in json.loads((ROOT / "catalog" / "factions.json").read_text(encoding="utf-8"))["factions"]}
    clips = []
    for script in load_scripts(args.faction):
        native_lang = script["nativeLanguage"]
        for s in script["sets"]:
            if args.set and s["voiceSet"] not in args.set:
                continue
            vs = s["voiceSet"]
            work = out / "film" / vs
            work.mkdir(parents=True, exist_ok=True)
            concat_v, concat_a = [], []
            # Title card, then per line: English, then the native take, over the line's card.
            title = cards / script["faction"] / vs / "title.jpg"
            concat_v.append((title, 2.2))
            concat_a.append(("silence", 2.2))
            suspects, t = [], 2.2
            lines = sorted(s["lines"], key=lambda l: (SLOT_ORDER.index(l["slot"]) if l["slot"] in SLOT_ORDER else 9, l["id"]))
            for line in lines:
                card = cards / script["faction"] / vs / f"{line['id']}.jpg"
                for lang in (native_lang if take == "native" else "en" for take in take_languages(native_lang, args.native_only)):
                    key = f"{script['faction']}/{vs}/{line['id']}-{lang}"
                    wav = out / "wav" / (key + ".wav")
                    rec = manifest.get(key, {})
                    if not wav.exists():
                        continue
                    seconds = wav_seconds(wav) + gap
                    concat_v.append((card, seconds))
                    concat_a.append((wav, seconds))
                    cer = (rec.get("qa") or {}).get("cer")
                    if cer is not None and cer > 0.25 and len(suspects) < 4:
                        suspects.append({"t": round(t, 1), "text": f"Speech engine may have garbled this {lang} take "
                                                                 f"(heard: {rec['qa']['asr_transcript'][:40]})."})
                    t += seconds
            if len(concat_a) < 3:
                print(f"skip {vs}: no audio")
                continue
            # Video: image sequence via the concat demuxer; audio: each WAV padded to its slot.
            vlist = work / "video.txt"
            vlist.write_text("".join(f"file '{p.as_posix()}'\nduration {d:.3f}\n" for p, d in concat_v)
                             + f"file '{concat_v[-1][0].as_posix()}'\n", encoding="utf-8")
            parts = []
            for i, (src, d) in enumerate(concat_a):
                part = work / f"a{i:03d}.wav"
                if src == "silence":
                    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                           "-t", f"{d:.3f}", "-c:a", "pcm_s16le", str(part)]
                else:
                    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-af", f"apad,atrim=0:{d:.3f}",
                           "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(part)]
                subprocess.run(cmd, check=True)
                parts.append(part)
            alist = work / "audio.txt"
            alist.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
            name = f"{script['faction']}-{vs.lower()}"
            mp4 = review / f"{name}.mp4"
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(vlist),
                            "-f", "concat", "-safe", "0", "-i", str(alist), "-r", "30", "-vf", "format=yuv420p",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
                            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
            poster = review / f"{name}.jpg"
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(title), str(poster)], check=True)
            p = s["persona"]
            clips.append({
                "id": f"{args.id_prefix}-{script['faction']}-{vs.lower().removeprefix('r2').removesuffix('voice')}",
                "front": FRONT,
                "title": f"{p['name']}: {'native' if args.native_only else 'new'} voice lines",
                "file": mp4.name, "poster": poster.name, "seconds": round(t, 1),
                "shows": "Do these lines give this unit a personality you'd want to hear 50 times a match?",
                "facts": {"who": f"{factions.get(script['faction'], script['faction'].title())}: {', '.join(names.get(u, u) for u in s['units'])}", "what": p["who"],
                          "build": "candidate voices, not in the game"},
                "chips": [{"label": "Lines", "value": str(len(s["lines"]))},
                          {"label": "Languages", "value": native_lang if args.native_only else f"English, then {native_lang}"},
                          {"label": "Native voice", "value": native_engine(manifest, script["faction"], vs, native_lang)}],
                "suspected": suspects,
            })
    (review / "clips.json").write_text(json.dumps({"by": "voice personality thread, 6 Dec 2026 (v2 native voices 15 Dec)", "clips": clips},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(clips)} clips in {review}; next: node tools/review.mjs add {review}  (in RTSAI-Web)")
    return 0


def list_(args) -> int:
    total = takes = 0
    for script in load_scripts(args.faction):
        for s in script["sets"]:
            total += len(s["lines"])
            takes += len(s["lines"]) * len(take_languages(script["nativeLanguage"]))
            print(f"{script['faction']:13} {s['voiceSet']:26} {len(s['lines']):3}  {s['persona']['name']}")
    print(f"{total} lines, {takes} takes (English + native)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("generate", "films", "list"))
    ap.add_argument("--faction", action="append", help="faction id (repeatable)")
    ap.add_argument("--reverse", action="store_true", help="generate: last faction first (for a second process)")
    ap.add_argument("--set", action="append", help="voice set id (repeatable)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--cards", type=Path, help="card images: <cards>/<faction>/<voiceSet>/<lineId>.jpg and title.jpg")
    ap.add_argument("--device")
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--scripts", type=Path, help="script folder (default docs/voice-scripts; docs/voice-scripts/classic "
                                                  "for the classic countries)")
    ap.add_argument("--native-only", action="store_true",
                    help="generate/films: native lines only (the classic countries keep the RA2 originals as English)")
    ap.add_argument("--id-prefix", default="voice", help="films: clip id prefix (voice2 for the v2 native voices)")
    ap.add_argument("--engine", choices=("openai", "local"), default="openai",
                    help="generate: openai = gpt-4o-mini-tts for Arabic, Hebrew, Persian and Turkish (default); "
                         "local = the shipped local engines for every language")
    ap.add_argument("--reuse-from", type=Path,
                    help="generate: copy takes whose engine is unchanged (English, Mandarin) from this earlier folder")
    args = ap.parse_args()
    if args.scripts:
        global SCRIPTS
        SCRIPTS = args.scripts if args.scripts.is_absolute() else ROOT / args.scripts
    return {"generate": generate, "films": films, "list": list_}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
