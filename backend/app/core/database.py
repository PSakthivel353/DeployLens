"""SQLAlchemy 2.0 database engine, session management, and cross-dialect types."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import JSON, String, create_engine
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# Cross-dialect helpers: PostgreSQL uses native UUID/JSONB; SQLite tests use String(36)/JSON.
UUIDType = PG_UUID(as_uuid=False).with_variant(String(36), "sqlite")
JSONType = JSONB().with_variant(JSON(), "sqlite")


def create_db_engine(database_url: str | None = None):
    url = database_url or get_settings().database_url
    kwargs: dict[str, Any] = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine = create_db_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
