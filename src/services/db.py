"""SQLite-backed persistence layer for calls and segments."""

from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from database.models import Base, Call, Segment, TranscriptionCache, _utcnow
from security.guard import redact_pii
from utils.config import Settings


def _redacted(text) -> str:
    return redact_pii(text or "").text


def _parse_dt(value):
    """Coerce a string or datetime into a naive UTC datetime (or None)."""
    if value is None or value == "":
        return None
    from datetime import datetime

    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except Exception:  # noqa: BLE001
        return None


def _redact_qa(payload):
    """PII-safety for the qa_dimensions payload stored on a call."""
    if not isinstance(payload, dict):
        return {}
    out = dict(payload)
    dims = payload.get("dimensions") or {}
    redacted_dims = {}
    for name, dim in dims.items():
        if isinstance(dim, dict):
            redacted_dims[name] = {
                **dim,
                "justification": _redacted(dim.get("justification", "")),
                "timestamps": list(dim.get("timestamps", []) or []),
            }
        else:
            redacted_dims[name] = dim
    out["dimensions"] = redacted_dims
    flags = payload.get("flags") or []
    out["flags"] = [
        {**f, "flag": _redacted(f.get("flag", "")), "timestamp": str(f.get("timestamp", ""))}
        for f in flags
        if isinstance(f, dict)
    ]
    return out


def _rebuild_transcription_cache_if_needed(engine) -> None:
    """Drop a legacy transcription_cache (PK = raw audio_sha256, no cache_key)
    and recreate it as the S5 composite-key table. The cache is disposable —
    stale entries are never reused across decode-setting changes.
    """
    with engine.connect() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(transcription_cache)").fetchall()}
    if cols and "cache_key" not in cols:
        with engine.connect() as conn:
            conn.exec_driver_sql("DROP TABLE transcription_cache")
            conn.commit()
        TranscriptionCache.__table__.create(engine)


