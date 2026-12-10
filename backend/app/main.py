"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging, get_logger
import app.models  # noqa: F401

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    logger.info(
        "Starting %s (env=%s, mock_mode=%s, llm_provider=%s)",
        settings.app_name,
        settings.environment,
        settings.is_mock_mode,
        settings.llm_provider,
    )
    if settings.environment == "development" and settings.database_url.startswith("sqlite"):
        Base.metadata.create_all(bind=engine)

    if settings.is_mock_mode and settings.seed_demo_data_on_startup:
        db = SessionLocal()
        try:
            from app.services.mock_seeder import ensure_demo_workspace

            ensure_demo_workspace(db)
        except Exception as exc:
            logger.warning("Startup demo seeding skipped/failed: %s", exc)
        finally:
            db.close()

    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DeployLens API",
        version="0.1.0",
        description="Deployment Failure Intelligence Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred."},
        )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
