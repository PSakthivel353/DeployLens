"""Workflow run history search, filtering, and failure comparison endpoints."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context
from app.core.database import get_db
from app.models import ErrorFingerprint, FailureEvent, Repository, WorkflowRun
from app.schemas.failure import WorkflowRunHistoryItem
from app.services.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=list[WorkflowRunHistoryItem])
def list_workflow_runs(
    search: str | None = None,
    repository_id: str | None = None,
    branch: str | None = None,
    conclusion: str | None = None,
    category: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[WorkflowRunHistoryItem]:
    q = (
        db.query(WorkflowRun, Repository)
        .join(Repository, Repository.id == WorkflowRun.repository_id)
        .filter(WorkflowRun.organization_id == ctx.organization.id)
    )
    if repository_id:
        q = q.filter(WorkflowRun.repository_id == repository_id)
    if branch:
        q = q.filter(WorkflowRun.branch.ilike(f"%{branch}%"))
    if conclusion:
        q = q.filter(WorkflowRun.conclusion == conclusion)
    if date_from:
        try:
            dt_from = datetime.fromisoformat(date_from)
            q = q.filter(WorkflowRun.created_at >= dt_from)
        except ValueError:
            pass
    if date_to:
        try:
            dt_to = datetime.fromisoformat(date_to)
            q = q.filter(WorkflowRun.created_at <= dt_to)
        except ValueError:
            pass
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                WorkflowRun.workflow_name.ilike(term),
                WorkflowRun.commit_message.ilike(term),
                WorkflowRun.commit_sha.ilike(term),
                WorkflowRun.branch.ilike(term),
                Repository.full_name.ilike(term),
            )
        )

    rows = q.order_by(WorkflowRun.created_at.desc()).limit(limit).all()

    results: list[WorkflowRunHistoryItem] = []
    for run, repo in rows:
        fe = (
            db.query(FailureEvent)
            .filter(FailureEvent.workflow_run_id == run.id)
            .first()
        )
        if category and (not fe or fe.category != category):
            continue
        fp = (
            db.query(ErrorFingerprint).filter(ErrorFingerprint.id == fe.fingerprint_id).first()
            if fe
            else None
        )
        results.append(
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

    return results
