"""Workflow run and workflow job models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONType, UUIDType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        UniqueConstraint("repository_id", "github_run_id", "attempt", name="uq_repo_run_attempt"),
        Index("ix_workflow_runs_org_created", "organization_id", "created_at"),
        Index("ix_workflow_runs_repo_branch_conclusion", "repository_id", "branch", "conclusion"),
    )

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    repository_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    github_run_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    workflow_name: Mapped[str] = mapped_column(String(255), nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    event: Mapped[str] = mapped_column(String(64), default="push", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    conclusion: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    branch: Mapped[str] = mapped_column(String(255), default="main", nullable=False, index=True)
    commit_sha: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    commit_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_login: Mapped[str | None] = mapped_column(String(120), nullable=True)
    html_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    previous_successful_run_id: Mapped[str | None] = mapped_column(
        UUIDType, ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    repository = relationship("Repository", back_populates="workflow_runs")
    jobs = relationship("WorkflowJob", back_populates="workflow_run", cascade="all, delete-orphan")
    failure_events = relationship("FailureEvent", back_populates="workflow_run", cascade="all, delete-orphan")


class WorkflowJob(Base):
    __tablename__ = "workflow_jobs"
    __table_args__ = (UniqueConstraint("workflow_run_id", "github_job_id", name="uq_run_github_job"),)

    id: Mapped[str] = mapped_column(UUIDType, primary_key=True, default=lambda: str(uuid.uuid4()))
    organization_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workflow_run_id: Mapped[str] = mapped_column(
        UUIDType, ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    github_job_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    conclusion: Mapped[str | None] = mapped_column(String(32), nullable=True)
    runner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    steps_json: Mapped[list] = mapped_column(JSONType, default=list, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    raw_log_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    redacted_log_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    redaction_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    log_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    log_fetch_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    workflow_run = relationship("WorkflowRun", back_populates="jobs")
    failure_events = relationship("FailureEvent", back_populates="workflow_job", cascade="all, delete-orphan")
