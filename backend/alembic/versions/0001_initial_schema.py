"""Initial DeployLens schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid():
    return postgresql.UUID(as_uuid=False).with_variant(sa.String(36), "sqlite")


def _json():
    return postgresql.JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("ai_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("log_retention_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "organization_members",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", _uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_member"),
    )
    op.create_index("ix_org_members_user_org", "organization_members", ["user_id", "organization_id"])

    op.create_table(
        "github_installations",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("installation_id", sa.BigInteger(), nullable=False),
        sa.Column("account_login", sa.String(120), nullable=False),
        sa.Column("account_type", sa.String(32), nullable=False),
        sa.Column("permissions_json", _json(), nullable=False),
        sa.Column("encrypted_access_token", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_github_installations_installation_id", "github_installations", ["installation_id"], unique=True)
    op.create_index("ix_github_installations_organization_id", "github_installations", ["organization_id"])

    op.create_table(
        "repositories",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("installation_id", _uuid(), sa.ForeignKey("github_installations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("github_repo_id", sa.BigInteger(), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("default_branch", sa.String(120), nullable=False, server_default="main"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "github_repo_id", name="uq_org_github_repo"),
    )
    op.create_index("ix_repositories_org_fullname", "repositories", ["organization_id", "full_name"])

    op.create_table(
        "webhook_events",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("delivery_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=True),
        sa.Column("signature_valid", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload_json", _json(), nullable=False),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="received"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_webhook_events_delivery_id", "webhook_events", ["delivery_id"], unique=True)
    op.create_index("ix_webhook_events_status_received", "webhook_events", ["processing_status", "received_at"])

    op.create_table(
        "workflow_runs",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("repository_id", _uuid(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("github_run_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_name", sa.String(255), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("event", sa.String(64), nullable=False, server_default="push"),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("conclusion", sa.String(32), nullable=True),
        sa.Column("branch", sa.String(255), nullable=False, server_default="main"),
        sa.Column("commit_sha", sa.String(64), nullable=False),
        sa.Column("commit_message", sa.Text(), nullable=True),
        sa.Column("actor_login", sa.String(120), nullable=True),
        sa.Column("html_url", sa.String(500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("previous_successful_run_id", _uuid(), sa.ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("repository_id", "github_run_id", "attempt", name="uq_repo_run_attempt"),
    )
    op.create_index("ix_workflow_runs_org_created", "workflow_runs", ["organization_id", "created_at"])
    op.create_index("ix_workflow_runs_repo_branch_conclusion", "workflow_runs", ["repository_id", "branch", "conclusion"])

    op.create_table(
        "workflow_jobs",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_run_id", _uuid(), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("github_job_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("conclusion", sa.String(32), nullable=True),
        sa.Column("runner_name", sa.String(120), nullable=True),
        sa.Column("steps_json", _json(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("raw_log_text", sa.Text(), nullable=True),
        sa.Column("redacted_log_text", sa.Text(), nullable=True),
        sa.Column("redaction_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("log_truncated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("log_fetch_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workflow_run_id", "github_job_id", name="uq_run_github_job"),
    )
    op.create_index("ix_workflow_jobs_workflow_run_id", "workflow_jobs", ["workflow_run_id"])

    op.create_table(
        "error_fingerprints",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint_hash", sa.String(64), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("normalized_signature", sa.Text(), nullable=False),
        sa.Column("sample_message", sa.Text(), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("affected_repos_count", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("organization_id", "fingerprint_hash", name="uq_org_fingerprint_hash"),
    )
    op.create_index("ix_fingerprints_org_last_seen", "error_fingerprints", ["organization_id", "last_seen_at"])

    op.create_table(
        "failure_events",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("repository_id", _uuid(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_run_id", _uuid(), sa.ForeignKey("workflow_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workflow_job_id", _uuid(), sa.ForeignKey("workflow_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint_id", _uuid(), sa.ForeignKey("error_fingerprints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("classification_confidence", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("matched_rule", sa.String(120), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=False),
        sa.Column("evidence_lines_json", _json(), nullable=False),
        sa.Column("rerun_succeeded", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_failure_events_org_created", "failure_events", ["organization_id", "created_at"])
    op.create_index("ix_failure_events_org_category", "failure_events", ["organization_id", "category"])

    op.create_table(
        "investigations",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("failure_event_id", _uuid(), sa.ForeignKey("failure_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("model_name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("most_likely_cause", sa.Text(), nullable=False),
        sa.Column("confirmed_facts_json", _json(), nullable=False),
        sa.Column("hypotheses_json", _json(), nullable=False),
        sa.Column("supporting_evidence_json", _json(), nullable=False),
        sa.Column("historical_context_json", _json(), nullable=False),
        sa.Column("recent_changes_json", _json(), nullable=False),
        sa.Column("recommended_steps_json", _json(), nullable=False),
        sa.Column("alternative_causes_json", _json(), nullable=False),
        sa.Column("confidence_level", sa.String(16), nullable=False, server_default="low"),
        sa.Column("insufficient_evidence", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_investigations_org_failure", "investigations", ["organization_id", "failure_event_id"])

    op.create_table(
        "incident_reports",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("failure_event_id", _uuid(), sa.ForeignKey("failure_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("investigation_id", _uuid(), sa.ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", _uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("report_markdown", sa.Text(), nullable=False),
        sa.Column("metadata_json", _json(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_reports_org_id", "incident_reports", ["organization_id"])

    op.create_table(
        "audit_logs",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", _uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(120), nullable=True),
        sa.Column("details_json", _json(), nullable=False),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_org_created", "audit_logs", ["organization_id", "created_at"])

    op.create_table(
        "processing_jobs",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("organization_id", _uuid(), sa.ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_name", sa.String(120), nullable=False),
        sa.Column("celery_task_id", sa.String(120), nullable=True),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(120), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_processing_jobs_org_status", "processing_jobs", ["organization_id", "status"])


def downgrade() -> None:
    op.drop_table("processing_jobs")
    op.drop_table("audit_logs")
    op.drop_table("incident_reports")
    op.drop_table("investigations")
    op.drop_table("failure_events")
    op.drop_table("error_fingerprints")
    op.drop_table("workflow_jobs")
    op.drop_table("workflow_runs")
    op.drop_table("webhook_events")
    op.drop_table("repositories")
    op.drop_table("github_installations")
    op.drop_table("organization_members")
    op.drop_table("users")
    op.drop_table("organizations")
