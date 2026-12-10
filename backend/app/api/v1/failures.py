"""Failure investigation detail, log access, and AI regeneration endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context, record_audit_log
from app.core.database import get_db
from app.core.rate_limit import rate_limit_dependency
from app.models import (
    ErrorFingerprint,
    FailureEvent,
    Investigation,
    Repository,
    WorkflowJob,
    WorkflowRun,
)
from app.schemas.dashboard import FailureSummarySchema, FingerprintSummarySchema
from app.schemas.failure import FailureDetailResponse, InvestigationResponse
from app.services.ai.investigator import generate_and_store_investigation
from app.services.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/failures", tags=["failures"])


def _to_investigation_response(inv: Investigation | None) -> InvestigationResponse | None:
    if not inv:
        return None
    return InvestigationResponse(
        id=inv.id,
        provider_name=inv.provider_name,
        model_name=inv.model_name,
        status=inv.status,
        summary=inv.summary,
        most_likely_cause=inv.most_likely_cause,
        confirmed_facts=inv.confirmed_facts_json or [],
        hypotheses=inv.hypotheses_json or [],
        supporting_evidence=inv.supporting_evidence_json or [],
        historical_context=inv.historical_context_json or [],
        recent_changes=inv.recent_changes_json or [],
        recommended_steps=inv.recommended_steps_json or [],
        alternative_causes=inv.alternative_causes_json or [],
        confidence_level=inv.confidence_level,
        insufficient_evidence=inv.insufficient_evidence,
        error_message=inv.error_message,
        created_at=inv.created_at,
    )


@router.get("", response_model=list[FailureSummarySchema])
def list_failures(
    category: str | None = None,
    repository_id: str | None = None,
    limit: int = 50,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[FailureSummarySchema]:
    q = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob, ErrorFingerprint)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .join(ErrorFingerprint, ErrorFingerprint.id == FailureEvent.fingerprint_id)
        .filter(FailureEvent.organization_id == ctx.organization.id)
    )
    if category:
        q = q.filter(FailureEvent.category == category)
    if repository_id:
        q = q.filter(FailureEvent.repository_id == repository_id)

    rows = q.order_by(FailureEvent.created_at.desc()).limit(min(limit, 200)).all()
    return [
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
        for fe, repo, run, job, fp in rows
    ]


@router.get("/{failure_id}", response_model=FailureDetailResponse)
def get_failure_detail(
    failure_id: str,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> FailureDetailResponse:
    row = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob, ErrorFingerprint)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .join(ErrorFingerprint, ErrorFingerprint.id == FailureEvent.fingerprint_id)
        .filter(
            FailureEvent.id == failure_id,
            FailureEvent.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Failure event not found")

    fe, repo, run, job, fp = row

    # Latest investigation
    inv = (
        db.query(Investigation)
        .filter(
            Investigation.failure_event_id == fe.id,
            Investigation.organization_id == ctx.organization.id,
        )
        .order_by(Investigation.created_at.desc())
        .first()
    )

    # Similar incidents sharing the same fingerprint
    similar_rows = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .filter(
            FailureEvent.fingerprint_id == fp.id,
            FailureEvent.organization_id == ctx.organization.id,
            FailureEvent.id != fe.id,
        )
        .order_by(FailureEvent.created_at.desc())
        .limit(10)
        .all()
    )
    similar_incidents = [
        FailureSummarySchema(
            id=s_fe.id,
            repository_id=s_repo.id,
            repository_name=s_repo.full_name,
            workflow_name=s_run.workflow_name,
            job_name=s_job.name,
            branch=s_run.branch,
            commit_sha=s_run.commit_sha,
            commit_message=s_run.commit_message,
            category=s_fe.category,
            category_label=CATEGORY_LABELS.get(s_fe.category, s_fe.category),
            classification_confidence=s_fe.classification_confidence,
            error_summary=s_fe.error_summary,
            fingerprint_id=fp.id,
            fingerprint_hash=fp.fingerprint_hash,
            occurrence_count=fp.occurrence_count,
            rerun_succeeded=s_fe.rerun_succeeded,
            created_at=s_fe.created_at,
        )
        for s_fe, s_repo, s_run, s_job in similar_rows
    ]

    return FailureDetailResponse(
        id=fe.id,
        repository_id=repo.id,
        repository_name=repo.full_name,
        workflow_run_id=run.id,
        workflow_name=run.workflow_name,
        run_number=run.run_number,
        attempt=run.attempt,
        branch=run.branch,
        commit_sha=run.commit_sha,
        commit_message=run.commit_message,
        actor_login=run.actor_login,
        html_url=run.html_url,
        job_id=job.id,
        job_name=job.name,
        runner_name=job.runner_name,
        steps=job.steps_json or [],
        category=fe.category,
        category_label=CATEGORY_LABELS.get(fe.category, fe.category),
        classification_confidence=fe.classification_confidence,
        matched_rule=fe.matched_rule,
        error_summary=fe.error_summary,
        evidence_lines=fe.evidence_lines_json or [],
        redacted_log_text=job.redacted_log_text or "",
        raw_log_available=bool(job.raw_log_text),
        redaction_count=job.redaction_count,
        log_truncated=job.log_truncated,
        log_fetch_status=job.log_fetch_status,
        rerun_succeeded=fe.rerun_succeeded,
        created_at=fe.created_at,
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
        similar_incidents=similar_incidents,
        investigation=_to_investigation_response(inv),
    )


@router.post(
    "/{failure_id}/investigate",
    response_model=InvestigationResponse,
    dependencies=[Depends(rate_limit_dependency("ai_regenerate", limit=15))],
)
def regenerate_investigation(
    failure_id: str,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> InvestigationResponse:
    fe = (
        db.query(FailureEvent)
        .filter(
            FailureEvent.id == failure_id,
            FailureEvent.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not fe:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Failure event not found")

    if not ctx.organization.ai_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AI investigation is disabled in Organization Settings.",
        )

    inv = generate_and_store_investigation(db, failure_event=fe)
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="investigation.regenerated",
        resource_type="failure_event",
        resource_id=fe.id,
        user_id=ctx.user.id,
        details={"investigation_id": inv.id, "status": inv.status},
        request=request,
    )
    db.commit()
    db.refresh(inv)
    resp = _to_investigation_response(inv)
    assert resp is not None
    return resp
