"""Repository health and activity endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context
from app.core.database import get_db
from app.models import ErrorFingerprint, FailureEvent, Repository, WorkflowJob, WorkflowRun
from app.schemas.dashboard import FailureSummarySchema
from app.schemas.failure import WorkflowRunHistoryItem
from app.schemas.repository import RepositorySummaryResponse
from app.services.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/repositories", tags=["repositories"])


def _build_repo_summary(db: Session, repo: Repository) -> RepositorySummaryResponse:
    runs = (
        db.query(WorkflowRun)
        .filter(WorkflowRun.repository_id == repo.id)
        .order_by(WorkflowRun.created_at.desc())
        .all()
    )
    total = len(runs)
    failed = sum(1 for r in runs if r.conclusion in {"failure", "timed_out"})
    succeeded = sum(1 for r in runs if r.conclusion == "success")
    success_rate = round((succeeded / total) * 100.0, 1) if total else 0.0
    latest = runs[0] if runs else None
    return RepositorySummaryResponse(
        id=repo.id,
        github_repo_id=repo.github_repo_id,
        full_name=repo.full_name,
        default_branch=repo.default_branch,
        is_active=repo.is_active,
        is_mock=repo.is_mock,
        total_runs=total,
        failed_runs=failed,
        success_rate=success_rate,
        last_run_at=latest.completed_at or latest.created_at if latest else None,
        last_conclusion=latest.conclusion if latest else None,
    )


@router.get("", response_model=list[RepositorySummaryResponse])
def list_repositories(
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[RepositorySummaryResponse]:
    repos = (
        db.query(Repository)
        .filter(Repository.organization_id == ctx.organization.id)
        .order_by(Repository.full_name.asc())
        .all()
    )
    return [_build_repo_summary(db, repo) for repo in repos]


@router.get("/{repo_id}")
def get_repository_detail(
    repo_id: str,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> dict:
    repo = (
        db.query(Repository)
        .filter(
            Repository.id == repo_id,
            Repository.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not repo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    summary = _build_repo_summary(db, repo)
    runs = (
        db.query(WorkflowRun)
        .filter(
            WorkflowRun.repository_id == repo.id,
            WorkflowRun.organization_id == ctx.organization.id,
        )
        .order_by(WorkflowRun.created_at.desc())
        .limit(25)
        .all()
    )

    run_items: list[WorkflowRunHistoryItem] = []
    for run in runs:
        fe = (
            db.query(FailureEvent)
            .filter(FailureEvent.workflow_run_id == run.id)
            .first()
        )
        fp = (
            db.query(ErrorFingerprint).filter(ErrorFingerprint.id == fe.fingerprint_id).first()
            if fe
            else None
        )
        run_items.append(
            WorkflowRunHistoryItem(
                id=run.id,
                repository_id=repo.id,
                repository_name=repo.full_name,
                github_run_id=run.github_run_id,
                workflow_name=run.workflow_name,
                run_number=run.run_number,
                attempt=run.attempt,
                event=run.event,
                status=run.status,
                conclusion=run.conclusion,
                branch=run.branch,
                commit_sha=run.commit_sha,
                commit_message=run.commit_message,
                actor_login=run.actor_login,
                started_at=run.started_at,
                completed_at=run.completed_at,
                created_at=run.created_at,
                failure_id=fe.id if fe else None,
                failure_category=fe.category if fe else None,
                failure_category_label=CATEGORY_LABELS.get(fe.category, fe.category) if fe else None,
                fingerprint_hash=fp.fingerprint_hash if fp else None,
            )
        )

    failure_rows = (
        db.query(FailureEvent, WorkflowRun, WorkflowJob, ErrorFingerprint)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .join(ErrorFingerprint, ErrorFingerprint.id == FailureEvent.fingerprint_id)
        .filter(
            FailureEvent.repository_id == repo.id,
            FailureEvent.organization_id == ctx.organization.id,
        )
        .order_by(FailureEvent.created_at.desc())
        .limit(20)
        .all()
    )
    failures = [
        FailureSummarySchema(
            id=fe.id,
            repository_id=repo.id,
            repository_name=repo.full_name,
            workflow_name=run.workflow_name,
            job_name=job.name,
            branch=run.branch,
            commit_sha=run.commit_sha,
            commit_message=run.commit_message,
            category=fe.category,
            category_label=CATEGORY_LABELS.get(fe.category, fe.category),
            classification_confidence=fe.classification_confidence,
            error_summary=fe.error_summary,
            fingerprint_id=fp.id,
            fingerprint_hash=fp.fingerprint_hash,
            occurrence_count=fp.occurrence_count,
            rerun_succeeded=fe.rerun_succeeded,
            created_at=fe.created_at,
        )
        for fe, run, job, fp in failure_rows
    ]

    return {
        "repository": summary,
        "recent_runs": run_items,
        "recent_failures": failures,
    }
