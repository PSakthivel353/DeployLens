"""Unit and service tests for AI investigation validation, grounding, and degradation."""

import json
from sqlalchemy.orm import Session

from app.models import Organization, Repository, WorkflowJob, WorkflowRun
from app.services.ai.base import LLMProvider, LLMProviderError, LLMResponse
from app.services.ai.investigator import (
    build_investigation_context,
    generate_and_store_investigation,
    validate_and_ground_investigation,
)
from app.services.failure_pipeline import process_failed_job
from app.services.log_processor import parse_log_lines


class BrokenProvider(LLMProvider):
    provider_name = "broken-test"
    model_name = "broken-model"

    def generate(self, context_payload: dict) -> LLMResponse:
        raise LLMProviderError("Simulated upstream 503 outage")


def test_validate_rejects_malformed_json():
    lines = parse_log_lines("line1\nType error: missing prop")
    try:
        validate_and_ground_investigation("not valid json", lines)
        assert False, "Expected LLMProviderError"
    except LLMProviderError:
        pass


def test_validate_drops_hallucinated_log_citations_and_downgrades_confidence():
    lines = parse_log_lines("2026-12-08T10:00:00Z npm error code ERESOLVE\nExit code 1")
    payload = {
        "summary": "Dependency conflict",
        "most_likely_cause": "Peer dependency mismatch",
        "confirmed_facts": ["npm ci exited with code 1"],
        "hypotheses": ["react 19 incompatibility"],
        "supporting_evidence": [
            {
                "line_number": 99,
                "excerpt": "completely fabricated log line that does not exist",
                "note": "hallucinated",
            }
        ],
        "historical_context": [],
        "recent_changes": [],
        "recommended_steps": ["Check package.json"],
        "alternative_causes": [],
        "confidence_level": "high",
        "insufficient_evidence": False,
    }
    validated = validate_and_ground_investigation(json.dumps(payload), lines)
    assert validated.supporting_evidence == []
    assert validated.insufficient_evidence is True
    assert validated.confidence_level == "low"


def test_investigation_redacts_secrets_and_degrades_gracefully_on_outage(
    db_session: Session,
):
    org = Organization(name="AI Test Org", slug="ai-test-org", ai_enabled=True)
    db_session.add(org)
    db_session.flush()

    repo = Repository(
        organization_id=org.id,
        github_repo_id=10101,
        full_name="acme/service",
        default_branch="main",
    )
    db_session.add(repo)
    db_session.flush()

    run = WorkflowRun(
        organization_id=org.id,
        repository_id=repo.id,
        github_run_id=20202,
        workflow_name="Deploy",
        run_number=1,
        attempt=1,
        event="push",
        status="completed",
        conclusion="failure",
        branch="main",
        commit_sha="1234567890abcdef",
        commit_message="deploy update",
    )
    db_session.add(run)
    db_session.flush()

    job = WorkflowJob(
        organization_id=org.id,
        workflow_run_id=run.id,
        github_job_id=30303,
        name="deploy",
        status="completed",
        conclusion="failure",
        raw_log_text=(
            "Authorization: Bearer ghp_SECRET1234567890abcdef1234567890\n"
            "RuntimeError: Missing required environment variable: DATABASE_URL is not set\n"
        ),
    )
    db_session.add(job)
    db_session.flush()

    fe = process_failed_job(db_session, job=job, run=run, repo=repo, run_ai=False)
    context, _ = build_investigation_context(db_session, fe)
    assert "ghp_SECRET1234567890" not in context["redacted_log_excerpt"]

    # Mock provider succeeds and verifies grounded evidence
    inv_ok = generate_and_store_investigation(db_session, failure_event=fe)
    assert inv_ok.status == "completed"
    assert len(inv_ok.confirmed_facts_json) >= 1
    assert len(inv_ok.recommended_steps_json) >= 1

    # Broken provider degrades gracefully instead of crashing
    inv_err = generate_and_store_investigation(
        db_session, failure_event=fe, provider_override=BrokenProvider()
    )
    assert inv_err.status == "failed"
    assert "503" in (inv_err.error_message or "")
