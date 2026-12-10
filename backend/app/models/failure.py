"""Failure classification and error fingerprinting models."""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, UUIDType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FailureCategory(str, enum.Enum):
    BUILD = "build_failure"
    TEST = "test_failure"
    DOCKER = "docker_container_failure"
    DEPLOYMENT_CONFIG = "deployment_config_failure"
    ENV_CREDENTIALS = "env_credential_issue"
    DEPENDENCY = "dependency_installation_failure"
    DB_MIGRATION = "database_migration_failure"
    NETWORK = "network_connectivity_failure"
    INFRA_RESOURCE = "infrastructure_resource_failure"
    K8S_HEALTHCHECK = "k8s_healthcheck_readiness_failure"
    UNKNOWN = "unknown_unclassified"


class ErrorFingerprint(Base):
    __tablename__ = "error_fingerprints"
    __table_args__ = (
        UniqueConstraint("organization_id", "fingerprint_hash", name="uq_org_fingerprint_hash"),
        Index("ix_fingerprints_org_last_seen", "organization_id", "last_seen_at"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fingerprint_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    normalized_signature: Mapped[str] = mapped_column(Text, nullable=False)
    sample_message: Mapped[str] = mapped_column(Text, nullable=False)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    affected_repos_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    failure_events = relationship("FailureEvent", back_populates="fingerprint")


class FailureEvent(Base):
    __tablename__ = "failure_events"
    __table_args__ = (
        Index("ix_failure_events_org_created", "organization_id", "created_at"),
        Index("ix_failure_events_org_category", "organization_id", "category"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workflow_run_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workflow_job_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workflow_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    fingerprint_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("error_fingerprints.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    classification_confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    matched_rule: Mapped[str] = mapped_column(String(120), nullable=False)
    error_summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_lines_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    rerun_succeeded: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    workflow_run = relationship("WorkflowRun", back_populates="failure_events")
    workflow_job = relationship("WorkflowJob", back_populates="failure_events")
    fingerprint = relationship("ErrorFingerprint", back_populates="failure_events")
    investigations = relationship("Investigation", back_populates="failure_event", cascade="all, delete-orphan")
    incident_reports = relationship("IncidentReport", back_populates="failure_event", cascade="all, delete-orphan")
