"""Dashboard overview analytics endpoints."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context
from app.core.config import get_settings
from app.core.database import get_db
from app.models import ErrorFingerprint, FailureEvent, Repository, WorkflowJob, WorkflowRun
from app.schemas.dashboard import (
    CategoryCountSchema,
    DashboardOverviewResponse,
    FailureSummarySchema,
    FingerprintSummarySchema,
    TrendPointSchema,
)
from app.services.classifier import CATEGORY_LABELS

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _to_failure_summary(
    fe: FailureEvent, repo: Repository, run: WorkflowRun, job: WorkflowJob, fp: ErrorFingerprint
) -> FailureSummarySchema:
    return FailureSummarySchema(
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


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    days: int = 14,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> DashboardOverviewResponse:
    org_id = ctx.organization.id
    runs = db.query(WorkflowRun).filter(WorkflowRun.organization_id == org_id).all()

    total_runs = len(runs)
    successful_runs = sum(1 for r in runs if r.conclusion == "success")
    failed_runs = sum(1 for r in runs if r.conclusion in {"failure", "timed_out"})
    cancelled_runs = sum(1 for r in runs if r.conclusion == "cancelled")
    success_rate = round((successful_runs / total_runs) * 100.0, 1) if total_runs else 0.0

    # Recent failures
    recent_rows = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob, ErrorFingerprint)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .join(ErrorFingerprint, ErrorFingerprint.id == FailureEvent.fingerprint_id)
        .filter(FailureEvent.organization_id == org_id)
        .order_by(FailureEvent.created_at.desc())
        .limit(8)
        .all()
    )
    recent_failures = [
        _to_failure_summary(fe, repo, run, job, fp)
        for fe, repo, run, job, fp in recent_rows
    ]

    # Category counts
    all_failures = (
        db.query(FailureEvent.category)
        .filter(FailureEvent.organization_id == org_id)
        .all()
    )
    cat_map: dict[str, int] = defaultdict(int)
    for (cat,) in all_failures:
        cat_map[cat] += 1
    category_counts = [
        CategoryCountSchema(
            category=cat,
            label=CATEGORY_LABELS.get(cat, cat),
            count=count,
        )
        for cat, count in sorted(cat_map.items(), key=lambda item: item[1], reverse=True)
    ]

    # Top recurring fingerprints
    fp_rows = (
        db.query(ErrorFingerprint)
        .filter(ErrorFingerprint.organization_id == org_id)
        .order_by(ErrorFingerprint.occurrence_count.desc(), ErrorFingerprint.last_seen_at.desc())
        .limit(8)
        .all()
    )
    recurring_fingerprints = [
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
        for fp in fp_rows
    ]

    # Daily trend over last N days
    window_days = max(1, min(days, 30))
    today = datetime.now(timezone.utc).date()
    trend_buckets: dict[str, dict[str, int]] = {
        (today - timedelta(days=offset)).isoformat(): {"success": 0, "failure": 0}
        for offset in range(window_days - 1, -1, -1)
    }
    for r in runs:
        dt = r.completed_at or r.created_at
        if not dt:
            continue
        day_key = dt.date().isoformat()
        if day_key in trend_buckets:
            if r.conclusion == "success":
                trend_buckets[day_key]["success"] += 1
            elif r.conclusion in {"failure", "timed_out"}:
                trend_buckets[day_key]["failure"] += 1

    trends = [
        TrendPointSchema(date=d, success=vals["success"], failure=vals["failure"])
        for d, vals in trend_buckets.items()
    ]

    return DashboardOverviewResponse(
        total_runs=total_runs,
        successful_runs=successful_runs,
        failed_runs=failed_runs,
        cancelled_runs=cancelled_runs,
        success_rate=success_rate,
        mock_mode=get_settings().is_mock_mode,
        recent_failures=recent_failures,
        category_counts=category_counts,
        recurring_fingerprints=recurring_fingerprints,
        trends=trends,
    )
