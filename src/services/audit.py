"""Append-only, hash-chained audit log.

Every event is stored in the audit_log table together with a sha256 hash over
the previous hash plus the canonical JSON of the row, so tampering with any
stored row is detectable via verify_chain().

Append-only guarantees:
- SQLAlchemy before_update / before_delete listeners raise on any mutation,
- SQLite triggers raise on raw UPDATE/DELETE (RAISE(ABORT, ...)),
- there is no code path that mutates or deletes audit rows.

Detail payloads carry counts, types, provider names and booleans — never raw
PII or transcript text. Every string value in the detail is redacted by
security.guard.redact_pii before it is stored, even if a bug passes one through.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import event, select

from database.models import AuditLog
from security.guard import redact_pii
from services.db import init_db
from utils.config import load_settings

EVENT_VERSION = 1


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _redact_detail(value: Any) -> Any:
    """Redact PII from every string in a nested detail payload."""
    if isinstance(value, str):
        return redact_pii(value).text
    if isinstance(value, dict):
        return {str(_redact_detail(k)): _redact_detail(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact_detail(v) for v in value]
    return value


def _hash_row(row: dict, prev_hash: str) -> str:
    payload = {
        "id": row.get("id"),
        "ts": row.get("ts"),
        "call_id": row.get("call_id") or "",
        "event": row.get("event"),
        "actor": row.get("actor"),
        "severity": row.get("severity"),
        "detail": row.get("detail") or {},
    }
    return hashlib.sha256(f"{prev_hash}{_canonical(payload)}".encode()).hexdigest()


def _row_hash(row: dict) -> str:
    return _hash_row(row, row.get("prev_hash", ""))


def _row_dict(row: AuditLog) -> dict:
    ts = row.ts.isoformat() if row.ts else None
    return {
        "id": row.id,
        "ts": ts,
        "call_id": row.call_id,
        "event": row.event,
        "actor": row.actor,
        "severity": row.severity,
        "detail": row.detail or {},
    }


def _last_hash(session) -> str:
    stmt = select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)
    row = session.execute(stmt).first()
    return row[0] if row else ""


@event.listens_for(AuditLog, "before_update")
def _no_update(mapper, connection, target):
    raise RuntimeError("audit_log is append-only: UPDATE is not allowed")


@event.listens_for(AuditLog, "before_delete")
def _no_delete(mapper, connection, target):
    raise RuntimeError("audit_log is append-only: DELETE is not allowed")


def record(
    event: str,
    call_id: str | None = None,
    actor: str = "system",
    severity: str = "info",
    settings=None,
    **detail,
) -> int:
    """Append one audit row. Returns the new row id."""
    if settings is None:
        settings = load_settings()
    cleaned = _redact_detail(detail) if detail else {}
    engine, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        last = sess.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(1)).scalars().first()
        prev_hash = last.hash if last is not None else ""
        next_id = (last.id + 1) if last is not None else 1
        ts = _now_iso()
        payload = {
            "id": next_id,
            "ts": ts,
            "call_id": call_id,
            "event": str(event)[:64],
            "actor": str(actor)[:64],
            "severity": str(severity)[:32],
            "detail": cleaned,
        }
        row_hash = _hash_row(payload, prev_hash)
        row = AuditLog(
            id=next_id,
            call_id=call_id,
            event=payload["event"],
            actor=payload["actor"],
            severity=payload["severity"],
            detail=cleaned,
            prev_hash=prev_hash,
            hash=row_hash,
        )
        # ts: DateTime column — set it explicitly so the hashed payload matches the row
        from datetime import datetime

        row.ts = datetime.fromisoformat(ts)
        sess.add(row)
        sess.commit()
        return row.id


def verify_chain(settings=None) -> dict:
    """Recompute the hash chain. Returns {ok, rows, mismatch_id}."""
    if settings is None:
        settings = load_settings()
    engine, SessionLocal = init_db(settings)
    with SessionLocal() as sess:
        rows = sess.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()
        ok = True
        mismatch_id = None
        prev = ""
        for row in rows:
            if row.prev_hash != prev:
                ok = False
                mismatch_id = row.id
                break
            expected = _hash_row(_row_dict(row), prev)
            if expected != row.hash:
                ok = False
                mismatch_id = row.id
                break
            prev = row.hash
        return {"ok": ok, "rows": len(rows), "mismatch_id": mismatch_id}
