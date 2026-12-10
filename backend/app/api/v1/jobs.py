"""Background processing job inspection and safe retry endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context, record_audit_log, require_admin_role
from app.core.database import get_db
from app.models import ProcessingJob
from app.schemas.webhook import ProcessingJobResponse
from app.workers.tasks import dispatch_webhook_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[ProcessingJobResponse])
def list_processing_jobs(
    status_filter: str | None = None,
    limit: int = 50,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[ProcessingJobResponse]:
    q = db.query(ProcessingJob).filter(ProcessingJob.organization_id == ctx.organization.id)
    if status_filter:
        q = q.filter(ProcessingJob.status == status_filter)
    rows = q.order_by(ProcessingJob.created_at.desc()).limit(min(limit, 200)).all()
    return [
        ProcessingJobResponse(
            id=r.id,
            task_name=r.task_name,
            celery_task_id=r.celery_task_id,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            status=r.status,
            attempts=r.attempts,
            last_error=r.last_error,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.post("/{job_id}/retry", response_model=ProcessingJobResponse)
def retry_processing_job(
    job_id: str,
    request: Request,
    ctx: OrgContext = Depends(require_admin_role),
    db: Session = Depends(get_db),
) -> ProcessingJobResponse:
    job = (
        db.query(ProcessingJob)
        .filter(
            ProcessingJob.id == job_id,
            ProcessingJob.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found")

    if job.entity_type != "webhook_event":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only webhook_event jobs can be retried from this endpoint",
        )

    job.status = "queued"
    job.last_error = None
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="processing_job.retried",
        resource_type="processing_job",
        resource_id=job.id,
        user_id=ctx.user.id,
        request=request,
    )
    db.commit()

    dispatch_webhook_job(db, job.entity_id, job)
    db.refresh(job)
    return ProcessingJobResponse(
        id=job.id,
        task_name=job.task_name,
        celery_task_id=job.celery_task_id,
        entity_type=job.entity_type,
        entity_id=job.entity_id,
        status=job.status,
        attempts=job.attempts,
        last_error=job.last_error,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )
