"""Authentication endpoints (registration, login, logout, current user)."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit_dependency
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Organization, OrganizationMember, User
from app.schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    OrganizationSummary,
    RegisterRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or f"org-{uuid.uuid4().hex[:6]}"


def _build_user_response(db: Session, user: User) -> UserResponse:
    memberships = (
        db.query(OrganizationMember, Organization)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .filter(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.created_at.asc())
        .all()
    )
    orgs = [
        OrganizationSummary(
            id=org.id,
            name=org.name,
            slug=org.slug,
            role=member.role,
            ai_enabled=org.ai_enabled,
            log_retention_days=org.log_retention_days,
        )
        for member, org in memberships
    ]
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
        organizations=orgs,
    )


def _set_auth_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key="deploylens_access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth_register", limit=10))],
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    base_slug = _slugify(payload.organization_name)
    slug = base_slug
    if db.query(Organization).filter(Organization.slug == slug).first():
        slug = f"{base_slug}-{uuid.uuid4().hex[:4]}"

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
    )
    org = Organization(name=payload.organization_name.strip(), slug=slug, ai_enabled=False)
    db.add(user)
    db.add(org)
    db.flush()

    membership = OrganizationMember(organization_id=org.id, user_id=user.id, role="owner")
    db.add(membership)
    record_audit_log(
        db,
        organization_id=org.id,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        details={"email": user.email},
        request=request,
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(access_token=token, user=_build_user_response(db, user))


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit_dependency("auth_login", limit=20))],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    membership = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.user_id == user.id)
        .order_by(OrganizationMember.created_at.asc())
        .first()
    )
    if membership:
        record_audit_log(
            db,
            organization_id=membership.organization_id,
            action="user.login",
            resource_type="user",
            resource_id=user.id,
            user_id=user.id,
            request=request,
        )
        db.commit()

    token = create_access_token(user.id)
    _set_auth_cookie(response, token)
    return AuthTokenResponse(access_token=token, user=_build_user_response(db, user))


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie("deploylens_access_token", path="/")
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    return _build_user_response(db, user)
