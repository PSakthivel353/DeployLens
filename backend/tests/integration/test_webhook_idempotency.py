"""Integration tests for webhook signature enforcement and duplicate delivery protection."""

import hashlib
import hmac
import json

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import GitHubInstallation, Organization, WebhookEvent, WorkflowRun


def _sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_duplicate_webhook_delivery_is_idempotent(
    client: TestClient, db_session: Session, monkeypatch
):
    secret = "webhook-secret-12345"
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", secret)
    get_settings.cache_clear()

    try:
        org = Organization(name="Webhook Org", slug="webhook-org")
        db_session.add(org)
        db_session.flush()
        inst = GitHubInstallation(
            organization_id=org.id,
            installation_id=55001122,
            account_login="acme-cloud",
            account_type="Organization",
            permissions_json={"actions": "read"},
        )
        db_session.add(inst)
        db_session.commit()

        payload = {
            "action": "completed",
            "installation": {"id": 55001122},
            "repository": {"id": 900102, "full_name": "acme-cloud/payments-api", "default_branch": "main"},
            "workflow_run": {
                "id": 111222333,
                "name": "CI",
                "run_number": 5,
                "run_attempt": 1,
                "event": "push",
                "status": "completed",
                "conclusion": "failure",
                "head_branch": "main",
                "head_sha": "abc123def456",
            },
        }
        raw = json.dumps(payload).encode("utf-8")
        headers = {
            "X-GitHub-Event": "workflow_run",
            "X-GitHub-Delivery": "delivery-uuid-001",
            "X-Hub-Signature-256": _sign(raw, secret),
            "Content-Type": "application/json",
        }

        # Bad signature must fail with 401
        bad_headers = {**headers, "X-Hub-Signature-256": "sha256=invalid"}
        bad_res = client.post("/api/v1/webhooks/github", content=raw, headers=bad_headers)
        assert bad_res.status_code == 401

        # First valid delivery
        first = client.post("/api/v1/webhooks/github", content=raw, headers=headers)
        assert first.status_code == 202, first.text
        assert first.json()["duplicate"] is False

        # Duplicate delivery with same X-GitHub-Delivery
        second = client.post("/api/v1/webhooks/github", content=raw, headers=headers)
        assert second.status_code == 202
        assert second.json()["duplicate"] is True
        assert second.json()["status"] == "duplicate_ignored"

        assert db_session.query(WebhookEvent).filter(WebhookEvent.delivery_id == "delivery-uuid-001").count() == 1
        assert db_session.query(WorkflowRun).filter(WorkflowRun.github_run_id == 111222333).count() == 1
    finally:
        get_settings.cache_clear()
