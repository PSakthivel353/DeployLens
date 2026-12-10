"""Repository and GitHub installation schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class GitHubStatusResponse(BaseModel):
    configured: bool
    mock_mode: bool
    app_slug: str | None
    installations_count: int
    message: str


class ConnectInstallationRequest(BaseModel):
    installation_id: int = Field(gt=0)
    account_login: str = Field(min_length=1, max_length=120)
    account_type: str = Field(default="Organization", max_length=32)


class GitHubInstallationResponse(BaseModel):
    id: str
    installation_id: int
    account_login: str
    account_type: str
    status: str
    created_at: datetime


class RepositorySummaryResponse(BaseModel):
    id: str
    github_repo_id: int
    full_name: str
    default_branch: str
    is_active: bool
    is_mock: bool
    total_runs: int
    failed_runs: int
    success_rate: float
    last_run_at: datetime | None
    last_conclusion: str | None
