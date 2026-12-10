"""Main API v1 router."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    dashboard,
    failures,
    fingerprints,
    github,
    health,
    jobs,
    organizations,
    reports,
    repositories,
    runs,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(dashboard.router)
api_router.include_router(repositories.router)
api_router.include_router(runs.router)
api_router.include_router(failures.router)
api_router.include_router(fingerprints.router)
api_router.include_router(reports.router)
api_router.include_router(webhooks.router)
api_router.include_router(github.router)
api_router.include_router(jobs.router)
