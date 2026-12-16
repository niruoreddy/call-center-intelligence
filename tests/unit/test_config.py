"""Unit tests for utils/config.py — settings loading."""

from utils.config import Settings, _split_csv


def test_split_csv_empty_returns_default():
    assert _split_csv(None, ["A", "B"]) == ["A", "B"]
    assert _split_csv("", ["A"]) == ["A"]


def test_split_csv_parses_and_trims():
    assert _split_csv(" GROQ , GEMINI ,OPENAI ") == ["GROQ", "GEMINI", "OPENAI"]
    assert _split_csv("", []) == []


def test_chain_for_puts_primary_first(monkeypatch):
    import utils.config as cfg

    monkeypatch.setattr(cfg, "load_dotenv", lambda: None)
    s = Settings(primary_provider="GEMINI", llm_chain=["GROQ", "GEMINI", "OPENAI"])
    assert s.chain_for() == ["GEMINI", "GROQ", "OPENAI"]


def test_api_key_for_known_providers():
    s = Settings(openai_api_key="ox", gemini_api_key="gx", groq_api_key="rx")
    assert s.api_key_for("OPENAI") == "ox"
    assert s.api_key_for("GEMINI") == "gx"
    assert s.api_key_for("GROQ") == "rx"
    assert s.api_key_for("UNKNOWN") == ""


def test_model_for_fallback_vs_primary():
    s = Settings(openai_model="gpt-a", openai_fallback_model="gpt-b")
    assert s.model_for("OPENAI", fallback=False) == "gpt-a"
    assert s.model_for("OPENAI", fallback=True) == "gpt-b"


def test_settings_dirs_created(tmp_path):
    s = Settings(project_root=tmp_path)
    assert s.data_dir.exists()
    assert s.db_path.parent.exists()
    assert s.out_dir.exists()
    assert s.sample_dir.exists()
