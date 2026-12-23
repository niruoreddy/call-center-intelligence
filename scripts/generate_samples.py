#!/usr/bin/env python
"""Render the demo sample library (audio + manifest) from ``scripts/samples/scenarios.py``.

This is a *developer* tool — the app and the tests never run it. The rendered files are
committed under ``samples/`` so nobody needs a TTS engine to use the demo.

Needs (in a scratch venv, not the app's requirements):
    pip install "kokoro>=0.9.4" soundfile numpy "torch==2.6.0"
and an ``ffmpeg`` with libmp3lame (``--ffmpeg`` or $FFMPEG).

    CUDA_VISIBLE_DEVICES="" python scripts/generate_samples.py            # all 100
    python scripts/generate_samples.py --only s003 s017 --force            # a few
    python scripts/generate_samples.py --out /tmp/preview --limit 3        # preview

To make calls sound like real calls instead of clean TTS it:
  * speaks sentence by sentence with small speed changes and uneven pauses,
  * adds the odd filler word for customers ("um", "well") and quiet "mm-hm" listener
    interjections that overlap the other speaker,
  * blends two voices for part of the callers so they do not all sound alike,
  * mixes a faint room-noise floor and runs the result through a telephone-style
    band-pass + gentle compression.
Everything is seeded per sample, so a re-run reproduces the same audio.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from samples.scenarios import SAMPLES  # noqa: E402

SR = 24000
AGENT_POOL = ["af_heart", "af_nicole", "af_sky", "am_michael", "am_adam", "af_sarah", "bf_emma", "bm_george"]
CUSTOMER_POOL = [
    "af_bella",
    "am_puck",
    "am_fenrir",
    "af_sarah",
    "am_adam",
    "af_heart",
    "bm_daniel",
    "bf_emma",
]
BACKCHANNELS = ["Mm-hm.", "Right.", "I see.", "Okay.", "Uh-huh.", "Mm.", "Yeah."]
FILLERS = ["Um, ", "Uh, ", "Well, ", "So, ", "I mean, ", "Oh, "]


def _lang(voice: str) -> str:
    return "b" if voice.startswith(("bf_", "bm_")) else "a"


def _pick_voices(rng: random.Random, av, cv):
    av = av or rng.choice(AGENT_POOL)
    cv = cv or rng.choice([v for v in CUSTOMER_POOL if v != av])

    def maybe_blend(v):
        # Blend with a same-accent neighbour about a third of the time → distinct timbre.
        if rng.random() < 0.35:
            pool = [x for x in AGENT_POOL + CUSTOMER_POOL if x != v and _lang(x) == _lang(v)]
            return f"{v},{rng.choice(pool)}"
        return v

    return maybe_blend(av), maybe_blend(cv)


def _speak(pipes, voice: str, text: str, speed: float) -> np.ndarray:
    pipe = pipes[_lang(voice)]
    parts = [
        a.numpy() if hasattr(a, "numpy") else np.asarray(a)
        for _, _, a in pipe(text, voice=voice, speed=speed)
    ]
    return np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]


def _add_filler(rng: random.Random, text: str, is_customer: bool) -> str:
    words = text.split()
    if not is_customer or len(words) < 9 or rng.random() > 0.16 or text[0].isdigit():
        return text
    if any(ch.isdigit() for ch in text[:12]):
        return text
    filler = rng.choice(FILLERS)
    return filler + text[0].lower() + text[1:] if not text.startswith(("I ", "I'")) else filler + text


def _mix(track: np.ndarray, sig: np.ndarray, start: int, gain: float = 1.0) -> np.ndarray:
    end = start + len(sig)
    if end > len(track):
        track = np.concatenate([track, np.zeros(end - len(track), np.float32)])
    track[start:end] += sig * gain
    return track


def _pink_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal(n).astype(np.float32)
    k = np.ones(40, np.float32) / 40  # crude low-pass → room-tone like hiss
    low = np.convolve(white, k, mode="same")
    return (0.65 * low + 0.35 * white * 0.3).astype(np.float32)


def render_call(pipes, spec: dict, idx: int) -> tuple[np.ndarray, str, dict]:
    rng = random.Random(1000 + idx)
    av, cv = _pick_voices(rng, spec["agent_voice"], spec["customer_voice"])
    voices = {"A": av, "C": cv}
    base_speed = float(spec["speed"])
    out = np.zeros(int(0.4 * SR), np.float32)
    cursor = len(out)
    spoken: list[str] = []
    prev_speaker = None
    gains = {"A": 0.95, "C": 0.85}

    for line in spec["lines"]:
        who, _, text = line.partition(":")
        who, text = who.strip(), text.strip()
        text = _add_filler(rng, text, who == "C")
        spoken.append(f"{'Agent' if who == 'A' else 'Customer'}: {text}")
        sentences = _sentences(text)
        turn_start = cursor
        # gap before this turn
        if prev_speaker is not None:
            short = len(text.split()) <= 3
            gap = (
                rng.uniform(0.12, 0.3)
                if short
                else (rng.uniform(0.25, 0.6) if who == "C" else rng.uniform(0.3, 0.8))
            )
            cursor += int(gap * SR)
            turn_start = cursor
        for si, sent in enumerate(sentences):
            speed = base_speed * rng.uniform(0.94, 1.07)
            if sent.endswith("?"):
                speed *= 0.97
            wav = _speak(pipes, voices[who], sent, speed)
            out = _mix(out, wav, cursor, gains[who])
            cursor += len(wav)
            if si < len(sentences) - 1:
                cursor += int(rng.uniform(0.14, 0.36) * SR)  # breath between sentences
        # listener backchannel over the tail of a long turn
        if len(text.split()) > 14 and who in voices and rng.random() < 0.28:
            other = "C" if who == "A" else "A"
            bc = _speak(pipes, voices[other], rng.choice(BACKCHANNELS), 1.0)
            start = max(turn_start, cursor - int(rng.uniform(0.7, 1.4) * SR))
            out = _mix(out, bc, start, 0.45)
        prev_speaker = who

    out = np.concatenate([out, np.zeros(int(0.5 * SR), np.float32)])
    return out, "\n".join(spoken), {"agent": av, "customer": cv}


def render_tone(rng_seed: int) -> np.ndarray:
    """Simple looping hold-music arpeggio (no speech)."""
    t = np.arange(int(0.45 * SR)) / SR
    env = np.minimum(1, t * 30) * np.exp(-t * 4.0)
    notes = [261.63, 329.63, 392.0, 523.25, 392.0, 329.63]
    seq = [np.sin(2 * np.pi * f * t) * env * 0.18 for f in notes] * 3
    return np.concatenate(seq).astype(np.float32)


def render_noise(rng_seed: int) -> np.ndarray:
    nrng = np.random.default_rng(rng_seed)
    return (_pink_noise(int(8 * SR), nrng) * 0.04).astype(np.float32)


def finish(sig: np.ndarray, idx: int, noise_level: float, speechless: bool) -> np.ndarray:
    nrng = np.random.default_rng(5000 + idx)
    floor = _pink_noise(len(sig), nrng) * (0.004 if not speechless else 0.0)
    sig = sig + floor
    if noise_level > 0:  # bad line: static + short dropouts
        sig = sig + nrng.standard_normal(len(sig)).astype(np.float32) * noise_level
        for _ in range(max(2, len(sig) // (SR * 3))):
            s = int(nrng.integers(0, max(1, len(sig) - 2000)))
            sig[s : s + int(0.07 * SR)] *= 0.05
    peak = float(np.max(np.abs(sig))) or 1.0
    return (sig / peak * 0.85).astype(np.float32)


def encode_mp3(sig: np.ndarray, dst: Path, ffmpeg: str, phone: bool) -> None:
    import soundfile as sf

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "in.wav"
        sf.write(wav, sig, SR)
        chain = (
            "highpass=f=180,lowpass=f=4300,acompressor=threshold=0.08:ratio=3:attack=8:release=90,"
            "loudnorm=I=-18:TP=-2:LRA=9"
            if phone
            else "loudnorm=I=-20:TP=-2"
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(wav),
                "-af",
                chain,
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "32k",
                str(dst),
            ],
            check=True,
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "samples"), help="output folder (default: ./samples)")
    ap.add_argument("--only", nargs="*", help="sample ids to (re)render, e.g. s003 s017")
    ap.add_argument("--limit", type=int, help="render only the first N samples")
    ap.add_argument("--force", action="store_true", help="re-render files that already exist")
    ap.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    (out_dir / "audio").mkdir(parents=True, exist_ok=True)
    pipes = None
    manifest = []
    for i, spec in enumerate(SAMPLES, start=1):
        sid = f"s{i:03d}"
        dst = out_dir / "audio" / f"{sid}.mp3"
        selected = (not args.only or sid in args.only) and (not args.limit or i <= args.limit)
        entry = {
            "id": sid,
            "title": spec["title"],
            "category": spec["category"],
            "scenario": spec["scenario"],
            "tags": spec["tags"],
            "audio": f"audio/{sid}.mp3",
            "expect": spec["expect"],
        }
        meta_path = out_dir / "audio" / f"{sid}.json"
        if selected and (args.force or not dst.exists()):
            if pipes is None and spec["kind"] == "speech":
                from kokoro import KPipeline

                pipes = {
                    "a": KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M"),
                    "b": KPipeline(lang_code="b", repo_id="hexgrad/Kokoro-82M"),
                }
            if spec["kind"] == "tone":
                sig, transcript, voices = render_tone(i), "(hold music, no speech)", {}
            elif spec["kind"] == "noise":
                sig, transcript, voices = render_noise(i), "(room noise, no speech)", {}
            else:
                sig, transcript, voices = render_call(pipes, spec, i)
            sig = finish(sig, i, spec["noise"], spec["kind"] != "speech")
            encode_mp3(sig, dst, args.ffmpeg, phone=spec["kind"] == "speech")
            meta_path.write_text(
                json.dumps({"transcript": transcript, "voices": voices, "duration": round(len(sig) / SR, 1)})
            )
            print(
                f"{sid} {spec['category']:<18} {len(sig) / SR:5.1f}s  {dst.stat().st_size // 1024:4d} KB  {spec['title']}",
                flush=True,
            )
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            entry.update(transcript=meta["transcript"], voices=meta["voices"], duration=meta["duration"])
        manifest.append(entry)

    complete = [m for m in manifest if "transcript" in m]
    (out_dir / "manifest.json").write_text(
        json.dumps(
            {"version": 1, "generator": "kokoro-82m + scripts/generate_samples.py", "samples": complete},
            indent=1,
        )
    )
    print(f"manifest: {len(complete)}/{len(SAMPLES)} samples")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
