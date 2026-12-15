#!/usr/bin/env python3
"""Voice-model bake-off: the same lines, in each faction's own language and dialect, spoken by several TTS models, so
the owner can pick by ear in /admin/review which model sounds most like a native speaker.

Models: A = today's local Chatterbox takes (from tools/voice-candidates.py), B = OpenAI gpt-4o-mini-tts with a dialect and
persona instruction, C = OpenAI gpt-audio-1.5 directed as a voice actor. Every take goes through the same field or
radio chain as voice-candidates.py, and local Whisper (faster-whisper large-v3) checks what it heard.

  python tools/voice-bakeoff.py generate   # needs OPENAI_API_KEY (env, or AI/betenshi-console/.env); ~$0.10 for all
  python tools/voice-bakeoff.py check      # Whisper CER per take (GPU; read AI/logs/gpu-claim.txt first)
  python tools/voice-bakeoff.py films --cards <folder from voice-candidate-cards.mjs ... bakeoff-jobs.json>

Drafts stay outside git (default D:/Generated/RTSAI/voice-bakeoff-20261214). Nothing here touches the game.
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import wave
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("RTSAI_VOICE_BAKEOFF", "D:/Generated/RTSAI/voice-bakeoff-20261214"))
CANDIDATES = Path(os.environ.get("RTSAI_VOICE_CANDIDATES", "D:/Generated/RTSAI/voice-candidates-20261206"))
_spec = importlib.util.spec_from_file_location("vc", ROOT / "tools" / "voice-candidates.py")
VC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(VC)

# language: (faction, voice set, how to speak it, female?)
PANEL = {
    "ar-LB": ("lebanon", "R2LebanoninfantryVoice", "Lebanese Levantine Arabic (shami, as spoken in Mount Lebanon), not Modern Standard Arabic", False),
    "ar-YE": ("yemen", "R2YemenghostVoice", "Yemeni Arabic (Sanaani dialect), not Modern Standard Arabic", False),
    "ar-SA": ("saudi-arabia", "R2SaudiinfantryVoice", "Saudi Arabic (Najdi dialect, as spoken in Riyadh), not Modern Standard Arabic", False),
    "he-IL": ("israel", "R2IsraelobserverVoice", "native modern Israeli Hebrew; the speaker is a woman", True),
    "fa-IR": ("iran", "R2IranshadowVoice", "native Tehrani Persian (Farsi)", False),
    "tr-TR": ("turkey", "R2TurkeygreywolfVoice", "native Istanbul Turkish", False),
    "zh-CN": ("china", "R2ChinaredspearVoice", "native mainland Standard Mandarin Chinese (Putonghua)", False),
}
SLOTS = ("select", "attack", "feedback", "flavour")
MODELS = {
    "A": "Chatterbox (local, today's)",
    "B": "OpenAI gpt-4o-mini-tts",
    "C": "OpenAI gpt-audio-1.5",
}
TTS_MODEL = "gpt-4o-mini-tts-2025-12-15"
AUDIO_MODEL = "gpt-audio-1.5"
# USD per 1M tokens: an estimate for the report only (the bill is on platform.openai.com/usage). gpt-audio-1.5 reports its
# usage; the speech endpoint does not, so its audio is counted at ~1,250 tokens a minute ($0.015/min).
PRICES = {TTS_MODEL: {"text_in": 0.60, "audio_out": 12.00}, AUDIO_MODEL: {"text_in": 2.50, "audio_out": 80.00}}


def stream_wav_seconds(path: Path) -> float:
    """Length of a WAV the speech endpoint streamed: its header says 0xFFFFFFFF frames, so use the file size."""
    with wave.open(str(path), "rb") as f:
        rate, width, ch = f.getframerate(), f.getsampwidth(), f.getnchannels()
    return max(0, path.stat().st_size - 44) / (rate * width * ch)


def openai_key() -> str:
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    env = ROOT.parents[2] / "AI" / "betenshi-console" / ".env"
    for line in env.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("OPENAI_API_KEY not found")


def post(path: str, body: dict, key: str) -> tuple[bytes, dict]:
    req = urllib.request.Request("https://api.openai.com/v1/" + path, data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read(), dict(r.headers)


def panel_lines() -> list[dict]:
    rows = []
    for lang, (faction, voice_set, dialect, female) in PANEL.items():
        script = VC.load_scripts(faction)[0]
        s = next(x for x in script["sets"] if x["voiceSet"] == voice_set)
        for slot in SLOTS:
            line = next(l for l in s["lines"] if l["slot"] == slot)
            rows.append({"lang": lang, "faction": faction, "voiceSet": voice_set, "dialect": dialect, "female": female,
                         "persona": s["persona"], "line": line})
    return rows


def take_path(row: dict, model: str) -> Path:
    return OUT / "wav" / row["lang"] / f"{row['line']['id']}-{model}.wav"


def chain_for(row: dict) -> str:
    return VC.RADIO if VC.is_radio(row["voiceSet"]) else VC.FIELD


def finish(raw: Path, dest: Path, chain: str) -> None:
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw), "-af", chain,
                    "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(dest)], check=True)


def direction(row: dict) -> str:
    p = row["persona"]
    return (f"Speak {row['dialect']}, with a native speaker's accent and rhythm. You are {p['name']}: {p['who']} "
            f"This is a short unit voice line in a real-time strategy game, heard "
            f"{'over a field radio' if VC.is_radio(row['voiceSet']) else 'in the field'}; delivery: {p.get('delivery', 'natural')}. "
            "Say only the given words.")


def generate(args) -> int:
    key = openai_key()
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"takes": {}, "usd": 0.0}
    for row in panel_lines():
        line, lang = row["line"], row["lang"]
        text = line["native"]
        # A: today's Chatterbox take, already through the same chain.
        dest = take_path(row, "A")
        src = CANDIDATES / "wav" / row["faction"] / row["voiceSet"] / f"{line['id']}-{lang}.wav"
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            manifest["takes"][f"{lang}/{line['id']}-A"] = {"model": MODELS["A"], "source": str(src), "text": text}
        # B: gpt-4o-mini-tts with an instruction.
        dest = take_path(row, "B")
        if not dest.exists():
            raw = OUT / "raw" / lang / dest.name
            raw.parent.mkdir(parents=True, exist_ok=True)
            voice = "marin" if row["female"] else "cedar"
            audio, _ = post("audio/speech", {"model": TTS_MODEL, "voice": voice, "input": text,
                                             "instructions": direction(row), "response_format": "wav"}, key)
            raw.write_bytes(audio)
            finish(raw, dest, chain_for(row))
            # The speech endpoint reports no usage; bill by input characters (~tokens) and audio length.
            seconds = stream_wav_seconds(raw)
            usd = (len(text) + len(direction(row))) / 3 * PRICES[TTS_MODEL]["text_in"] / 1e6 \
                + seconds * 1250 / 60 * PRICES[TTS_MODEL]["audio_out"] / 1e6
            manifest["takes"][f"{lang}/{line['id']}-B"] = {"model": TTS_MODEL, "voice": voice, "text": text,
                                                         "instructions": direction(row), "seconds": round(seconds, 2)}
            manifest["usd"] += usd
            print(f"B {lang} {line['id']}: {seconds:.1f}s", flush=True)
        # C: gpt-audio-1.5 directed as a voice actor.
        dest = take_path(row, "C")
        if not dest.exists():
            raw = OUT / "raw" / lang / dest.name
            voice = "marin" if row["female"] else "cedar"
            body = {"model": AUDIO_MODEL, "modalities": ["text", "audio"], "audio": {"voice": voice, "format": "wav"},
                    "messages": [{"role": "system", "content": "You are a voice actor recording game lines. " + direction(row)
                                  + " Read the user's text aloud exactly as written: no greeting, no translation, nothing added."},
                                 {"role": "user", "content": text}]}
            data, _ = post("chat/completions", body, key)
            reply = json.loads(data)
            msg = reply["choices"][0]["message"]
            raw.write_bytes(base64.b64decode(msg["audio"]["data"]))
            finish(raw, dest, chain_for(row))
            u = reply.get("usage", {})
            audio_out = (u.get("completion_tokens_details") or {}).get("audio_tokens", 0)
            text_in = u.get("prompt_tokens", 0)
            usd = text_in * PRICES[AUDIO_MODEL]["text_in"] / 1e6 + audio_out * PRICES[AUDIO_MODEL]["audio_out"] / 1e6
            manifest["takes"][f"{lang}/{line['id']}-C"] = {"model": AUDIO_MODEL, "voice": voice, "text": text,
                                                         "said": msg["audio"].get("transcript"), "usage": u,
                                                         "seconds": round(VC.wav_seconds(raw), 2)}
            manifest["usd"] += usd
            print(f"C {lang} {line['id']}: {msg['audio'].get('transcript')}", flush=True)
        VC.write_json(manifest_path, manifest)
    print(f"done; OpenAI spend so far about ${manifest['usd']:.3f}")
    return 0


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = "".join(c for c in s if not unicodedata.category(c).startswith(("M", "P", "S")))
    return re.sub(r"\s+", "", s).lower()


def cer(ref: str, hyp: str) -> float:
    a, b = norm(ref), norm(hyp)
    if not a:
        return 0.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / len(a)


def check(args) -> int:
    from faster_whisper import WhisperModel
    m = WhisperModel("large-v3", device="cuda", compute_type="float16")
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for row in panel_lines():
        for model in MODELS:
            k = f"{row['lang']}/{row['line']['id']}-{model}"
            segs, _ = m.transcribe(str(take_path(row, model)), language=row["lang"].split("-")[0], beam_size=5)
            heard = " ".join(s.text.strip() for s in segs)
            manifest["takes"].setdefault(k, {})["qa"] = {"heard": heard, "cer": round(cer(row["line"]["native"], heard), 3)}
            print(f"{k}: cer {manifest['takes'][k]['qa']['cer']:.2f}  {heard}", flush=True)
    VC.write_json(manifest_path, manifest)
    return 0


def jobs(args) -> int:
    """The card list for voice-candidate-cards.mjs: one card per line and model, with the model's name on it."""
    out = []
    for row in panel_lines():
        for model, label in MODELS.items():
            out.append({"faction": row["faction"], "voiceSet": row["voiceSet"], "lineId": row["line"]["id"],
                        "label": f"{model} · {label}", "file": f"{row['lang']}/{row['line']['id']}-{model}.jpg"})
        out.append({"faction": row["faction"], "voiceSet": row["voiceSet"], "title": True,
                    "label": "Which model sounds most like a native speaker?", "file": f"{row['lang']}/title.jpg"})
    VC.write_json(OUT / "bakeoff-jobs.json", out)
    print(OUT / "bakeoff-jobs.json")
    return 0


