"""Dashboard overview and analytics schemas."""

from datetime import datetime
from pydantic import BaseModel


class FailureSummarySchema(BaseModel):
    id: str
    repository_id: str
    repository_name: str
    workflow_name: str
    job_name: str
    branch: str
    commit_sha: str
    commit_message: str | None
    category: str
    category_label: str
    classification_confidence: float
    error_summary: str
    fingerprint_id: str
    fingerprint_hash: str
    occurrence_count: int
    rerun_succeeded: bool | None
    created_at: datetime


class FingerprintSummarySchema(BaseModel):
    id: str
    fingerprint_hash: str
    category: str
    category_label: str
    normalized_signature: str
    sample_message: str
    occurrence_count: int
    affected_repos_count: int
    first_seen_at: datetime
    last_seen_at: datetime


class CategoryCountSchema(BaseModel):
    category: str
    label: str
    count: int


class TrendPointSchema(BaseModel):
    date: str
    success: int
    failure: int


class DashboardOverviewResponse(BaseModel):
    total_runs: int
    successful_runs: int
    failed_runs: int
    cancelled_runs: int
    success_rate: float
    mock_mode: bool
    recent_failures: list[FailureSummarySchema]
    category_counts: list[CategoryCountSchema]
    recurring_fingerprints: list[FingerprintSummarySchema]
    trends: list[TrendPointSchema]
