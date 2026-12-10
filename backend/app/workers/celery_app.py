"""Celery application configuration with reliability and timeout guards."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "deploylens",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Safe across worker crashes/restarts
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Task timeouts
    task_soft_time_limit=120,
    task_time_limit=180,
    # Daily log retention cleanup at 02:30 UTC
    beat_schedule={
        "enforce-log-retention-daily": {
            "task": "deploylens.enforce_log_retention",
            "schedule": crontab(hour=2, minute=30),
        }
    },
)
