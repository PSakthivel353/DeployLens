"""GitHub App connection and repository sync endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context, record_audit_log, require_admin_role
from app.core.config import get_settings
from app.core.database import get_db
from app.models import GitHubInstallation, Repository
from app.schemas.repository import (
    ConnectInstallationRequest,
    GitHubInstallationResponse,
    GitHubStatusResponse,
)
from app.services.github_client import GitHubAppClient, GitHubClientError

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/status", response_model=GitHubStatusResponse)
def github_integration_status(
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> GitHubStatusResponse:
    settings = get_settings()
    count = (
        db.query(GitHubInstallation)
        .filter(GitHubInstallation.organization_id == ctx.organization.id)
        .count()
    )
    if settings.has_github_credentials:
        msg = "GitHub App credentials configured."
    else:
        msg = (
            "GitHub App credentials are not configured. Running in explicit Mock / Demo Mode. "
            "Set GITHUB_APP_ID, GITHUB_PRIVATE_KEY (or PATH), and GITHUB_WEBHOOK_SECRET to enable live GitHub sync."
        )
    return GitHubStatusResponse(
        configured=settings.has_github_credentials,
        mock_mode=settings.is_mock_mode,
        app_slug=settings.github_app_slug or None,
        installations_count=count,
        message=msg,
    )


@router.get("/installations", response_model=list[GitHubInstallationResponse])
def list_installations(
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[GitHubInstallationResponse]:
    rows = (
        db.query(GitHubInstallation)
        .filter(GitHubInstallation.organization_id == ctx.organization.id)
        .order_by(GitHubInstallation.created_at.desc())
        .all()
    )
    return [
        GitHubInstallationResponse(
            id=r.id,
            installation_id=r.installation_id,
            account_login=r.account_login,
            account_type=r.account_type,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/installations/connect", response_model=GitHubInstallationResponse)
def connect_installation(
    payload: ConnectInstallationRequest,
    request: Request,
    ctx: OrgContext = Depends(require_admin_role),
    db: Session = Depends(get_db),
) -> GitHubInstallationResponse:
    settings = get_settings()
    if not settings.has_github_credentials:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "GitHub App credentials are not configured on this server. "
                "Live GitHub installations cannot be simulated; configure GITHUB_APP_ID and private key first."
            ),
        )

    existing = (
        db.query(GitHubInstallation)
        .filter(GitHubInstallation.installation_id == payload.installation_id)
        .first()
    )
    if existing and existing.organization_id != ctx.organization.id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This GitHub App installation is already linked to another organization.",
        )

    inst = existing or GitHubInstallation(
        organization_id=ctx.organization.id,
        installation_id=payload.installation_id,
        account_login=payload.account_login,
        account_type=payload.account_type,
        permissions_json={"actions": "read", "metadata": "read"},
    )
    db.add(inst)
    db.flush()

    client = GitHubAppClient()
    try:
        token = client.get_installation_token(inst)
        gh_repos = client.list_installation_repositories(token)
        for gh_repo in gh_repos:
            repo_id = int(gh_repo["id"])
            existing_repo = (
                db.query(Repository)
                .filter(
                    Repository.organization_id == ctx.organization.id,
                    Repository.github_repo_id == repo_id,
                )
                .first()
            )
            if not existing_repo:
                db.add(
                    Repository(
                        organization_id=ctx.organization.id,
                        installation_id=inst.id,
                        github_repo_id=repo_id,
                        full_name=gh_repo["full_name"],
                        default_branch=gh_repo.get("default_branch", "main"),
                        is_active=True,
                        is_mock=False,
                    )
                )
    except GitHubClientError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub installation verification failed: {exc}",
        ) from exc

    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="github.installation_connected",
        resource_type="github_installation",
        resource_id=inst.id,
        user_id=ctx.user.id,
        details={"installation_id": payload.installation_id},
        request=request,
    )
    db.commit()
    db.refresh(inst)

    return GitHubInstallationResponse(
        id=inst.id,
        installation_id=inst.installation_id,
        account_login=inst.account_login,
        account_type=inst.account_type,
        status=inst.status,
        created_at=inst.created_at,
    )
