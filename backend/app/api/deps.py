"""API dependency helpers for authentication and multi-tenant organization isolation."""

from dataclasses import dataclass

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import AuditLog, Organization, OrganizationMember, User


@dataclass
class OrgContext:
    user: User
    organization: Organization
    role: str


def _extract_token(
    authorization: str | None = Header(default=None),
    access_token_cookie: str | None = Cookie(default=None, alias="deploylens_access_token"),
) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if access_token_cookie:
        return access_token_cookie.strip()
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )


def get_current_user(
    token: str = Depends(_extract_token),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc

    user = db.query(User).filter(User.id == payload["sub"], User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
        )
    return user


def get_org_context(
    user: User = Depends(get_current_user),
    x_organization_id: str | None = Header(default=None, alias="X-Organization-Id"),
    db: Session = Depends(get_db),
) -> OrgContext:
    """Resolve and enforce organization-level multi-tenant membership."""
    query = db.query(OrganizationMember).filter(OrganizationMember.user_id == user.id)
    if x_organization_id:
        membership = query.filter(OrganizationMember.organization_id == x_organization_id).first()
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied for the requested organization",
            )
    else:
        membership = query.order_by(OrganizationMember.created_at.asc()).first()
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User does not belong to any organization",
            )

    org = db.query(Organization).filter(Organization.id == membership.organization_id).first()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return OrgContext(user=user, organization=org, role=membership.role)


def require_admin_role(ctx: OrgContext = Depends(get_org_context)) -> OrgContext:
    if ctx.role not in {"owner", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization owner or admin permissions required",
        )
    return ctx


def record_audit_log(
    db: Session,
    organization_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    user_id: str | None = None,
    details: dict | None = None,
    request: Request | None = None,
) -> None:
    ip = request.client.host if request and request.client else None
    entry = AuditLog(
        organization_id=organization_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details_json=details or {},
        ip_address=ip,
    )
    db.add(entry)
