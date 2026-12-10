"""Recurring error fingerprint endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context
from app.core.database import get_db
from app.models import ErrorFingerprint, FailureEvent, Repository, WorkflowJob, WorkflowRun
from app.schemas.dashboard import FailureSummarySchema, FingerprintSummarySchema
from app.schemas.failure import FingerprintDetailResponse
from app.services.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/fingerprints", tags=["fingerprints"])


@router.get("", response_model=list[FingerprintSummarySchema])
def list_fingerprints(
    category: str | None = None,
    limit: int = 50,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[FingerprintSummarySchema]:
    q = db.query(ErrorFingerprint).filter(
        ErrorFingerprint.organization_id == ctx.organization.id
    )
    if category:
        q = q.filter(ErrorFingerprint.category == category)
    rows = (
        q.order_by(
            ErrorFingerprint.occurrence_count.desc(),
            ErrorFingerprint.last_seen_at.desc(),
        )
        .limit(min(limit, 200))
        .all()
    )
    return [
        FingerprintSummarySchema(
            id=fp.id,
            fingerprint_hash=fp.fingerprint_hash,
            category=fp.category,
            category_label=CATEGORY_LABELS.get(fp.category, fp.category),
            normalized_signature=fp.normalized_signature,
            sample_message=fp.sample_message,
            occurrence_count=fp.occurrence_count,
            affected_repos_count=fp.affected_repos_count,
            first_seen_at=fp.first_seen_at,
            last_seen_at=fp.last_seen_at,
        )
        for fp in rows
    ]


@router.get("/{fingerprint_id}", response_model=FingerprintDetailResponse)
def get_fingerprint_detail(
    fingerprint_id: str,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> FingerprintDetailResponse:
    fp = (
        db.query(ErrorFingerprint)
        .filter(
            ErrorFingerprint.id == fingerprint_id,
            ErrorFingerprint.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not fp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Error fingerprint not found"
        )

    rows = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .filter(
            FailureEvent.fingerprint_id == fp.id,
            FailureEvent.organization_id == ctx.organization.id,
        )
        .order_by(FailureEvent.created_at.desc())
        .all()
    )
    repos_seen = sorted({repo.full_name for _, repo, _, _ in rows})
    occurrences = [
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
        for fe, repo, run, job in rows
    ]

    return FingerprintDetailResponse(
        fingerprint=FingerprintSummarySchema(
            id=fp.id,
            fingerprint_hash=fp.fingerprint_hash,
            category=fp.category,
            category_label=CATEGORY_LABELS.get(fp.category, fp.category),
            normalized_signature=fp.normalized_signature,
            sample_message=fp.sample_message,
            occurrence_count=fp.occurrence_count,
            affected_repos_count=fp.affected_repos_count,
            first_seen_at=fp.first_seen_at,
            last_seen_at=fp.last_seen_at,
        ),
        affected_repositories=repos_seen,
        occurrences=occurrences,
    )
