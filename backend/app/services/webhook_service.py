"""Webhook signature verification and idempotent event ingestion."""

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models import GitHubInstallation, ProcessingJob, Repository, WebhookEvent

logger = get_logger(__name__)

SUPPORTED_WEBHOOK_EVENTS = {"workflow_run", "workflow_job", "ping"}


def verify_github_signature(
    raw_body: bytes, signature_header: str | None, secret: str | None = None
) -> bool:
    """Verify GitHub X-Hub-Signature-256 HMAC-SHA256 signature in constant time."""
    webhook_secret = secret if secret is not None else get_settings().github_webhook_secret
    if not webhook_secret or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False

    expected_mac = hmac.new(
        webhook_secret.encode("utf-8"),
        msg=raw_body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    expected = f"sha256={expected_mac}"
    return hmac.compare_digest(expected, signature_header.strip())


def resolve_organization_for_payload(db: Session, payload: dict[str, Any]) -> str | None:
    """Resolve organization_id from installation_id or github repository id."""
    installation = payload.get("installation") or {}
    inst_id = installation.get("id")
    if inst_id is not None:
        inst = (
            db.query(GitHubInstallation)
            .filter(GitHubInstallation.installation_id == int(inst_id))
            .first()
        )
        if inst:
            return inst.organization_id

    repo_data = payload.get("repository") or {}
    repo_id = repo_data.get("id")
    if repo_id is not None:
        repo = db.query(Repository).filter(Repository.github_repo_id == int(repo_id)).first()
        if repo:
            return repo.organization_id
    return None


def record_webhook_delivery(
    db: Session,
    *,
    delivery_id: str,
    event_type: str,
    signature_valid: bool,
    payload: dict[str, Any],
) -> tuple[WebhookEvent, bool]:
    """
    Persist webhook event idempotently using unique delivery_id.
    Returns (webhook_event, is_duplicate).
    """
    existing = db.query(WebhookEvent).filter(WebhookEvent.delivery_id == delivery_id).first()
    if existing:
        return existing, True

    org_id = resolve_organization_for_payload(db, payload)
    action = payload.get("action")
    status = "received" if event_type in SUPPORTED_WEBHOOK_EVENTS else "ignored"

    event = WebhookEvent(
        organization_id=org_id,
        delivery_id=delivery_id,
        event_type=event_type,
        action=action,
        signature_valid=signature_valid,
        payload_json=payload,
        processing_status=status,
        received_at=datetime.now(timezone.utc),
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.query(WebhookEvent).filter(WebhookEvent.delivery_id == delivery_id).one()
        return existing, True

    return event, False


def create_processing_job(
    db: Session,
    *,
    organization_id: str | None,
    task_name: str,
    entity_type: str,
    entity_id: str,
    celery_task_id: str | None = None,
) -> ProcessingJob:
    job = ProcessingJob(
        organization_id=organization_id,
        task_name=task_name,
        celery_task_id=celery_task_id,
        entity_type=entity_type,
        entity_id=entity_id,
        status="queued",
        attempts=0,
    )
    db.add(job)
    db.flush()
    return job
