"""Incident report creation and response schemas."""

from datetime import datetime
from pydantic import BaseModel, Field


class CreateReportRequest(BaseModel):
    failure_event_id: str
    title: str | None = Field(default=None, max_length=255)


class IncidentReportResponse(BaseModel):
    id: str
    failure_event_id: str
    investigation_id: str | None
    title: str
    report_markdown: str
    metadata: dict
    created_at: datetime
