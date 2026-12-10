"""Health check and readiness endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def liveness() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
        "mock_mode": settings.is_mock_mode,
        "llm_provider": settings.llm_provider,
    }


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    db_ok = False
    redis_ok = False

    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    try:
        import redis

        client = redis.from_url(settings.redis_url, socket_connect_timeout=0.5)
        redis_ok = bool(client.ping())
    except Exception:
        redis_ok = False

    overall = "ready" if db_ok else "degraded"
    return {
        "status": overall,
        "database": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "down",
        "mock_mode": settings.is_mock_mode,
    }
