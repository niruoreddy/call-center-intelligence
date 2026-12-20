"""Unit tests for the append-only audit log (S3)."""

import json
import sqlite3

import pytest
from sqlalchemy import select

from services.audit import record, verify_chain
from services.db import init_db


def _rows(settings):
    engine, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        from database.models import AuditLog

        return sess.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()


# ---- append-only enforcement -------------------------------------------------


def test_record_appends_rows(test_settings):
    record("test event", settings=test_settings, some_key="some value")
    record("test event 2", call_id="call-123", settings=test_settings)
    rows = _rows(test_settings)
    assert len(rows) == 2
    assert rows[0].event == "test event"
    assert rows[0].detail["some_key"] == "some value"
    assert rows[1].call_id == "call-123"


def test_orm_update_raises(test_settings):
    record("before block", settings=test_settings)
    engine, SessionLocal = init_db(test_settings)
    with SessionLocal() as sess:
        from database.models import AuditLog

        row = sess.execute(select(AuditLog).order_by(AuditLog.id.asc()).limit(1)).scalars().first()
        with pytest.raises(RuntimeError, match="append-only"):
            row.event = "tampered"
            sess.commit()


def test_orm_delete_raises(test_settings):
    record("before delete", settings=test_settings)
    engine, SessionLocal = init_db(test_settings)
    with SessionLocal() as sess:
        from database.models import AuditLog

        row = sess.execute(select(AuditLog).order_by(AuditLog.id.asc()).limit(1)).scalars().first()
        with pytest.raises(RuntimeError, match="append-only"):
            sess.delete(row)
            sess.commit()


def test_raw_sql_update_and_delete_blocked(test_settings):
    record("guard me", settings=test_settings)
    engine, SessionLocal = init_db(test_settings)
    with engine.connect() as conn:
        with pytest.raises(Exception):
            conn.exec_driver_sql("UPDATE audit_log SET event = 'tampered' WHERE id = 1")
        with pytest.raises(Exception):
            conn.exec_driver_sql("DELETE FROM audit_log WHERE id = 1")


# ---- hash chain --------------------------------------------------------------


def test_hash_chain_verifies_for_normal_rows(test_settings):
    record("one", settings=test_settings)
    record("two", call_id="c1", settings=test_settings)
    record("three", settings=test_settings)
    result = verify_chain(settings=test_settings)
    assert result["ok"] is True
    assert result["rows"] == 3
    assert result["mismatch_id"] is None


def test_hash_chain_detects_tampered_row(test_settings):
    for i in range(3):
        record(f"event {i}", settings=test_settings)
    assert verify_chain(settings=test_settings)["ok"] is True

    # Simulate an attacker bypassing the triggers (e.g. via a raw write that
    # drops the trigger first) and flipping the stored hash of row 2.
    engine, SessionLocal = init_db(test_settings)
    with engine.connect() as conn:
        conn.exec_driver_sql("DROP TRIGGER IF EXISTS audit_log_no_update")
        conn.exec_driver_sql("UPDATE audit_log SET hash = 'tampered' WHERE id = 2")
        conn.commit()

    result = verify_chain(settings=test_settings)
    assert result["ok"] is False
    assert result["mismatch_id"] == 2


# ---- PII safety in details ----------------------------------------------------


def test_audit_detail_is_redacted(test_settings):
    record(
        "leak me",
        settings=test_settings,
        note="email me at jane.doe@example.com",
        nested={"caller": "+1 555 123 4567"},
    )
    rows = _rows(test_settings)
    raw = str(rows[0].detail)
    assert "jane.doe@example.com" not in raw
    assert "+1 555 123 4567" not in raw
    assert rows[0].detail["note"].find("@example.com") == -1


# ---- old-schema upgrade --------------------------------------------------------


