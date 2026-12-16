"""Audio inspection, format validation, and transcription."""

from __future__ import annotations

import contextlib
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB guardrail for uploads.


@dataclass
class AudioInfo:
    path: Path
    duration_seconds: float
    sample_rate: int | None
    channels: int | None
    format: str
    size_bytes: int


def probe_audio(path: str | Path) -> AudioInfo:
    """Probe an audio file with mutagen/ffprobe (best effort). Raises on missing/unsupported."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(f"Audio file not found: {p}")
    if p.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported audio format: {p.suffix} (allowed: {sorted(SUPPORTED_EXTENSIONS)})")
    size = p.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"Audio file too large: {size} bytes (limit {MAX_FILE_BYTES})")

    duration = 0.0
    sample_rate = None
    channels = None

    try:
        from mutagen import File as MutagenFile

        audio = MutagenFile(p)
        if audio is not None and getattr(audio, "info", None) is not None:
            duration = float(getattr(audio.info, "length", 0.0) or 0.0)
            sample_rate = getattr(audio.info, "sample_rate", None)
            channels = getattr(audio.info, "channels", None)
    except Exception:  # noqa: BLE001 - best-effort enrichment
        pass

    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=duration,sample_rate,channels",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(p),
            ],
            text=True,
            stderr=subprocess.STDOUT,
        )
        lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
        if lines:
            with contextlib.suppress(ValueError):
                duration = float(lines[0]) if lines[0].replace(".", "", 1).isdigit() else duration
            if len(lines) >= 2:
                with contextlib.suppress(ValueError):
                    sample_rate = int(lines[-2])
            with contextlib.suppress(ValueError):
                channels = int(lines[-1])
    except Exception:  # noqa: BLE001 - ffprobe optional
        pass

    return AudioInfo(
        path=p,
        duration_seconds=duration,
        sample_rate=sample_rate,
        channels=channels,
        format=p.suffix.lower().lstrip("."),
        size_bytes=size,
    )


def validate_audio_file(path: str | Path) -> AudioInfo:
    """Fail-fast validation used by the intake gate."""
    return probe_audio(path)


def _to_wav_ffmpeg(src: Path, wav: Path) -> Path:
    subprocess.check_call(
        ["ffmpeg", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return wav


def transcribe_audio(path: str | Path, model_size: str = "base", language: str | None = None) -> dict:
    """Transcribe audio to text using faster-whisper.

    Returns a dict with: text, segments (list of {start, end, text}), language,
    duration_seconds, model_size, confidence (avg log prob, higher = more confident).
    Raises on unsupported/missing files.
    """
    info = validate_audio_file(path)
    src = Path(path)
    tmp_wav: Path | None = None
    tmp_dir: Path | None = None

    try:
        tmp_dir = Path(tempfile.mkdtemp(prefix="ccis_"))
        tmp_wav = tmp_dir / "audio.wav"
        wav_path = src
        if src.suffix.lower() != ".wav":
            try:
                _to_wav_ffmpeg(src, tmp_wav)
                wav_path = tmp_wav
            except Exception:  # noqa: BLE001
                wav_path = src

        from faster_whisper import WhisperModel

        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments_iter, info_obj = model.transcribe(
            str(wav_path),
            beam_size=5,
            language=language,
            vad_filter=True,
        )
        segments = []
        confidences = []
        for seg in segments_iter:
            segments.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip()})
            confidences.append(float(getattr(seg, "avg_logprob", 0.0) or 0.0))
        text = " ".join(s["text"] for s in segments).strip()
        avg_conf = sum(confidences) / max(1, len(confidences)) if confidences else 0.0

        return {
            "text": text,
            "segments": segments,
            "language": getattr(info_obj, "language", language or "en"),
            "duration_seconds": float(
                getattr(info_obj, "duration", info.duration_seconds) or info.duration_seconds
            ),
            "model_size": model_size,
            "confidence": float(avg_conf),
        }
    finally:
        if tmp_dir is not None and tmp_dir.exists():
            import shutil

            shutil.rmtree(tmp_dir, ignore_errors=True)
