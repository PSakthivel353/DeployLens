"""Mock / Demo Mode seeder for local development and evaluation without GitHub credentials."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.security import hash_password
from app.models import (
    Organization,
    OrganizationMember,
    Repository,
    User,
    WorkflowJob,
    WorkflowRun,
)

logger = get_logger(__name__)

DEMO_USER_EMAIL = "demo@deploylens.dev"
DEMO_USER_PASSWORD = "DemoPassword123!"
DEMO_ORG_SLUG = "acme-cloud"


def _find_samples_dir() -> Path:
    candidates = [
        Path(__file__).resolve().parents[3] / "samples" / "logs",
        Path("/samples/logs"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def ensure_demo_workspace(db: Session) -> Organization:
    """Create default demo user and organization if none exist."""
    org = db.query(Organization).filter(Organization.slug == DEMO_ORG_SLUG).first()
    user = db.query(User).filter(User.email == DEMO_USER_EMAIL).first()

    if not org:
        org = Organization(
            name="Acme Cloud Engineering",
            slug=DEMO_ORG_SLUG,
            ai_enabled=True,
            log_retention_days=30,
        )
        db.add(org)
        db.flush()

    if not user:
        user = User(
            email=DEMO_USER_EMAIL,
            password_hash=hash_password(DEMO_USER_PASSWORD),
            full_name="Alex Rivera (Demo Admin)",
        )
        db.add(user)
        db.flush()

    membership = (
        db.query(OrganizationMember)
        .filter(
            OrganizationMember.organization_id == org.id,
            OrganizationMember.user_id == user.id,
        )
        .first()
    )
    if not membership:
        db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
        db.flush()

    seed_organization_mock_data(db, org)
    db.commit()
    return org


def seed_organization_mock_data(db: Session, org: Organization) -> dict:
    """Seed representative repositories, runs, and sample logs for an organization."""
    if db.query(Repository).filter(Repository.organization_id == org.id, Repository.is_mock.is_(True)).count() > 0:
        return {"repositories_created": 0, "runs_created": 0, "already_seeded": True}

    now = datetime.now(timezone.utc)
    repos_spec = [
        (900101, "acme-cloud/web-dashboard", "main"),
        (900102, "acme-cloud/payments-api", "main"),
        (900103, "acme-cloud/checkout-service", "main"),
    ]
    repos: list[Repository] = []
    for gh_id, name, branch in repos_spec:
        repo = Repository(
            organization_id=org.id,
            github_repo_id=gh_id,
            full_name=name,
            default_branch=branch,
            is_active=True,
            is_mock=True,
        )
        db.add(repo)
        repos.append(repo)
    db.flush()

    samples_dir = _find_samples_dir()
    sample_scenarios = [
        (0, "CI Build & Lint", "success", "main", "a1b2c3d", "chore: bump eslint config", None, 48),
        (0, "CI Build & Lint", "failure", "feat/billing-ui", "b2c3d4e", "feat: display org subscription tier", "build_failure_ts.log", 36),
        (0, "CI Build & Lint", "failure", "deps/react-19", "c3d4e5f", "chore: upgrade react to 19.0.0", "dependency_npm_conflict.log", 28),
        (0, "CI Build & Lint", "failure", "feat/bundle-opt", "d4e5f6a", "perf: enable source maps in prod bundle", "infra_oom_killed.log", 18),
        (1, "Backend Test & Migrate", "success", "main", "e5f6a7b", "fix: normalize invoice currency rounding", None, 40),
        (1, "Backend Test & Migrate", "failure", "fix/proration", "f6a7b8c", "fix: adjust mid-cycle proration formula", "test_failure_pytest.log", 30),
        (1, "Backend Test & Migrate", "failure", "feat/tax-bps", "112233a", "db: add tax_rate_bps column to invoices", "db_migration_alembic.log", 22),
        (1, "Deploy Payments Helm", "failure", "main", "223344b", "ops: update helm chart values", "deployment_config_yaml.log", 14),
        (1, "Deploy Payments Helm", "failure", "main", "334455c", "ops: rotate vault integration keys", "env_credentials_missing.log", 10),
        (2, "Build & Deploy Checkout", "success", "main", "445566d", "chore: update health endpoint timeout", None, 44),
        (2, "Build & Deploy Checkout", "failure", "main", "556677e", "build: slim multistage dockerfile", "docker_build_failure.log", 20),
        (2, "Build & Deploy Checkout", "failure", "main", "667788f", "ops: push image to ghcr", "network_timeout_registry.log", 12),
        (2, "Build & Deploy Checkout", "failure", "main", "778899a", "feat: add checkout readiness check", "k8s_readiness_probe.log", 6),
        (2, "Build & Deploy Checkout", "failure", "main", "889900b", "chore: run post-release verification hook", "unknown_exit_code.log", 3),
        (1, "Backend Test & Migrate", "failure", "feat/tax-bps-2", "990011c", "db: retry migration on staging", "db_migration_alembic.log", 2),
    ]

    runs_created = 0
    last_success_by_repo: dict[str, str] = {}

    for idx, (repo_idx, wf_name, conclusion, branch, sha, msg, log_file, hours_ago) in enumerate(sample_scenarios, start=1):
        repo = repos[repo_idx]
        started = now - timedelta(hours=hours_ago)
        completed = started + timedelta(minutes=3, seconds=15)
        run = WorkflowRun(
            organization_id=org.id,
            repository_id=repo.id,
            github_run_id=800000 + idx,
            workflow_name=wf_name,
            run_number=100 + idx,
            attempt=1,
            event="push" if branch == "main" else "pull_request",
            status="completed",
            conclusion=conclusion,
            branch=branch,
            commit_sha=sha + "000000000000000000000000000000000"[: 40 - len(sha)],
            commit_message=msg,
            actor_login="alex-rivera",
            html_url=f"https://github.com/{repo.full_name}/actions/runs/{800000 + idx}",
            started_at=started,
            completed_at=completed,
            previous_successful_run_id=last_success_by_repo.get(repo.id),
            created_at=completed,
        )
        db.add(run)
        db.flush()
        runs_created += 1

        if conclusion == "success":
            last_success_by_repo[repo.id] = run.id

        raw_log = ""
        if log_file and (samples_dir / log_file).exists():
            raw_log = (samples_dir / log_file).read_text(encoding="utf-8")
        elif conclusion == "success":
            raw_log = f"{started.isoformat()} Workflow completed successfully.\nAll checks passed."

        job = WorkflowJob(
            organization_id=org.id,
            workflow_run_id=run.id,
            github_job_id=900000 + idx,
            name="build-and-deploy" if conclusion == "failure" else "ci-checks",
            status="completed",
            conclusion=conclusion,
            runner_name="ubuntu-24.04",
            steps_json=[
                {"name": "Checkout", "status": "completed", "conclusion": "success", "number": 1},
                {
                    "name": "Run pipeline step",
                    "status": "completed",
                    "conclusion": conclusion,
                    "number": 2,
                },
            ],
            started_at=started,
            completed_at=completed,
            raw_log_text=raw_log,
            redacted_log_text=raw_log,
            log_fetch_status="fetched",
            created_at=completed,
        )
        db.add(job)
        db.flush()

        if conclusion == "failure":
            from app.services.failure_pipeline import process_failed_job

            process_failed_job(db, job=job, run=run, repo=repo)

    return {"repositories_created": len(repos), "runs_created": runs_created, "already_seeded": False}
