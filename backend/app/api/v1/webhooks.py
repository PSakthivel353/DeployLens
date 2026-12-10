"""GitHub webhook receiver endpoint with HMAC-SHA256 verification and idempotency."""

import json

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.rate_limit import rate_limit_dependency
from app.schemas.webhook import WebhookAckResponse
from app.services.webhook_service import (
    SUPPORTED_WEBHOOK_EVENTS,
    create_processing_job,
    record_webhook_delivery,
    verify_github_signature,
)
from app.workers.tasks import dispatch_webhook_job

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
logger = get_logger(__name__)


@router.post(
    "/github",
    response_model=WebhookAckResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_dependency("webhook_github", limit=120))],
)
async def receive_github_webhook(
    request: Request,
    x_github_event: str | None = Header(default=None, alias="X-GitHub-Event"),
    x_github_delivery: str | None = Header(default=None, alias="X-GitHub-Delivery"),
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    x_deploylens_mock_webhook: str | None = Header(
        default=None, alias="X-DeployLens-Mock-Webhook"
    ),
    db: Session = Depends(get_db),
) -> WebhookAckResponse:
    settings = get_settings()
    raw_body = await request.body()

    if not x_github_event or not x_github_delivery:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing required X-GitHub-Event or X-GitHub-Delivery header",
        )

    signature_valid = False
    if settings.github_webhook_secret:
        signature_valid = verify_github_signature(
            raw_body, x_hub_signature_256, settings.github_webhook_secret
        )
        if not signature_valid:
            logger.warning(
                "Rejected GitHub webhook with invalid signature (delivery=%s)",
                x_github_delivery,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid X-Hub-Signature-256 signature",
            )
    elif settings.is_mock_mode and x_deploylens_mock_webhook == "true":
        signature_valid = False
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="GITHUB_WEBHOOK_SECRET is not configured",
        )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON webhook payload",
        ) from exc

    event, is_duplicate = record_webhook_delivery(
        db,
        delivery_id=x_github_delivery,
        event_type=x_github_event,
        signature_valid=signature_valid,
        payload=payload,
    )
    if is_duplicate:
        return WebhookAckResponse(
            status="duplicate_ignored",
            delivery_id=x_github_delivery,
            event_type=x_github_event,
            duplicate=True,
        )

    if x_github_event not in SUPPORTED_WEBHOOK_EVENTS:
        db.commit()
        return WebhookAckResponse(
            status="ignored_event",
            delivery_id=x_github_delivery,
            event_type=x_github_event,
            duplicate=False,
        )

    job = create_processing_job(
        db,
        organization_id=event.organization_id,
        task_name="deploylens.process_webhook_event",
        entity_type="webhook_event",
        entity_id=event.id,
    )
    db.commit()

    dispatch_status = dispatch_webhook_job(db, event.id, job)
    return WebhookAckResponse(
        status=dispatch_status,
        delivery_id=x_github_delivery,
        event_type=x_github_event,
        duplicate=False,
        processing_job_id=job.id,
    )
