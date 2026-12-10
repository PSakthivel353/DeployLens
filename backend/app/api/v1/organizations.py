"""Organization settings, audit logs, and mock demo seeding endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context, record_audit_log, require_admin_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models import AuditLog
from app.schemas.organization import (
    AuditLogResponse,
    OrganizationSettingsResponse,
    OrganizationUpdateRequest,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])

AI_DATA_NOTICE = (
    "When AI Investigation is enabled, redacted error excerpts (with credentials, tokens, "
    "and connection strings scrubbed), classified failure metadata, and commit titles are "
    "transmitted to the configured LLM provider. Raw unredacted logs are never sent."
)


@router.get("/current", response_model=OrganizationSettingsResponse)
def get_current_organization(
    ctx: OrgContext = Depends(get_org_context),
) -> OrganizationSettingsResponse:
    settings = get_settings()
    return OrganizationSettingsResponse(
        id=ctx.organization.id,
        name=ctx.organization.name,
        slug=ctx.organization.slug,
        ai_enabled=ctx.organization.ai_enabled,
        log_retention_days=ctx.organization.log_retention_days,
        llm_provider=settings.llm_provider,
        mock_mode=settings.is_mock_mode,
        ai_data_notice=AI_DATA_NOTICE,
    )


@router.patch("/current", response_model=OrganizationSettingsResponse)
def update_current_organization(
    payload: OrganizationUpdateRequest,
    request: Request,
    ctx: OrgContext = Depends(require_admin_role),
    db: Session = Depends(get_db),
) -> OrganizationSettingsResponse:
    org = ctx.organization
    changes: dict = {}
    if payload.name is not None:
        org.name = payload.name.strip()
        changes["name"] = org.name
    if payload.ai_enabled is not None:
        org.ai_enabled = payload.ai_enabled
        changes["ai_enabled"] = org.ai_enabled
    if payload.log_retention_days is not None:
        org.log_retention_days = payload.log_retention_days
        changes["log_retention_days"] = org.log_retention_days

    if changes:
        record_audit_log(
            db,
            organization_id=org.id,
            action="organization.settings_updated",
            resource_type="organization",
            resource_id=org.id,
            user_id=ctx.user.id,
            details=changes,
            request=request,
        )
        db.commit()
        db.refresh(org)

    settings = get_settings()
    return OrganizationSettingsResponse(
        id=org.id,
        name=org.name,
        slug=org.slug,
        ai_enabled=org.ai_enabled,
        log_retention_days=org.log_retention_days,
        llm_provider=settings.llm_provider,
        mock_mode=settings.is_mock_mode,
        ai_data_notice=AI_DATA_NOTICE,
    )


@router.get("/current/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    limit: int = 50,
    ctx: OrgContext = Depends(require_admin_role),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.organization_id == ctx.organization.id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        AuditLogResponse(
            id=row.id,
            action=row.action,
            resource_type=row.resource_type,
            resource_id=row.resource_id,
            details=row.details_json,
            ip_address=row.ip_address,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("/current/seed-mock")
def seed_mock_for_current_org(
    request: Request,
    ctx: OrgContext = Depends(require_admin_role),
    db: Session = Depends(get_db),
) -> dict:
    settings = get_settings()
    if not settings.is_mock_mode:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mock seeding is only available when MOCK_GITHUB_MODE is enabled",
        )
    from app.services.mock_seeder import seed_organization_mock_data

    summary = seed_organization_mock_data(db, ctx.organization)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="mock_data.seeded",
        resource_type="organization",
        resource_id=ctx.organization.id,
        user_id=ctx.user.id,
        details=summary,
        request=request,
    )
    db.commit()
    return {"status": "seeded", "mock_mode": True, **summary}
