"""Webhook and background job schemas."""

from datetime import datetime
from pydantic import BaseModel


class WebhookAckResponse(BaseModel):
    status: str
    delivery_id: str
    event_type: str
    duplicate: bool = False
    processing_job_id: str | None = None


class ProcessingJobResponse(BaseModel):
    id: str
    task_name: str
    celery_task_id: str | None
    entity_type: str
    entity_id: str
    status: str
    attempts: int
    last_error: str | None
    created_at: datetime
    updated_at: datetime
