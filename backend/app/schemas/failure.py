"""Failure investigation, run history, and fingerprint schemas."""

from datetime import datetime
from pydantic import BaseModel

from app.schemas.dashboard import FailureSummarySchema, FingerprintSummarySchema


class InvestigationResponse(BaseModel):
    id: str
    provider_name: str
    model_name: str
    status: str
    summary: str
    most_likely_cause: str
    confirmed_facts: list[str]
    hypotheses: list[str]
    supporting_evidence: list[dict]
    historical_context: list[str]
    recent_changes: list[str]
    recommended_steps: list[str]
    alternative_causes: list[str]
    confidence_level: str
    insufficient_evidence: bool
    error_message: str | None
    created_at: datetime


class FailureDetailResponse(BaseModel):
    id: str
    repository_id: str
    repository_name: str
    workflow_run_id: str
    workflow_name: str
    run_number: int
    attempt: int
    branch: str
    commit_sha: str
    commit_message: str | None
    actor_login: str | None
    html_url: str | None
    job_id: str
    job_name: str
    runner_name: str | None
    steps: list[dict]
    category: str
    category_label: str
    classification_confidence: float
    matched_rule: str
    error_summary: str
    evidence_lines: list[dict]
    redacted_log_text: str
    raw_log_available: bool
    redaction_count: int
    log_truncated: bool
    log_fetch_status: str
    rerun_succeeded: bool | None
    created_at: datetime
    fingerprint: FingerprintSummarySchema
    similar_incidents: list[FailureSummarySchema]
    investigation: InvestigationResponse | None


class WorkflowRunHistoryItem(BaseModel):
    id: str
    repository_id: str
    repository_name: str
    github_run_id: int
    workflow_name: str
    run_number: int
    attempt: int
    event: str
    status: str
    conclusion: str | None
    branch: str
    commit_sha: str
    commit_message: str | None
    actor_login: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    failure_id: str | None
    failure_category: str | None
    failure_category_label: str | None
    fingerprint_hash: str | None


class FingerprintDetailResponse(BaseModel):
    fingerprint: FingerprintSummarySchema
    affected_repositories: list[str]
    occurrences: list[FailureSummarySchema]