def films(args) -> int:
    ffmpeg = shutil.which("ffmpeg") or sys.exit("ffmpeg is required")
    cards: Path = args.cards
    review = OUT / "review"
    review.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))["takes"]
    clips, gap = [], 0.45
    rows = panel_lines()
    for lang, (faction, voice_set, dialect, _) in PANEL.items():
        work = OUT / "film" / lang
        work.mkdir(parents=True, exist_ok=True)
        concat_v, concat_a, t, suspects = [(cards / lang / "title.jpg", 2.5)], [("silence", 2.5)], 2.5, []
        for row in (r for r in rows if r["lang"] == lang):
            for model in MODELS:
                wav = take_path(row, model)
                d = VC.wav_seconds(wav) + gap
                concat_v.append((cards / lang / f"{row['line']['id']}-{model}.jpg", d))
                concat_a.append((wav, d))
                qa = manifest.get(f"{lang}/{row['line']['id']}-{model}", {}).get("qa") or {}
                if qa.get("cer", 0) > 0.25 and len(suspects) < 6:
                    suspects.append({"t": round(t, 1), "text": f"Model {model}: Whisper heard \"{qa['heard'][:40]}\" (CER {qa['cer']:.2f})."})
                t += d
        vlist = work / "video.txt"
        vlist.write_text("".join(f"file '{p.as_posix()}'\nduration {d:.3f}\n" for p, d in concat_v)
                         + f"file '{concat_v[-1][0].as_posix()}'\n", encoding="utf-8")
        parts = []
        for i, (src, d) in enumerate(concat_a):
            part = work / f"a{i:03d}.wav"
            cmd = ([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{d:.3f}"]
                   if src == "silence" else
                   [ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-af", f"apad,atrim=0:{d:.3f}", "-ar", "44100", "-ac", "1"])
            subprocess.run(cmd + ["-c:a", "pcm_s16le", str(part)], check=True)
            parts.append(part)
        alist = work / "audio.txt"
        alist.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        name = f"voice-bakeoff-{lang.lower()}"
        mp4 = review / f"{name}.mp4"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(vlist),
                        "-f", "concat", "-safe", "0", "-i", str(alist), "-r", "30", "-vf", "format=yuv420p",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-tune", "stillimage",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(mp4)], check=True)
        poster = review / f"{name}.jpg"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(cards / lang / "title.jpg"), str(poster)], check=True)
        clips.append({
            "id": name, "front": VC.FRONT, "title": f"Voice models, {lang}: Chatterbox, gpt-4o-mini-tts, gpt-audio-1.5",
            "file": mp4.name, "poster": poster.name, "seconds": round(t, 1),
            "shows": "Which model sounds most like a native speaker of this dialect?",
            "why": "Which model sounds most like a native speaker of this dialect?",
            "facts": {"who": f"{faction}: {voice_set}", "what": dialect, "build": "voice-model bake-off, not in the game"},
            "chips": [{"label": "Lines", "value": "4 (select, attack, under fire, keeps clicking)"},
                      {"label": "Order", "value": "A Chatterbox, B gpt-4o-mini-tts, C gpt-audio-1.5"}],
            "suspected": suspects,
        })
    (review / "clips.json").write_text(json.dumps({"by": "voice bake-off, 14 Dec 2026", "clips": clips},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(clips)} clips in {review}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("generate", "check", "jobs", "films"))
    ap.add_argument("--cards", type=Path, default=OUT / "cards")
    args = ap.parse_args()
    return {"generate": generate, "check": check, "jobs": jobs, "films": films}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
