"""AI-powered failure investigation model."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, UUIDType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (Index("ix_investigations_org_failure", "organization_id", "failure_event_id"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    failure_event_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("failure_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    most_likely_cause: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confirmed_facts_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    hypotheses_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    supporting_evidence_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    historical_context_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    recent_changes_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    recommended_steps_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    alternative_causes_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    failure_event = relationship("FailureEvent", back_populates="investigations")
