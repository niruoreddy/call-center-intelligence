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
    classification_label = mapped_column(String(32), default="safe")
    chain_used = mapped_column(JSON, default=list)
    chain_attempts = mapped_column(JSON, default=list)
    llm_error = mapped_column(Text, default="")
    redacted_text = mapped_column(Text, default="")
    llm_error_detail = mapped_column(Text, default="")
    notes = mapped_column(JSON, default=list)
    report_path = mapped_column(String(512), default="")
    segments = relationship("Segment", back_populates="call", cascade="all, delete-orphan")


class Segment(Base):
    __tablename__ = "segments"
    __table_args__ = (UniqueConstraint("call_id", "idx", name="uq_segment_call_idx"),)

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_id = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    idx = mapped_column(Integer, nullable=False)
    start_sec = mapped_column(Float, default=0.0)
    end_sec = mapped_column(Float, default=0.0)
    text = mapped_column(Text, default="")
    call = relationship("Call", back_populates="segments")
