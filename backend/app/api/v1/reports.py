"""Structured incident report creation, listing, and Markdown/PDF export endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import OrgContext, get_org_context, record_audit_log
from app.core.database import get_db
from app.models import (
    ErrorFingerprint,
    FailureEvent,
    IncidentReport,
    Investigation,
    Repository,
    WorkflowJob,
    WorkflowRun,
)
from app.schemas.report import CreateReportRequest, IncidentReportResponse
from app.services.classifier import CATEGORY_LABELS
from app.services.report_service import (
    build_incident_report_markdown,
    render_incident_report_pdf,
)

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("", response_model=list[IncidentReportResponse])
def list_reports(
    limit: int = 50,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> list[IncidentReportResponse]:
    rows = (
        db.query(IncidentReport)
        .filter(IncidentReport.organization_id == ctx.organization.id)
        .order_by(IncidentReport.created_at.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        IncidentReportResponse(
            id=r.id,
            failure_event_id=r.failure_event_id,
            investigation_id=r.investigation_id,
            title=r.title,
            report_markdown=r.report_markdown,
            metadata=r.metadata_json or {},
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("", response_model=IncidentReportResponse, status_code=status.HTTP_201_CREATED)
def create_incident_report(
    payload: CreateReportRequest,
    request: Request,
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> IncidentReportResponse:
    row = (
        db.query(FailureEvent, Repository, WorkflowRun, WorkflowJob, ErrorFingerprint)
        .join(Repository, Repository.id == FailureEvent.repository_id)
        .join(WorkflowRun, WorkflowRun.id == FailureEvent.workflow_run_id)
        .join(WorkflowJob, WorkflowJob.id == FailureEvent.workflow_job_id)
        .join(ErrorFingerprint, ErrorFingerprint.id == FailureEvent.fingerprint_id)
        .filter(
            FailureEvent.id == payload.failure_event_id,
            FailureEvent.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Failure event not found")

    fe, repo, run, job, fp = row
    inv = (
        db.query(Investigation)
        .filter(
            Investigation.failure_event_id == fe.id,
            Investigation.organization_id == ctx.organization.id,
        )
        .order_by(Investigation.created_at.desc())
        .first()
    )

    cat_label = CATEGORY_LABELS.get(fe.category, fe.category)
    title = (payload.title or "").strip() or f"[{repo.full_name}] {cat_label} in {run.workflow_name} (#{run.run_number})"
    markdown_body = build_incident_report_markdown(
        title=title,
        repo=repo,
        run=run,
        job=job,
        failure=fe,
        fingerprint=fp,
        investigation=inv,
    )

    report = IncidentReport(
        organization_id=ctx.organization.id,
        failure_event_id=fe.id,
        investigation_id=inv.id if inv else None,
        created_by_user_id=ctx.user.id,
        title=title,
        report_markdown=markdown_body,
        metadata_json={
            "repository": repo.full_name,
            "workflow": run.workflow_name,
            "job": job.name,
            "category": fe.category,
            "commit_sha": run.commit_sha,
            "rerun_succeeded": fe.rerun_succeeded,
        },
    )
    db.add(report)
    db.flush()
    record_audit_log(
        db,
        organization_id=ctx.organization.id,
        action="incident_report.created",
        resource_type="incident_report",
        resource_id=report.id,
        user_id=ctx.user.id,
        details={"failure_event_id": fe.id},
        request=request,
    )
    db.commit()
    db.refresh(report)

    return IncidentReportResponse(
        id=report.id,
        failure_event_id=report.failure_event_id,
        investigation_id=report.investigation_id,
        title=report.title,
        report_markdown=report.report_markdown,
        metadata=report.metadata_json,
        created_at=report.created_at,
    )


@router.get("/{report_id}/export")
def export_incident_report(
    report_id: str,
    format: str = Query(default="markdown", pattern="^(markdown|pdf)$"),
    ctx: OrgContext = Depends(get_org_context),
    db: Session = Depends(get_db),
) -> Response:
    report = (
        db.query(IncidentReport)
        .filter(
            IncidentReport.id == report_id,
            IncidentReport.organization_id == ctx.organization.id,
        )
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident report not found")

    safe_slug = f"deploylens-incident-{report.id[:8]}"
    if format == "pdf":
        pdf_bytes = render_incident_report_pdf(report.title, report.report_markdown)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.pdf"'},
        )

    return Response(
        content=report.report_markdown.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}.md"'},
    )
