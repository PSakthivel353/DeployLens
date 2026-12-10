"""Integration tests for GitHubAppClient and ingestion pipeline using mocked GitHub HTTP responses."""

import io
import zipfile

import httpx
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import GitHubInstallation, Organization, Repository, WebhookEvent, WorkflowJob, WorkflowRun
from app.services.github_client import GitHubAppClient
from app.services.ingestion_service import process_webhook_event


def _generate_test_rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")


@respx.mock
def test_github_pipeline_fetches_jobs_and_zip_logs_with_mock_api(
    db_session: Session, monkeypatch
):
    pem = _generate_test_rsa_pem()
    monkeypatch.setenv("GITHUB_APP_ID", "123456")
    monkeypatch.setenv("GITHUB_PRIVATE_KEY", pem)
    monkeypatch.setenv("GITHUB_API_BASE_URL", "https://api.github.com")
    get_settings.cache_clear()

    try:
        org = Organization(name="GH Mock Org", slug="gh-mock-org")
        db_session.add(org)
        db_session.flush()

        inst = GitHubInstallation(
            organization_id=org.id,
            installation_id=777888,
            account_login="acme-cloud",
            account_type="Organization",
            permissions_json={"actions": "read"},
        )
        db_session.add(inst)
        db_session.flush()

        # Build a zipped log payload as GitHub Actions returns
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("1_build.txt", "2026-12-09T10:00:00Z npm error code ERESOLVE\nExit code 1")
        zip_bytes = buf.getvalue()

        respx.post("https://api.github.com/app/installations/777888/access_tokens").mock(
            return_value=httpx.Response(
                201,
                json={"token": "ghs_test_installation_token", "expires_at": "2099-01-01T00:00:00Z"},
            )
        )
        respx.get("https://api.github.com/repos/acme-cloud/api/actions/runs/445566/jobs?per_page=100").mock(
            return_value=httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 99001,
                            "name": "build-and-test",
                            "status": "completed",
                            "conclusion": "failure",
                            "runner_name": "ubuntu-24.04",
                            "steps": [{"name": "npm ci", "status": "completed", "conclusion": "failure", "number": 1}],
                        }
                    ]
                },
            )
        )
        respx.get("https://api.github.com/repos/acme-cloud/api/actions/jobs/99001/logs").mock(
            return_value=httpx.Response(200, content=zip_bytes)
        )

        ev = WebhookEvent(
            organization_id=org.id,
            delivery_id="mock-gh-delivery-1",
            event_type="workflow_run",
            action="completed",
            signature_valid=True,
            payload_json={
                "action": "completed",
                "installation": {"id": 777888},
                "repository": {"id": 888999, "full_name": "acme-cloud/api", "default_branch": "main"},
                "workflow_run": {
                    "id": 445566,
                    "name": "CI",
                    "run_number": 12,
                    "run_attempt": 1,
                    "event": "push",
                    "status": "completed",
                    "conclusion": "failure",
                    "head_branch": "main",
                    "head_sha": "abc999",
                },
            },
        )
        db_session.add(ev)
        db_session.commit()

        client = GitHubAppClient(max_retries=1)
        result = process_webhook_event(db_session, ev.id, github_client=client)
        assert result["status"] == "processed"
        assert result["jobs_processed"] == 1

        repo = db_session.query(Repository).filter(Repository.github_repo_id == 888999).one()
        assert repo.full_name == "acme-cloud/api"
        run = db_session.query(WorkflowRun).filter(WorkflowRun.github_run_id == 445566).one()
        assert run.conclusion == "failure"
        job = db_session.query(WorkflowJob).filter(WorkflowJob.github_job_id == 99001).one()
        assert job.log_fetch_status == "fetched"
        assert "ERESOLVE" in (job.raw_log_text or "")
    finally:
        get_settings.cache_clear()
