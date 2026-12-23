"""SQLAlchemy ORM models for the call-center intelligence system."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Call(Base):
    __tablename__ = "calls"

    id = mapped_column(String(36), primary_key=True)
    created_at = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)
    audio_filename = mapped_column(String(255), nullable=True)
    duration_seconds = mapped_column(Float, default=0.0, nullable=False)
    language = mapped_column(String(16), default="en", nullable=False)
    status = mapped_column(String(32), default="pending", nullable=False)
    transcript = mapped_column(Text, default="")
    intent = mapped_column(String(64), default="general_inquiry")
    intent_confidence = mapped_column(Float, default=0.0)
    sentiment = mapped_column(String(32), default="neutral")
    sentiment_confidence = mapped_column(Float, default=0.0)
    sentiment_score = mapped_column(Float, default=0.0)
    quality_score = mapped_column(Float, default=0.0)
    qa_dimensions = mapped_column(JSON, default=dict)
    qa_incomplete = mapped_column(Boolean, default=False)
    escalate = mapped_column(Boolean, default=False)
    escalation_priority = mapped_column(String(32), default="low")
    escalation_reason = mapped_column(Text, default="")
    escalation_queue = mapped_column(String(32), default="standard")
    summary = mapped_column(Text, default="")
    key_points = mapped_column(JSON, default=list)
    resolution = mapped_column(Text, default="")
    guard_severity = mapped_column(String(32), default="none")
    guard_threat = mapped_column(Boolean, default=False)
    guard_blocked = mapped_column(Boolean, default=False)
    guard_reasons = mapped_column(JSON, default=list)
    classification_label = mapped_column(String(32), default="safe")
    chain_used = mapped_column(JSON, default=list)
    chain_attempts = mapped_column(JSON, default=list)
    llm_error = mapped_column(Text, default="")
    redacted_text = mapped_column(Text, default="")
    llm_error_detail = mapped_column(Text, default="")
    notes = mapped_column(JSON, default=list)
    report_path = mapped_column(String(512), default="")
    review_status = mapped_column(String(32), default="", nullable=False)
    review_reason = mapped_column(Text, default="", nullable=False)
    reviewer = mapped_column(String(64), default="", nullable=False)
    decision = mapped_column(String(32), default="", nullable=False)
    reviewed_at = mapped_column(DateTime, default=None, nullable=True)
    segments = relationship("Segment", back_populates="call", cascade="all, delete-orphan")


class AuditLog(Base):
    """Append-only audit trail. See services/audit.py for the append-only
    guarantees (ORM listeners + SQLite triggers + hash chain)."""

    __tablename__ = "audit_log"

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts = mapped_column(DateTime, default=_utcnow, nullable=False)
    call_id = mapped_column(String(36), nullable=True, index=True)  # no cascade delete
    event = mapped_column(String(64), nullable=False, index=True)
    actor = mapped_column(String(64), default="system", nullable=False)
    severity = mapped_column(String(32), default="info", nullable=False)
    detail = mapped_column(JSON, default=dict, nullable=False)
    prev_hash = mapped_column(String(128), default="", nullable=False)
    hash = mapped_column(String(128), nullable=False, default="")


class TranscriptionCache(Base):
    """Whisper cache: redacted transcript text keyed by the composite cache key.

    The primary key is the composite cache key
    ``audio_sha256 | model_size | language | decode_settings_version``
    (the decode-settings version is a bumped constant that invalidates stale
    cache entries when the decode settings change). The raw sha256 is kept as a
    regular column for audit/debug. Only redacted text is ever stored.
    """

    __tablename__ = "transcription_cache"

    cache_key = mapped_column(String(255), primary_key=True)
    audio_sha256 = mapped_column(String(64), nullable=False, default="")
    model_size = mapped_column(String(32), default="base", nullable=False)
    language = mapped_column(String(16), default="en", nullable=False)
    decode_settings_version = mapped_column(String(16), default="v1", nullable=False)
    text = mapped_column(Text, default="", nullable=False)
    segments = mapped_column(JSON, default=list, nullable=False)
    duration = mapped_column(Float, default=0.0, nullable=False)
    confidence = mapped_column(Float, default=0.0, nullable=False)
    created_at = mapped_column(DateTime, default=_utcnow, nullable=False)
    hits = mapped_column(Integer, default=0, nullable=False)


class Segment(Base):
    __tablename__ = "segments"
    __table_args__ = (UniqueConstraint("call_id", "idx", name="uq_segment_call_idx"),)

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_id = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    idx = mapped_column(Integer, nullable=False)
    start_sec = mapped_column(Float, default=0.0)
    end_sec = mapped_column(Float, default=0.0)
    text = mapped_column(Text, default="")
    speaker = mapped_column(String(16), default="")
    call = relationship("Call", back_populates="segments")


class Ticket(Base):
    """A supervisor ticket: one per call held for review (see services/tickets.py)."""

    __tablename__ = "tickets"

    id = mapped_column(Integer, primary_key=True, autoincrement=True)  # shown as T-0007
    call_id = mapped_column(String(36), nullable=False, unique=True, index=True)
    status = mapped_column(
        String(16), default="open", nullable=False, index=True
    )  # open | in_progress | resolved
    priority = mapped_column(String(16), default="medium", nullable=False)  # critical | high | medium | low
    categories = mapped_column(JSON, default=list, nullable=False)  # sensitive-data kinds that were seen
    reasons = mapped_column(JSON, default=list, nullable=False)  # why the call was held
    brief = mapped_column(Text, default="", nullable=False)  # the short summary a supervisor reads first
    assignee = mapped_column(String(64), default="", nullable=False)
    resolution = mapped_column(String(32), default="", nullable=False)  # approved | override
    resolution_note = mapped_column(Text, default="", nullable=False)
    created_at = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=_utcnow, nullable=False)
    resolved_at = mapped_column(DateTime, nullable=True)
    events = relationship("TicketEvent", back_populates="ticket", cascade="all, delete-orphan")


class TicketEvent(Base):
    """One line of a ticket's history: opened, assigned, note, resolved."""

    __tablename__ = "ticket_events"

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    ts = mapped_column(DateTime, default=_utcnow, nullable=False)
    actor = mapped_column(String(64), default="system", nullable=False)
    kind = mapped_column(String(16), nullable=False)
    text = mapped_column(Text, default="", nullable=False)
    ticket = relationship("Ticket", back_populates="events")
