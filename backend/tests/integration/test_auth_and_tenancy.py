"""Integration tests for authentication, authorization, and organization isolation."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.services.mock_seeder import seed_organization_mock_data
from app.models import Organization, Repository


def _register_and_login(
    client: TestClient,
    email: str,
    password: str,
    full_name: str,
    org_name: str,
) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_health_endpoint(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["mock_mode"] is True


def test_register_login_and_me(client: TestClient):
    data = _register_and_login(
        client,
        "alice@alpha.dev",
        "StrongPassword123!",
        "Alice Engineer",
        "Alpha Org",
    )
    token = data["access_token"]
    assert data["user"]["email"] == "alice@alpha.dev"
    assert len(data["user"]["organizations"]) == 1

    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["full_name"] == "Alice Engineer"

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha.dev", "password": "StrongPassword123!"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@alpha.dev", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401


def test_organization_isolation_prevents_cross_tenant_access(
    client: TestClient, db_session: Session
):
    alpha = _register_and_login(
        client, "alice@alpha.dev", "StrongPassword123!", "Alice", "Alpha Org"
    )
    beta = _register_and_login(
        client, "bob@beta.dev", "StrongPassword123!", "Bob", "Beta Org"
    )

    alpha_org_id = alpha["user"]["organizations"][0]["id"]
    beta_org_id = beta["user"]["organizations"][0]["id"]
    alpha_token = alpha["access_token"]
    beta_token = beta["access_token"]

    # Seed mock data only in Alpha Org
    alpha_org = db_session.query(Organization).filter(Organization.id == alpha_org_id).one()
    seed_organization_mock_data(db_session, alpha_org)
    db_session.commit()
    assert (
        db_session.query(Repository).filter(Repository.organization_id == alpha_org_id).count()
        == 3
    )

    # Bob cannot impersonate Alpha via X-Organization-Id header
    forbidden = client.get(
        "/api/v1/organizations/current",
        headers={
            "Authorization": f"Bearer {beta_token}",
            "X-Organization-Id": alpha_org_id,
        },
    )
    assert forbidden.status_code == 403

    # Alpha can access Alpha's org settings and update AI toggle
    ok = client.patch(
        "/api/v1/organizations/current",
        headers={
            "Authorization": f"Bearer {alpha_token}",
            "X-Organization-Id": alpha_org_id,
        },
        json={"ai_enabled": True},
    )
    assert ok.status_code == 200
    assert ok.json()["ai_enabled"] is True

    # Beta's org remains untouched
    beta_settings = client.get(
        "/api/v1/organizations/current",
        headers={"Authorization": f"Bearer {beta_token}"},
    )
    assert beta_settings.status_code == 200
    assert beta_settings.json()["id"] == beta_org_id
    assert beta_settings.json()["ai_enabled"] is False
