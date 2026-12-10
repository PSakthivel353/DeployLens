"""End-to-end failure intelligence pipeline for a failed workflow job."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models import (
    ErrorFingerprint,
    FailureEvent,
    Organization,
    Repository,
    WorkflowJob,
    WorkflowRun,
)
from app.services.classifier import FailureClassifier
from app.services.fingerprinter import ErrorFingerprinter, token_similarity
from app.services.log_processor import parse_log_lines
from app.services.redactor import RedactorService

logger = get_logger(__name__)

_redactor = RedactorService()
_classifier = FailureClassifier()
_fingerprinter = ErrorFingerprinter()

SIMILARITY_MATCH_THRESHOLD = 0.85


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _find_or_create_fingerprint(
    db: Session,
    *,
    organization_id: str,
    repository_id: str,
    category: str,
    fp_hash: str,
    normalized_signature: str,
    sample_message: str,
    occurred_at: datetime,
) -> ErrorFingerprint:
    occurred_at = _as_utc(occurred_at)
    existing = (
        db.query(ErrorFingerprint)
        .filter(
            ErrorFingerprint.organization_id == organization_id,
            ErrorFingerprint.fingerprint_hash == fp_hash,
        )
        .first()
    )
    if existing:
        existing.occurrence_count += 1
        existing.last_seen_at = max(_as_utc(existing.last_seen_at), occurred_at)
        # Recompute affected repositories count
        repo_ids = {
            r[0]
            for r in db.query(FailureEvent.repository_id)
            .filter(FailureEvent.fingerprint_id == existing.id)
            .all()
        }
        repo_ids.add(repository_id)
        existing.affected_repos_count = len(repo_ids)
        return existing

    # Explainable similarity check within same org & category to catch minor phrasing drift
    same_cat_fps = (
        db.query(ErrorFingerprint)
        .filter(
            ErrorFingerprint.organization_id == organization_id,
            ErrorFingerprint.category == category,
        )
        .all()
    )
    for candidate in same_cat_fps:
        if token_similarity(candidate.normalized_signature, normalized_signature) >= SIMILARITY_MATCH_THRESHOLD:
            candidate.occurrence_count += 1
            candidate.last_seen_at = max(_as_utc(candidate.last_seen_at), occurred_at)
            repo_ids = {
                r[0]
                for r in db.query(FailureEvent.repository_id)
                .filter(FailureEvent.fingerprint_id == candidate.id)
                .all()
            }
            repo_ids.add(repository_id)
            candidate.affected_repos_count = len(repo_ids)
            return candidate

    fp = ErrorFingerprint(
        organization_id=organization_id,
        fingerprint_hash=fp_hash,
        category=category,
        normalized_signature=normalized_signature,
        sample_message=sample_message,
        occurrence_count=1,
        first_seen_at=occurred_at,
        last_seen_at=occurred_at,
        affected_repos_count=1,
    )
    db.add(fp)
    db.flush()
    return fp


def process_failed_job(
    db: Session,
    *,
    job: WorkflowJob,
    run: WorkflowRun,
    repo: Repository,
    run_ai: bool = True,
) -> FailureEvent:
    """Redact logs, classify failure, compute fingerprint, and optionally invoke AI investigation."""
    existing_event = (
        db.query(FailureEvent).filter(FailureEvent.workflow_job_id == job.id).first()
    )
    if existing_event:
        return existing_event

    raw_text = job.raw_log_text or ""
    redaction = _redactor.redact(raw_text)
    job.redacted_log_text = redaction.redacted_text
    job.redaction_count = redaction.redaction_count

    lines = parse_log_lines(redaction.redacted_text)
    classification = _classifier.classify(lines, job_name=job.name)
    fp_res = _fingerprinter.generate(
        category=classification.category,
        evidence_lines=classification.evidence_lines,
        lines=lines,
    )

    occurred_at = run.completed_at or run.created_at or datetime.now(timezone.utc)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=timezone.utc)

    fp = _find_or_create_fingerprint(
        db,
        organization_id=run.organization_id,
        repository_id=repo.id,
        category=classification.category,
        fp_hash=fp_res.fingerprint_hash,
        normalized_signature=fp_res.normalized_signature,
        sample_message=fp_res.sample_message,
        occurred_at=occurred_at,
    )

    failure_event = FailureEvent(
        organization_id=run.organization_id,
        repository_id=repo.id,
        workflow_run_id=run.id,
        workflow_job_id=job.id,
        fingerprint_id=fp.id,
        category=classification.category,
        classification_confidence=classification.confidence,
        matched_rule=classification.matched_rule,
        error_summary=classification.error_summary,
        evidence_lines_json=classification.evidence_lines,
        created_at=occurred_at,
    )
    db.add(failure_event)
    db.flush()

    if run_ai:
        org = db.query(Organization).filter(Organization.id == run.organization_id).first()
        if org and org.ai_enabled:
            try:
                from app.services.ai.investigator import generate_and_store_investigation

                generate_and_store_investigation(db, failure_event=failure_event)
            except ImportError:
                pass
            except Exception as exc:
                logger.warning("AI investigation degraded gracefully for failure %s: %s", failure_event.id, exc)

    return failure_event