def ensure_schema(settings: Settings) -> None:
    """Create missing tables and add columns missing from an existing (old) DB.

    Idempotent. Safe to call on every startup; old `calls.db` files keep working.
    """
    engine = create_engine(f"sqlite:///{settings.db_path}", echo=False)
    _rebuild_transcription_cache_if_needed(engine)
    Base.metadata.create_all(engine)
    with engine.connect() as conn:
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(calls)").fetchall()}
        if "qa_dimensions" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN qa_dimensions TEXT DEFAULT '{}'")
        if "qa_incomplete" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN qa_incomplete BOOLEAN DEFAULT 0")
        if "guard_reasons" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN guard_reasons JSON DEFAULT '[]'")
        if "review_status" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN review_status VARCHAR(32) DEFAULT ''")
        if "review_reason" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN review_reason TEXT DEFAULT ''")
        if "reviewer" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN reviewer VARCHAR(64) DEFAULT ''")
        if "decision" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN decision VARCHAR(32) DEFAULT ''")
        if "reviewed_at" not in cols:
            conn.exec_driver_sql("ALTER TABLE calls ADD COLUMN reviewed_at DATETIME DEFAULT NULL")
        seg_cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(segments)").fetchall()}
        if seg_cols and "speaker" not in seg_cols:
            conn.exec_driver_sql("ALTER TABLE segments ADD COLUMN speaker VARCHAR(16) DEFAULT ''")
        # Append-only triggers on audit_log (idempotent)
        conn.exec_driver_sql(
            "CREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log "
            "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
        conn.exec_driver_sql(
            "CREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log "
            "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
        conn.commit()


def init_db(settings: Settings):
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    ensure_schema(settings)
    engine = create_engine(f"sqlite:///{settings.db_path}", echo=False)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    return engine, SessionLocal


def new_call_id() -> str:
    return str(uuid.uuid4())


def save_call(settings: Settings, state: dict, session: Session | None = None) -> str:
    engine, SessionLocal = init_db(settings)
    cid = state.get("call_id") or new_call_id()
    own = session is None
    sess = session or SessionLocal()
    try:
        call = Call(
            id=cid,
            created_at=_utcnow(),
            updated_at=_utcnow(),
            audio_filename=Path(state.get("audio_path", "")).name if state.get("audio_path") else None,
            duration_seconds=float(state.get("duration_seconds", 0.0) or 0.0),
            language=state.get("language", "en"),
            status=state.get("status", "processed"),
            # PII never reaches the database: everything stored is redacted
            transcript=_redacted(state.get("transcript", "")),
            intent=_redacted(state.get("intent", "general_inquiry")),
            intent_confidence=float(state.get("intent_confidence", 0.0) or 0.0),
            sentiment=_redacted(state.get("sentiment", "neutral")),
            sentiment_confidence=float(state.get("sentiment_confidence", 0.0) or 0.0),
            sentiment_score=float(state.get("sentiment_score", 0.0) or 0.0),
            quality_score=float(state.get("quality_score", 0.0) or 0.0),
            qa_dimensions=_redact_qa(state.get("qa_dimensions") or {}),
            qa_incomplete=bool(state.get("qa_incomplete", False)),
            escalate=bool(state.get("escalate", False)),
            escalation_priority=_redacted(state.get("escalation_priority", "low")),
            escalation_reason=_redacted(state.get("escalation_reason", "")),
            escalation_queue=_redacted(state.get("escalation_queue", "standard")),
            summary=_redacted(state.get("summary", "")),
            key_points=[_redacted(p) for p in (state.get("key_points", []) or [])],
            resolution=_redacted(state.get("resolution", "")),
            guard_severity=state.get("guard_severity", "none"),
            guard_threat=bool(state.get("guard_threat", False)),
            guard_blocked=bool(state.get("guard_blocked", False)),
            guard_reasons=[_redacted(r) for r in (state.get("guard_reasons") or [])],
            classification_label=state.get("classification_label", "safe"),
            chain_used=state.get("chain_used", []) or [],
            chain_attempts=state.get("chain_attempts", []) or [],
            llm_error=_redacted(state.get("llm_error", "")),
            redacted_text=_redacted(state.get("redacted_text", "")),
            notes=[_redacted(n) for n in (state.get("notes", []) or [])],
            segments=[],
            review_status=_redacted(state.get("review_status", "")),
            review_reason=_redacted(state.get("review_reason", "")),
            reviewer=_redacted(state.get("reviewer", "")),
            decision=_redacted(state.get("decision", "")),
            reviewed_at=_parse_dt(state.get("reviewed_at")),
        )
        for i, seg in enumerate(state.get("segments", []) or []):
            call.segments.append(
                Segment(
                    idx=i,
                    start_sec=float(seg.get("start", 0.0) or 0.0),
                    end_sec=float(seg.get("end", 0.0) or 0.0),
                    text=_redacted(seg.get("text", "")),
                    speaker=str(seg.get("speaker", "") or "")[:16],
                )
            )
        sess.add(call)
        sess.commit()
        return cid
    finally:
        if own:
            sess.close()


def pending_review_calls(settings: Settings, limit: int = 50) -> list[dict]:
    """Calls waiting for supervisor review (status == 'pending_review')."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = (
            sess.execute(
                select(Call)
                .where(Call.status == "pending_review")
                .order_by(Call.created_at.asc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [call_to_dict(r) for r in rows]


def update_review(
    settings: Settings, call_id: str, *, decision: str, reviewer: str, review_status: str, status: str
) -> dict | None:
    """Record a supervisor decision on a pending_review call.

    Sets reviewer / decision / review_status / reviewed_at / status and commits.
    Returns the updated call dict, or None if the call does not exist.
    """
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        row = sess.get(Call, call_id)
        if row is None:
            return None
        row.reviewer = (reviewer or "")[:64]
        row.decision = (decision or "")[:32]
        row.review_status = (review_status or "")[:32]
        row.status = status
        row.reviewed_at = _utcnow()
        sess.commit()
        return call_to_dict(row)


def list_calls(settings: Settings, limit: int = 50, offset: int = 0) -> list[dict]:
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = (
            sess.execute(select(Call).order_by(Call.created_at.desc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return [call_to_dict(r) for r in rows]


def get_call(settings: Settings, call_id: str) -> dict | None:
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        row = sess.get(Call, call_id)
        return call_to_dict(row) if row else None


def call_to_dict(call: Call) -> dict:
    return {
        "id": call.id,
        "created_at": call.created_at.isoformat() if call.created_at else None,
        "updated_at": call.updated_at.isoformat() if call.updated_at else None,
        "audio_filename": call.audio_filename,
        "duration_seconds": call.duration_seconds,
        "language": call.language,
        "status": call.status,
        "transcript": call.transcript,
        "intent": call.intent,
        "intent_confidence": call.intent_confidence,
        "sentiment": call.sentiment,
        "sentiment_confidence": call.sentiment_confidence,
        "sentiment_score": call.sentiment_score,
        "quality_score": call.quality_score,
        "qa_dimensions": call.qa_dimensions or {},
        "qa_incomplete": call.qa_incomplete,
        "escalate": call.escalate,
        "escalation_priority": call.escalation_priority,
        "escalation_reason": call.escalation_reason,
        "escalation_queue": call.escalation_queue,
        "summary": call.summary,
        "key_points": call.key_points or [],
        "resolution": call.resolution,
        "guard_severity": call.guard_severity,
        "guard_threat": call.guard_threat,
        "guard_blocked": call.guard_blocked,
        "guard_reasons": call.guard_reasons or [],
        "classification_label": call.classification_label,
        "chain_used": call.chain_used or [],
        "chain_attempts": call.chain_attempts or [],
        "llm_error": call.llm_error,
        "redacted_text": call.redacted_text,
        "notes": call.notes or [],
        "report_path": call.report_path,
        "review_status": call.review_status or "",
        "review_reason": call.review_reason or "",
        "reviewer": call.reviewer or "",
        "decision": call.decision or "",
        "reviewed_at": call.reviewed_at.isoformat() if call.reviewed_at else None,
        "segments": [
            {"idx": s.idx, "start": s.start_sec, "end": s.end_sec, "text": s.text, "speaker": s.speaker}
            for s in (call.segments or [])
        ],
    }


def aggregate_stats(settings: Settings) -> dict:
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = sess.execute(select(Call)).scalars().all()
        total = len(rows)
        if total == 0:
            return {
                "total_calls": 0,
                "avg_quality": 0.0,
                "avg_sentiment": 0.0,
                "escalations": 0,
                "blocked": 0,
                "high_risk": 0,
            }
        avg_quality = sum(r.quality_score for r in rows) / total
        avg_sentiment = sum(r.sentiment_score for r in rows) / total
        escalations = sum(1 for r in rows if r.escalate)
        blocked = sum(1 for r in rows if r.guard_blocked)
        high_risk = sum(1 for r in rows if r.escalation_priority in {"high", "critical"})
        return {
            "total_calls": total,
            "avg_quality": round(avg_quality, 2),
            "avg_sentiment": round(avg_sentiment, 3),
            "escalations": escalations,
            "blocked": blocked,
            "high_risk": high_risk,
        }


# ---------------------------------------------------------------------------
# Transcription cache — keyed by the composite cache key
# ``audio_sha256 | model_size | language | decode_settings_version``.
# Redacted text only; the raw sha256 is kept as a regular column.
# ---------------------------------------------------------------------------


def _redact_segment(seg) -> dict:
    """Redact the text of one segment (keeping words/speaker/timestamps)."""
    if not isinstance(seg, dict):
        return {"start": 0.0, "end": 0.0, "text": _redacted(str(seg))}
    out = {k: v for k, v in seg.items() if k != "text"}
    out["text"] = _redacted(str(seg.get("text", "") or ""))
    words = seg.get("words") or []
    if words:
        out["words"] = [
            {
                "start": float((w or {}).get("start", 0.0) or 0.0),
                "end": float((w or {}).get("end", 0.0) or 0.0),
                "word": _redacted(str((w or {}).get("word", "") or "")),
                "probability": float((w or {}).get("probability", 0.0) or 0.0),
            }
            for w in words
            if isinstance(w, dict)
        ]
    return out


def get_cached_transcription(settings: Settings, cache_key: str) -> dict | None:
    """Return the cached transcription for this composite key, or None."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        row = sess.get(TranscriptionCache, cache_key)
        if row is None:
            return None
        return {
            "text": row.text,
            "segments": list(row.segments or []),
            "language": row.language,
            "duration_seconds": row.duration,
            "confidence": row.confidence,
            "model_size": row.model_size,
            "hits": row.hits,
            "decode_settings_version": row.decode_settings_version,
        }


def put_cached_transcription(
    settings: Settings,
    cache_key: str,
    audio_sha256: str,
    model_size: str,
    text: str,
    segments: list,
    language: str = "en",
    duration: float = 0.0,
    confidence: float = 0.0,
    decode_settings_version: str = "v1",
) -> None:
    """Insert or refresh the cache entry (redacted text only)."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        row = sess.get(TranscriptionCache, cache_key)
        redacted_segments = [_redact_segment(s) for s in (segments or [])]
        if row is not None:
            row.hits = (row.hits or 0) + 1
            row.text = _redacted(text)
            row.segments = redacted_segments
            row.language = language
            row.duration = float(duration or 0.0)
            row.confidence = float(confidence or 0.0)
            row.model_size = model_size
            row.audio_sha256 = audio_sha256 or row.audio_sha256
            row.decode_settings_version = decode_settings_version
            sess.commit()
            return
        sess.add(
            TranscriptionCache(
                cache_key=cache_key,
                audio_sha256=audio_sha256,
                model_size=model_size,
                language=language,
                decode_settings_version=decode_settings_version,
                text=_redacted(text),
                segments=redacted_segments,
                duration=float(duration or 0.0),
                confidence=float(confidence or 0.0),
                created_at=_utcnow(),
                hits=0,
            )
        )
        sess.commit()


def increment_cache_hits(settings: Settings, cache_key: str) -> int:
    """Increment and return the hits counter for a cached transcription."""
    _, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        row = sess.get(TranscriptionCache, cache_key)
        if row is None:
            return 0
        row.hits = (row.hits or 0) + 1
        sess.commit()
        return row.hits
