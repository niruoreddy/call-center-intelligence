"""Sample library: the loader (tmp manifests) and the shipped library under samples/."""

import json
from pathlib import Path

import pytest

from services import samples as lib

ROOT = Path(__file__).resolve().parents[2]


def _make(tmp_path, entries):
    (tmp_path / "audio").mkdir(exist_ok=True)
    for e in entries:
        target = (tmp_path / e["audio"]).resolve()
        if tmp_path.resolve() in target.parents:
            target.write_bytes(b"x")
    (tmp_path / "manifest.json").write_text(json.dumps({"samples": entries}))
    return tmp_path


def _entry(i, category="billing", tags=None, guard="none", audio=None):
    return {
        "id": f"s{i:03d}",
        "title": f"Call {i}",
        "category": category,
        "scenario": "a scenario",
        "tags": tags or [],
        "audio": audio or f"audio/s{i:03d}.mp3",
        "expect": {"guard": guard},
    }


def test_load_resolves_paths_and_skips_missing_or_escaping(tmp_path):
    entries = [_entry(1), _entry(2, audio="../outside.mp3"), _entry(3)]
    folder = _make(tmp_path, entries)
    (folder / "audio" / "s003.mp3").unlink()
    got = lib.load_samples(folder)
    assert [s["id"] for s in got] == ["s001"]
    assert Path(got[0]["audio_path"]).is_file()


def test_missing_manifest_is_empty(tmp_path):
    assert lib.load_samples(tmp_path) == []


def test_filter_categories_and_random(tmp_path):
    folder = _make(
        tmp_path,
        [
            _entry(1, "billing", ["refund"]),
            _entry(2, "complaint", ["angry"], "blocked"),
            _entry(3, "billing", ["no-speech"]),
        ],
    )
    got = lib.load_samples(folder)
    assert lib.categories(got) == [("billing", 2), ("complaint", 1)]
    assert [s["id"] for s in lib.filter_samples(got, category="billing")] == ["s001", "s003"]
    assert [s["id"] for s in lib.filter_samples(got, query="ANGRY")] == ["s002"]
    assert [s["id"] for s in lib.filter_samples(got, guard="blocked")] == ["s002"]
    picks = lib.pick_random(got, 10, seed=1)
    assert "s003" not in [s["id"] for s in picks]  # no-speech samples are never auto-picked
    assert lib.get_sample("s002", folder)["title"] == "Call 2"
    assert lib.get_sample("zzz", folder) is None


def test_samples_dir_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv("SAMPLES_DIR", str(tmp_path))
    assert lib.samples_dir() == tmp_path


# ---- the library that ships in the repo ------------------------------------------------------
MANIFEST = ROOT / "samples" / "manifest.json"
needs_library = pytest.mark.skipif(not MANIFEST.exists(), reason="sample library not generated")


@needs_library
def test_shipped_library_is_complete_and_consistent():
    data = json.loads(MANIFEST.read_text())["samples"]
    assert len(data) == 100
    ids = [s["id"] for s in data]
    assert len(set(ids)) == 100
    intents = {
        "billing",
        "technical_support",
        "account_access",
        "order_status",
        "complaint",
        "cancellation",
        "product_info",
        "other",
    }
    for s in data:
        assert (ROOT / "samples" / s["audio"]).is_file(), s["id"]
        assert s["title"] and s["scenario"] and s["transcript"], s["id"]
        e = s["expect"]
        assert e["intent"] in intents and e["sentiment"] in {"positive", "neutral", "negative"}, s["id"]
        assert e["guard"] in {"none", "redacted", "blocked"} and e["quality"] in {"good", "fair", "poor"}, s[
            "id"
        ]
        assert isinstance(e["escalate"], bool)
        assert s["duration"] > 3, s["id"]
    cats = {s["category"] for s in data}
    assert {
        "billing",
        "technical_support",
        "cancellation",
        "complaint",
        "account_access",
        "order_status",
        "product_info",
        "other",
    } <= cats
    assert {s["expect"]["guard"] for s in data} == {"none", "redacted", "blocked"}


@needs_library
def test_shipped_library_stays_small_and_loadable():
    total = sum(p.stat().st_size for p in (ROOT / "samples" / "audio").glob("*.mp3"))
    assert total < 40 * 1024 * 1024
    assert len(lib.load_samples(ROOT / "samples")) == 100
