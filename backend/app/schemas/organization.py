"""Organization settings and audit log schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class OrganizationSettingsResponse(BaseModel):
    id: str
    name: str
    slug: str
    ai_enabled: bool
    log_retention_days: int
    llm_provider: str
    mock_mode: bool
    ai_data_notice: str


class OrganizationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    ai_enabled: bool | None = None
    log_retention_days: int | None = Field(default=None, ge=1, le=365)


class AuditLogResponse(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    details: dict
    ip_address: str | None
    created_at: datetime
