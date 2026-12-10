"""Idempotent workflow run/job ingestion and rerun correlation service."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models import (
    FailureEvent,
    GitHubInstallation,
    Repository,
    WebhookEvent,
    WorkflowJob,
    WorkflowRun,
)
from app.services.github_client import (
    FetchedLogResult,
    GitHubAppClient,
    GitHubAuthError,
    GitHubClientError,
)

logger = get_logger(__name__)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _upsert_repository(
    db: Session,
    organization_id: str,
    repo_payload: dict[str, Any],
    installation_record: GitHubInstallation | None = None,
) -> Repository:
    gh_repo_id = int(repo_payload["id"])
    repo = (
        db.query(Repository)
        .filter(
            Repository.organization_id == organization_id,
            Repository.github_repo_id == gh_repo_id,
        )
        .first()
    )
    if repo:
        return repo

    repo = Repository(
        organization_id=organization_id,
        installation_id=installation_record.id if installation_record else None,
        github_repo_id=gh_repo_id,
        full_name=repo_payload.get("full_name", f"unknown/{gh_repo_id}"),
        default_branch=repo_payload.get("default_branch", "main"),
        is_active=True,
        is_mock=False,
    )
    db.add(repo)
    db.flush()
    return repo


def _find_previous_successful_run(
    db: Session, repository_id: str, workflow_name: str, current_run_id: str | None = None
) -> str | None:
    q = db.query(WorkflowRun).filter(
        WorkflowRun.repository_id == repository_id,
        WorkflowRun.workflow_name == workflow_name,
        WorkflowRun.conclusion == "success",
    )
    if current_run_id:
        q = q.filter(WorkflowRun.id != current_run_id)
    prev = q.order_by(WorkflowRun.completed_at.desc(), WorkflowRun.created_at.desc()).first()
    return prev.id if prev else None


def _mark_prior_failures_rerun_succeeded(
    db: Session,
    repository_id: str,
    commit_sha: str,
    workflow_name: str,
) -> None:
    prior_runs = (
        db.query(WorkflowRun.id)
        .filter(
            WorkflowRun.repository_id == repository_id,
            WorkflowRun.commit_sha == commit_sha,
            WorkflowRun.workflow_name == workflow_name,
            WorkflowRun.conclusion.in_(["failure", "timed_out"]),
        )
        .all()
    )
    prior_run_ids = [r[0] for r in prior_runs]
    if not prior_run_ids:
        return
    (
        db.query(FailureEvent)
        .filter(FailureEvent.workflow_run_id.in_(prior_run_ids))
        .update({"rerun_succeeded": True}, synchronize_session=False)
    )


def _process_failed_job_intelligence(
    db: Session,
    job: WorkflowJob,
    run: WorkflowRun,
    repo: Repository,
) -> None:
    """Invoke Milestone 3 failure intelligence & Milestone 4 AI investigation if available."""
    try:
        from app.services.failure_pipeline import process_failed_job
    except ImportError:
        logger.info("Failure intelligence pipeline not yet installed; metadata saved.")
        return

    process_failed_job(db, job=job, run=run, repo=repo)


def process_webhook_event(
    db: Session,
    webhook_event_id: str,
    github_client: GitHubAppClient | None = None,
) -> dict[str, Any]:
    """Process a stored GitHub webhook event idempotently."""
    event = db.query(WebhookEvent).filter(WebhookEvent.id == webhook_event_id).first()
    if not event:
        raise ValueError(f"WebhookEvent {webhook_event_id} not found")

    if event.event_type == "ping":
        event.processing_status = "processed"
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "processed", "event_type": "ping"}

    if event.processing_status == "ignored":
        return {"status": "ignored", "event_type": event.event_type}

    payload = event.payload_json or {}
    inst_payload = payload.get("installation") or {}
    inst_record: GitHubInstallation | None = None
    if inst_payload.get("id") is not None:
        inst_record = (
            db.query(GitHubInstallation)
            .filter(GitHubInstallation.installation_id == int(inst_payload["id"]))
            .first()
        )

    org_id = event.organization_id or (inst_record.organization_id if inst_record else None)
    if not org_id:
        event.processing_status = "ignored"
        event.error_message = "No matching organization/installation registered for this webhook."
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "ignored", "reason": "unknown_organization"}

    event.organization_id = org_id
    repo_payload = payload.get("repository") or {}
    if not repo_payload.get("id"):
        event.processing_status = "ignored"
        event.error_message = "Webhook payload missing repository metadata."
        event.processed_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "ignored", "reason": "missing_repository"}

    repo = _upsert_repository(db, org_id, repo_payload, inst_record)

    if event.event_type == "workflow_run":
        result = _handle_workflow_run_event(
            db, org_id, repo, inst_record, payload, github_client
        )
    elif event.event_type == "workflow_job":
        result = _handle_workflow_job_event(
            db, org_id, repo, inst_record, payload, github_client
        )
    else:
        result = {"status": "ignored", "event_type": event.event_type}

    event.processing_status = "processed"
    event.processed_at = datetime.now(timezone.utc)
    event.error_message = None
    db.commit()
    return result


def _handle_workflow_run_event(
    db: Session,
    org_id: str,
    repo: Repository,
    inst_record: GitHubInstallation | None,
    payload: dict[str, Any],
    github_client: GitHubAppClient | None,
) -> dict[str, Any]:
    wr = payload.get("workflow_run") or {}
    gh_run_id = int(wr["id"])
    attempt = int(wr.get("run_attempt") or 1)
    workflow_name = wr.get("name") or "CI Workflow"
    conclusion = wr.get("conclusion")
    status = wr.get("status") or "queued"
    commit_sha = wr.get("head_sha") or "0000000"
    head_commit = wr.get("head_commit") or {}

    run = (
        db.query(WorkflowRun)
        .filter(
            WorkflowRun.repository_id == repo.id,
            WorkflowRun.github_run_id == gh_run_id,
            WorkflowRun.attempt == attempt,
        )
        .first()
    )
    if not run:
        run = WorkflowRun(
            organization_id=org_id,
            repository_id=repo.id,
            github_run_id=gh_run_id,
            workflow_name=workflow_name,
            run_number=int(wr.get("run_number") or 1),
            attempt=attempt,
            event=wr.get("event") or "push",
            status=status,
            conclusion=conclusion,
            branch=wr.get("head_branch") or repo.default_branch,
            commit_sha=commit_sha,
            commit_message=head_commit.get("message"),
            actor_login=(wr.get("actor") or {}).get("login"),
            html_url=wr.get("html_url"),
            started_at=_parse_dt(wr.get("run_started_at") or wr.get("created_at")),
            completed_at=_parse_dt(wr.get("updated_at")) if status == "completed" else None,
            previous_successful_run_id=_find_previous_successful_run(
                db, repo.id, workflow_name
            ),
        )
        db.add(run)
        db.flush()
    else:
        run.status = status
        run.conclusion = conclusion
        if status == "completed":
            run.completed_at = _parse_dt(wr.get("updated_at")) or datetime.now(timezone.utc)

    if status == "completed" and conclusion == "success":
        _mark_prior_failures_rerun_succeeded(db, repo.id, commit_sha, workflow_name)
        return {"status": "processed", "run_id": run.id, "conclusion": "success"}

    jobs_processed = 0
    if status == "completed" and conclusion in {"failure", "timed_out", "cancelled"}:
        # Fetch jobs from GitHub if live credentials & installation exist
        settings = get_settings()
        client = github_client or GitHubAppClient()
        if inst_record and (settings.has_github_credentials or github_client is not None):
            try:
                token = client.get_installation_token(inst_record)
                gh_jobs = client.list_run_jobs(token, repo.full_name, gh_run_id)
                for gh_job in gh_jobs:
                    job = _upsert_job_from_dict(db, org_id, run, gh_job)
                    if job.conclusion in {"failure", "timed_out"}:
                        log_res = client.fetch_job_logs(token, repo.full_name, int(gh_job["id"]))
                        _apply_log_result(job, log_res)
                        _process_failed_job_intelligence(db, job, run, repo)
                    jobs_processed += 1
            except (GitHubAuthError, GitHubClientError) as exc:
                logger.warning("GitHub job/log fetch degraded for run %s: %s", gh_run_id, exc)
                # Ensure metadata failure record still exists if no jobs were saved
                raise

    return {
        "status": "processed",
        "run_id": run.id,
        "conclusion": conclusion,
        "jobs_processed": jobs_processed,
    }


def _handle_workflow_job_event(
    db: Session,
    org_id: str,
    repo: Repository,
    inst_record: GitHubInstallation | None,
    payload: dict[str, Any],
    github_client: GitHubAppClient | None,
) -> dict[str, Any]:
    wj = payload.get("workflow_job") or {}
    gh_run_id = int(wj["run_id"])
    attempt = int(wj.get("run_attempt") or 1)
    workflow_name = wj.get("workflow_name") or "CI Workflow"

    run = (
        db.query(WorkflowRun)
        .filter(
            WorkflowRun.repository_id == repo.id,
            WorkflowRun.github_run_id == gh_run_id,
            WorkflowRun.attempt == attempt,
        )
        .first()
    )
    if not run:
        run = WorkflowRun(
            organization_id=org_id,
            repository_id=repo.id,
            github_run_id=gh_run_id,
            workflow_name=workflow_name,
            run_number=int(wj.get("run_number") or 1),
            attempt=attempt,
            event="workflow_job",
            status=wj.get("status") or "completed",
            conclusion=wj.get("conclusion"),
            branch=wj.get("head_branch") or repo.default_branch,
            commit_sha=wj.get("head_sha") or "0000000",
            html_url=wj.get("html_url"),
            started_at=_parse_dt(wj.get("started_at")),
            completed_at=_parse_dt(wj.get("completed_at")),
            previous_successful_run_id=_find_previous_successful_run(
                db, repo.id, workflow_name
            ),
        )
        db.add(run)
        db.flush()

    job = _upsert_job_from_dict(db, org_id, run, wj)

    if job.status == "completed" and job.conclusion in {"failure", "timed_out"}:
        settings = get_settings()
        client = github_client or GitHubAppClient()
        if payload.get("_inline_sample_log"):
            _apply_log_result(
                job,
                FetchedLogResult(
                    status="fetched",
                    text=str(payload["_inline_sample_log"]),
                    truncated=False,
                ),
            )
        elif inst_record and (settings.has_github_credentials or github_client is not None):
            token = client.get_installation_token(inst_record)
            log_res = client.fetch_job_logs(token, repo.full_name, int(wj["id"]))
            _apply_log_result(job, log_res)
        else:
            job.log_fetch_status = "unavailable"

        _process_failed_job_intelligence(db, job, run, repo)

    return {"status": "processed", "run_id": run.id, "job_id": job.id}


def _upsert_job_from_dict(
    db: Session, org_id: str, run: WorkflowRun, wj: dict[str, Any]
) -> WorkflowJob:
    gh_job_id = int(wj["id"])
    job = (
        db.query(WorkflowJob)
        .filter(
            WorkflowJob.workflow_run_id == run.id,
            WorkflowJob.github_job_id == gh_job_id,
        )
        .first()
    )
    steps = [
        {
            "name": s.get("name", ""),
            "status": s.get("status", "completed"),
            "conclusion": s.get("conclusion"),
            "number": s.get("number", idx),
        }
        for idx, s in enumerate(wj.get("steps") or [], start=1)
    ]
    if not job:
        job = WorkflowJob(
            organization_id=org_id,
            workflow_run_id=run.id,
            github_job_id=gh_job_id,
            name=wj.get("name") or f"job-{gh_job_id}",
            status=wj.get("status") or "completed",
            conclusion=wj.get("conclusion"),
            runner_name=wj.get("runner_name"),
            steps_json=steps,
            started_at=_parse_dt(wj.get("started_at")),
            completed_at=_parse_dt(wj.get("completed_at")),
        )
        db.add(job)
        db.flush()
    else:
        job.status = wj.get("status") or job.status
        job.conclusion = wj.get("conclusion") or job.conclusion
        job.steps_json = steps or job.steps_json
        job.completed_at = _parse_dt(wj.get("completed_at")) or job.completed_at
    return job


def _apply_log_result(job: WorkflowJob, log_res: FetchedLogResult) -> None:
    job.log_fetch_status = log_res.status
    job.log_truncated = log_res.truncated
    if log_res.text:
        job.raw_log_text = log_res.text
        job.redacted_log_text = log_res.text
