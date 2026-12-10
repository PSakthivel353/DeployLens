"""Celery tasks for webhook ingestion, AI investigation regeneration, and log retention."""

from datetime import datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.models import Organization, ProcessingJob, WebhookEvent, WorkflowJob
from app.services.github_client import GitHubClientError
from app.services.ingestion_service import process_webhook_event
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


def _update_job_record(
    job_id: str | None,
    *,
    status: str,
    attempts_delta: int = 0,
    last_error: str | None = None,
    celery_task_id: str | None = None,
) -> None:
    if not job_id:
        return
    db = SessionLocal()
    try:
        job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
        if not job:
            return
        job.status = status
        job.attempts = job.attempts + attempts_delta
        job.last_error = last_error
        if celery_task_id:
            job.celery_task_id = celery_task_id
        db.commit()
    finally:
        db.close()


@celery_app.task(
    bind=True,
    name="deploylens.process_webhook_event",
    autoretry_for=(GitHubClientError, ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=4,
)
def process_webhook_event_task(
    self, webhook_event_id: str, processing_job_id: str | None = None
) -> dict:
    """Process a GitHub webhook event with exponential backoff retries."""
    _update_job_record(
        processing_job_id,
        status="running",
        attempts_delta=1,
        celery_task_id=getattr(self.request, "id", None),
    )
    db = SessionLocal()
    try:
        result = process_webhook_event(db, webhook_event_id)
        _update_job_record(processing_job_id, status="succeeded", last_error=None)
        return result
    except (GitHubClientError, ConnectionError, TimeoutError) as exc:
        db.rollback()
        is_final = self.request.retries >= self.max_retries
        _update_job_record(
            processing_job_id,
            status="failed" if is_final else "retrying",
            last_error=str(exc)[:1000],
        )
        if is_final:
            ev = db.query(WebhookEvent).filter(WebhookEvent.id == webhook_event_id).first()
            if ev:
                ev.processing_status = "failed"
                ev.error_message = str(exc)[:1000]
                db.commit()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Non-retryable webhook processing error: %s", exc)
        _update_job_record(processing_job_id, status="failed", last_error=str(exc)[:1000])
        ev = db.query(WebhookEvent).filter(WebhookEvent.id == webhook_event_id).first()
        if ev:
            ev.processing_status = "failed"
            ev.error_message = str(exc)[:1000]
            db.commit()
        raise
    finally:
        db.close()


@celery_app.task(name="deploylens.enforce_log_retention")
def enforce_log_retention_task() -> dict:
    """Scrub expired raw/redacted logs according to each organization's retention policy."""
    db = SessionLocal()
    scrubbed_jobs = 0
    try:
        now = datetime.now(timezone.utc)
        orgs = db.query(Organization).all()
        for org in orgs:
            cutoff = now - timedelta(days=org.log_retention_days)
            expired = (
                db.query(WorkflowJob)
                .filter(
                    WorkflowJob.organization_id == org.id,
                    WorkflowJob.created_at < cutoff,
                    (WorkflowJob.raw_log_text.is_not(None))
                    | (WorkflowJob.redacted_log_text.is_not(None)),
                )
                .all()
            )
            for job in expired:
                job.raw_log_text = None
                job.redacted_log_text = None
                job.log_fetch_status = "expired"
                scrubbed_jobs += 1
        db.commit()
        return {"scrubbed_jobs": scrubbed_jobs}
    finally:
        db.close()


def dispatch_webhook_job(
    db, webhook_event_id: str, processing_job: ProcessingJob
) -> str:
    """
    Enqueue Celery background task; if Redis broker is unreachable in local dev,
    fall back safely to inline processing without stalling or losing the event.
    """
    from app.core.config import get_settings

    settings = get_settings()
    broker_reachable = False
    try:
        import redis

        client = redis.from_url(settings.celery_broker_url, socket_connect_timeout=0.3)
        broker_reachable = bool(client.ping())
    except Exception:
        broker_reachable = False

    if broker_reachable:
        try:
            async_result = process_webhook_event_task.apply_async(
                args=[webhook_event_id, processing_job.id]
            )
            processing_job.celery_task_id = async_result.id
            db.commit()
            return "queued"
        except Exception as exc:
            logger.warning("Celery enqueue failed (%s); falling back inline.", exc)

    logger.info("Processing webhook event %s inline (Redis/Celery not active).", webhook_event_id)
    try:
        processing_job.status = "running"
        processing_job.attempts += 1
        db.flush()
        process_webhook_event(db, webhook_event_id)
        processing_job.status = "succeeded"
        db.commit()
        return "processed_inline"
    except Exception as inner_exc:
        db.rollback()
        job = (
            db.query(ProcessingJob)
            .filter(ProcessingJob.id == processing_job.id)
            .first()
        )
        if job:
            job.status = "failed"
            job.last_error = str(inner_exc)[:1000]
            db.commit()
        return "failed"
