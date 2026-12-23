"""Demo sample library — synthetic calls shipped in the repo under ``samples/``.

The folder holds ``manifest.json`` and ``audio/*.mp3`` (rendered by
``scripts/generate_samples.py``). Everything is synthetic; nothing here is a real
customer recording. Override the location with the ``SAMPLES_DIR`` environment variable.
"""

from __future__ import annotations

import json
import os
import random
from functools import lru_cache
from pathlib import Path

CATEGORY_LABELS = {
    "billing": "Billing",
    "technical_support": "Tech support",
    "cancellation": "Cancellation",
    "order_status": "Orders & delivery",
    "account_access": "Account access",
    "product_info": "Product info",
    "complaint": "Complaints",
    "other": "Other / misc",
}


def samples_dir() -> Path:
    env = os.environ.get("SAMPLES_DIR", "").strip()
    return Path(env) if env else Path(__file__).resolve().parents[2] / "samples"


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> tuple[dict, ...]:  # noqa: ARG001 - mtime busts the cache
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return tuple(data.get("samples", []))


def load_samples(folder: Path | None = None) -> list[dict]:
    """All samples with an absolute ``audio_path`` (entries whose file is missing are skipped)."""
    folder = Path(folder) if folder else samples_dir()
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return []
    out = []
    for entry in _load(str(manifest), manifest.stat().st_mtime):
        audio = (folder / entry["audio"]).resolve()
        # Never serve a path that escapes the library folder.
        if folder.resolve() not in audio.parents or not audio.is_file():
            continue
        out.append({**entry, "audio_path": str(audio)})
    return out


def get_sample(sample_id: str, folder: Path | None = None) -> dict | None:
    return next((s for s in load_samples(folder) if s["id"] == sample_id), None)


def categories(samples: list[dict]) -> list[tuple[str, int]]:
    """``(category, count)`` pairs in a stable, human-friendly order."""
    counts: dict[str, int] = {}
    for s in samples:
        counts[s["category"]] = counts.get(s["category"], 0) + 1
    order = list(CATEGORY_LABELS)
    return sorted(counts.items(), key=lambda kv: (order.index(kv[0]) if kv[0] in order else 99, kv[0]))


def filter_samples(
    samples: list[dict], category: str = "", tag: str = "", query: str = "", guard: str = ""
) -> list[dict]:
    q = (query or "").strip().lower()
    out = []
    for s in samples:
        if category and s["category"] != category:
            continue
        if tag and tag not in s.get("tags", []):
            continue
        if guard and s.get("expect", {}).get("guard") != guard:
            continue
        if q and q not in " ".join([s["title"], s["scenario"], " ".join(s.get("tags", [])), s["id"]]).lower():
            continue
        out.append(s)
    return out


def pick_random(samples: list[dict], n: int, seed: int | None = None) -> list[dict]:
    rng = random.Random(seed)
    pool = [s for s in samples if "no-speech" not in s.get("tags", [])]
    return rng.sample(pool, min(n, len(pool)))


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category.replace("_", " ").title())
