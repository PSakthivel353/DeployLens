"""Unit tests for Markdown and PDF incident report generation."""

from datetime import datetime, timezone

from app.models import (
    ErrorFingerprint,
    FailureEvent,
    Investigation,
    Repository,
    WorkflowJob,
    WorkflowRun,
)
from app.services.report_service import (
    build_incident_report_markdown,
    render_incident_report_pdf,
)


def test_markdown_and_pdf_report_generation():
    now = datetime.now(timezone.utc)
    repo = Repository(
        id="r1",
        organization_id="o1",
        github_repo_id=101,
        full_name="acme/api",
        default_branch="main",
    )
    run = WorkflowRun(
        id="run1",
        organization_id="o1",
        repository_id="r1",
        github_run_id=501,
        workflow_name="Deploy API",
        run_number=42,
        attempt=1,
        event="push",
        status="completed",
        conclusion="failure",
        branch="main",
        commit_sha="abcdef1234567890",
        commit_message="fix: update migration",
    )
    job = WorkflowJob(
        id="j1",
        organization_id="o1",
        workflow_run_id="run1",
        github_job_id=901,
        name="migrate-and-deploy",
    )
    fp = ErrorFingerprint(
        id="fp1",
        organization_id="o1",
        fingerprint_hash="a" * 64,
        category="database_migration_failure",
        normalized_signature="DuplicateColumn",
        sample_message="column already exists",
        occurrence_count=3,
    )
    fe = FailureEvent(
        id="f1",
        organization_id="o1",
        repository_id="r1",
        workflow_run_id="run1",
        workflow_job_id="j1",
        fingerprint_id="fp1",
        category="database_migration_failure",
        classification_confidence=0.92,
        matched_rule="database_migration",
        error_summary='DuplicateColumn: column "tax_rate_bps" already exists',
        evidence_lines_json=[{"line_number": 5, "text": 'DuplicateColumn: column "tax_rate_bps" already exists'}],
        rerun_succeeded=False,
        created_at=now,
    )
    inv = Investigation(
        id="inv1",
        organization_id="o1",
        failure_event_id="f1",
        provider_name="mock",
        model_name="deploylens-evidence-v1",
        status="completed",
        summary="Alembic migration failed because column already exists.",
        most_likely_cause="Schema drift on target database.",
        confirmed_facts_json=["Log line L5 reported DuplicateColumn"],
        hypotheses_json=["Prior manual hotfix added the column."],
        recommended_steps_json=["Inspect alembic_version table."],
        alternative_causes_json=["Concurrent migration job."],
        recent_changes_json=["Commit abcdef1 (correlation != causation)"],
        confidence_level="high",
        insufficient_evidence=False,
    )

    md = build_incident_report_markdown(
        title="Incident: DB Migration Failure",
        repo=repo,
        run=run,
        job=job,
        failure=fe,
        fingerprint=fp,
        investigation=inv,
    )
    assert "acme/api" in md
    assert "Deploy API" in md
    assert "abcdef1234567890" in md
    assert "Did not succeed on rerun" in md
    assert "Inspect alembic_version table." in md

    pdf_bytes = render_incident_report_pdf("Incident: DB Migration Failure", md)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500