def _build_old_schema_db(path):
    """Create an old-style calls.db (no qa_dimensions, no guard_reasons, no audit_log/transcription_cache)."""
    conn = sqlite3.connect(str(path))
    conn.execute(
        """
        CREATE TABLE calls (
            id VARCHAR(36) PRIMARY KEY,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            audio_filename VARCHAR(255),
            duration_seconds FLOAT NOT NULL DEFAULT 0.0,
            language VARCHAR(16) NOT NULL DEFAULT 'en',
            status VARCHAR(32) NOT NULL DEFAULT 'pending',
            transcript TEXT DEFAULT '',
            intent VARCHAR(64) DEFAULT 'general_inquiry',
            intent_confidence FLOAT DEFAULT 0.0,
            sentiment VARCHAR(32) DEFAULT 'neutral',
            sentiment_confidence FLOAT DEFAULT 0.0,
            sentiment_score FLOAT DEFAULT 0.0,
            quality_score FLOAT DEFAULT 0.0,
            escalate BOOLEAN DEFAULT 0,
            escalation_priority VARCHAR(32) DEFAULT 'low',
            escalation_reason TEXT DEFAULT '',
            escalation_queue VARCHAR(32) DEFAULT 'standard',
            summary TEXT DEFAULT '',
            key_points JSON DEFAULT '[]',
            resolution TEXT DEFAULT '',
            guard_severity VARCHAR(32) DEFAULT 'none',
            guard_threat BOOLEAN DEFAULT 0,
            guard_blocked BOOLEAN DEFAULT 0,
            classification_label VARCHAR(32) DEFAULT 'safe',
            chain_used JSON DEFAULT '[]',
            chain_attempts JSON DEFAULT '[]',
            llm_error TEXT DEFAULT '',
            redacted_text TEXT DEFAULT '',
            llm_error_detail TEXT DEFAULT '',
            notes JSON DEFAULT '[]',
            report_path VARCHAR(512) DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE segments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            call_id VARCHAR(36) NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
            idx INTEGER NOT NULL,
            start_sec FLOAT DEFAULT 0.0,
            end_sec FLOAT DEFAULT 0.0,
            text TEXT DEFAULT ''
        )
        """
    )
    conn.commit()
    conn.close()


def test_ensure_schema_upgrades_old_db(test_settings):
    _build_old_schema_db(test_settings.db_path)
    init_db(test_settings)

    engine, SessionLocal = init_db(test_settings)
    with engine.connect() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(calls)").fetchall()}
        assert "qa_dimensions" in cols
        assert "qa_incomplete" in cols
        assert "guard_reasons" in cols
        tables = {
            row[0]
            for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert "audit_log" in tables
        assert "transcription_cache" in tables
        triggers = {
            row[0]
            for row in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        assert "audit_log_no_update" in triggers
        assert "audit_log_no_delete" in triggers

    # audit_log is append-only even after upgrade
    record("post-upgrade", settings=test_settings)
    with engine.connect() as conn, pytest.raises(Exception):
        conn.exec_driver_sql("DELETE FROM audit_log WHERE id = 1")

    # old data still readable
    rows = _rows(test_settings)
    assert len(rows) == 1


# ---- JSON export ---------------------------------------------------------------


def test_export_call_json_has_schema_and_audit(test_settings):
    from services.db import new_call_id, save_call
    from services.reports import export_call_json

    cid = new_call_id()
    save_call(test_settings, {"call_id": cid, "status": "processed", "transcript": "hi"})
    record("call received", call_id=cid, settings=test_settings)
    record("persisted", call_id=cid, settings=test_settings)

    path = export_call_json(cid, settings=test_settings)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["id"] == cid
    assert payload["status"] == "processed"
    assert payload["guard"]["label"] == "safe"
    assert payload["audit"], "audit trail must be included"
    events = [entry["event"] for entry in payload["audit"]]
    assert "call received" in events
    assert "persisted" in events
    # hash fields must be present and non-empty
    assert all(entry["hash"] for entry in payload["audit"])


def test_export_batch_json_includes_calls(test_settings):
    from services.db import new_call_id, save_call
    from services.reports import export_batch_json

    save_call(test_settings, {"call_id": new_call_id(), "status": "processed", "transcript": "one"})
    save_call(test_settings, {"call_id": new_call_id(), "status": "blocked", "transcript": "two"})
    path = export_batch_json(settings=test_settings)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["count"] == 2
    assert len(payload["calls"]) == 2
    assert all(c["schema_version"] == 1 for c in payload["calls"])
