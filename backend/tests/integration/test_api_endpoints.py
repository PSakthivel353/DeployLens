"""End-to-end API integration tests for dashboard, repos, runs, failures, fingerprints, and reports."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Organization
from app.services.mock_seeder import seed_organization_mock_data


def _setup_org_user(client: TestClient, email: str, org_name: str) -> tuple[str, str]:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Test Engineer",
            "organization_name": org_name,
        },
    )
    assert res.status_code == 201
    body = res.json()
    return body["access_token"], body["user"]["organizations"][0]["id"]


def test_full_dashboard_investigation_and_report_flow(
    client: TestClient, db_session: Session
):
    token, org_id = _setup_org_user(client, "lead@acme.dev", "Acme Demo")
    second_token, _ = _setup_org_user(client, "other@rival.dev", "Rival Org")

    org = db_session.query(Organization).filter(Organization.id == org_id).one()
    org.ai_enabled = True
    seed_organization_mock_data(db_session, org)
    db_session.commit()

    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org_id}

    # 1. Overview
    ov = client.get("/api/v1/dashboard/overview", headers=headers)
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["total_runs"] == 15
    assert ov_data["successful_runs"] == 3
    assert ov_data["failed_runs"] == 12
    assert len(ov_data["recurring_fingerprints"]) >= 1

    # 2. Repositories
    repos = client.get("/api/v1/repositories", headers=headers)
    assert repos.status_code == 200
    assert len(repos.json()) == 3
    repo_id = repos.json()[0]["id"]
    repo_detail = client.get(f"/api/v1/repositories/{repo_id}", headers=headers)
    assert repo_detail.status_code == 200

    # 3. History filtering
    runs = client.get(
        "/api/v1/runs?conclusion=failure&category=database_migration_failure",
        headers=headers,
    )
    assert runs.status_code == 200
    assert len(runs.json()) == 2

    # 4. Fingerprints
    fps = client.get("/api/v1/fingerprints", headers=headers)
    assert fps.status_code == 200
    top_fp = fps.json()[0]
    assert top_fp["occurrence_count"] == 2
    fp_detail = client.get(f"/api/v1/fingerprints/{top_fp['id']}", headers=headers)
    assert fp_detail.status_code == 200
    assert len(fp_detail.json()["occurrences"]) == 2

    # 5. Failure detail & AI investigation regeneration
    failure_id = ov_data["recent_failures"][0]["id"]
    detail = client.get(f"/api/v1/failures/{failure_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["investigation"]["status"] == "completed"

    regen = client.post(f"/api/v1/failures/{failure_id}/investigate", headers=headers)
    assert regen.status_code == 200
    assert regen.json()["status"] == "completed"

    # 6. Incident report creation & Markdown/PDF export
    rep = client.post(
        "/api/v1/reports",
        headers=headers,
        json={"failure_event_id": failure_id},
    )
    assert rep.status_code == 201
    report_id = rep.json()["id"]

    md_exp = client.get(f"/api/v1/reports/{report_id}/export?format=markdown", headers=headers)
    assert md_exp.status_code == 200
    assert "Incident Metadata" in md_exp.text

    pdf_exp = client.get(f"/api/v1/reports/{report_id}/export?format=pdf", headers=headers)
    assert pdf_exp.status_code == 200
    assert pdf_exp.content.startswith(b"%PDF-")

    # 7. Cross-tenant isolation: Rival Org cannot read Acme's failure or report
    rival_headers = {"Authorization": f"Bearer {second_token}"}
    assert client.get(f"/api/v1/failures/{failure_id}", headers=rival_headers).status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}/export?format=markdown", headers=rival_headers).status_code == 404
