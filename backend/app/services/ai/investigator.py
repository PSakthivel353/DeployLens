"""Investigation orchestration, prompt construction, evidence validation, and graceful degradation."""

import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models import (
    ErrorFingerprint,
    FailureEvent,
    Investigation,
    Organization,
    Repository,
    WorkflowJob,
    WorkflowRun,
)
from app.services.ai.anthropic_provider import AnthropicProvider
from app.services.ai.base import InvestigationOutput, LLMProvider, LLMProviderError
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.mock_provider import MockEvidenceProvider
from app.services.ai.openai_provider import OpenAIProvider
from app.services.classifier import CATEGORY_LABELS
from app.services.log_processor import LogLine, extract_relevant_excerpt, parse_log_lines
from app.services.redactor import RedactorService

logger = get_logger(__name__)
_redactor = RedactorService()


def get_llm_provider(provider_name: str | None = None) -> LLMProvider | None:
    name = (provider_name or get_settings().llm_provider or "mock").lower().strip()
    if name == "disabled":
        return None
    if name == "openai":
        return OpenAIProvider()
    if name == "anthropic":
        return AnthropicProvider()
    if name == "gemini":
        return GeminiProvider()
    return MockEvidenceProvider()


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def validate_and_ground_investigation(
    raw_text: str,
    log_lines: list[LogLine],
) -> InvestigationOutput:
    """
    Parse LLM JSON against strict schema and verify that any cited log line
    numbers/excerpts actually exist in the redacted log payload.
    """
    try:
        parsed_dict = _extract_json_object(raw_text)
        output = InvestigationOutput.model_validate(parsed_dict)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise LLMProviderError(f"AI response failed schema validation: {exc}") from exc

    line_map = {l.line_number: l.text for l in log_lines}
    verified_evidence = []
    dropped_unverified = False

    for item in output.supporting_evidence:
        actual = line_map.get(item.line_number)
        if actual is not None and (
            item.excerpt.strip()[:40].lower() in actual.lower()
            or actual.strip()[:40].lower() in item.excerpt.lower()
        ):
            verified_evidence.append(item)
        else:
            dropped_unverified = True

    output.supporting_evidence = verified_evidence
    if dropped_unverified and not verified_evidence:
        output.insufficient_evidence = True
        output.confidence_level = "low"
        output.hypotheses.append(
            "Note: Cited log references could not be verified verbatim against captured logs; confidence downgraded."
        )

    if not log_lines:
        output.insufficient_evidence = True
        output.confidence_level = "low"

    return output


def build_investigation_context(
    db: Session, failure_event: FailureEvent
) -> tuple[dict[str, Any], list[LogLine]]:
    """Gather redacted logs, classification metadata, historical fingerprint stats, and recent commits."""
    settings = get_settings()
    repo = db.query(Repository).filter(Repository.id == failure_event.repository_id).one()
    run = db.query(WorkflowRun).filter(WorkflowRun.id == failure_event.workflow_run_id).one()
    job = db.query(WorkflowJob).filter(WorkflowJob.id == failure_event.workflow_job_id).one()
    fp = db.query(ErrorFingerprint).filter(ErrorFingerprint.id == failure_event.fingerprint_id).one()

    # Defense in depth: re-redact before external LLM prompt assembly
    redacted_text = _redactor.redact(job.redacted_log_text or job.raw_log_text or "").redacted_text
    lines = parse_log_lines(redacted_text)
    evidence_line_nums = [
        int(e["line_number"])
        for e in (failure_event.evidence_lines_json or [])
        if e.get("line_number")
    ]
    excerpt = extract_relevant_excerpt(
        lines, evidence_line_nums, max_chars=settings.llm_max_log_chars
    )

    # Collect recent runs/commits since last successful run (correlation only, not causation)
    recent_runs_q = db.query(WorkflowRun).filter(
        WorkflowRun.repository_id == repo.id,
        WorkflowRun.organization_id == failure_event.organization_id,
        WorkflowRun.created_at <= run.created_at,
    )
    if run.previous_successful_run_id:
        prev_ok = (
            db.query(WorkflowRun)
            .filter(WorkflowRun.id == run.previous_successful_run_id)
            .first()
        )
        if prev_ok:
            recent_runs_q = recent_runs_q.filter(WorkflowRun.created_at > prev_ok.created_at)

    recent_runs = (
        recent_runs_q.order_by(WorkflowRun.created_at.desc()).limit(5).all()
    )
    recent_commits = [
        {
            "sha": r.commit_sha,
            "branch": r.branch,
            "message": r.commit_message,
            "run_number": r.run_number,
        }
        for r in recent_runs
    ]

    context = {
        "repository_name": repo.full_name,
        "workflow_name": run.workflow_name,
        "job_name": job.name,
        "branch": run.branch,
        "commit_sha": run.commit_sha,
        "category": failure_event.category,
        "category_label": CATEGORY_LABELS.get(failure_event.category, failure_event.category),
        "error_summary": failure_event.error_summary,
        "evidence_lines": failure_event.evidence_lines_json or [],
        "redacted_log_excerpt": excerpt,
        "historical_occurrences": {
            "fingerprint_hash": fp.fingerprint_hash,
            "occurrence_count": fp.occurrence_count,
            "affected_repos_count": fp.affected_repos_count,
            "first_seen_at": fp.first_seen_at.isoformat() if fp.first_seen_at else None,
            "last_seen_at": fp.last_seen_at.isoformat() if fp.last_seen_at else None,
        },
        "recent_commits": recent_commits,
    }
    return context, lines


def generate_and_store_investigation(
    db: Session,
    *,
    failure_event: FailureEvent,
    provider_override: LLMProvider | None = None,
) -> Investigation:
    """Run AI investigation with strict validation and graceful degradation on failure."""
    org = db.query(Organization).filter(Organization.id == failure_event.organization_id).one()
    provider = provider_override or get_llm_provider()

    if not org.ai_enabled or provider is None:
        inv = Investigation(
            organization_id=failure_event.organization_id,
            failure_event_id=failure_event.id,
            provider_name="disabled" if not org.ai_enabled else "none",
            model_name="none",
            status="disabled",
            summary="AI investigation is disabled for this organization or server.",
            most_likely_cause="Enable AI Investigation in Organization Settings to generate AI diagnostics.",
            confidence_level="low",
            insufficient_evidence=True,
        )
        db.add(inv)
        db.flush()
        return inv

    context, lines = build_investigation_context(db, failure_event)

    try:
        llm_resp = provider.generate(context)
        validated = validate_and_ground_investigation(llm_resp.raw_text, lines)
        inv = Investigation(
            organization_id=failure_event.organization_id,
            failure_event_id=failure_event.id,
            provider_name=llm_resp.provider_name,
            model_name=llm_resp.model_name,
            status="completed",
            summary=validated.summary,
            most_likely_cause=validated.most_likely_cause,
            confirmed_facts_json=validated.confirmed_facts,
            hypotheses_json=validated.hypotheses,
            supporting_evidence_json=[e.model_dump() for e in validated.supporting_evidence],
            historical_context_json=validated.historical_context,
            recent_changes_json=validated.recent_changes,
            recommended_steps_json=validated.recommended_steps,
            alternative_causes_json=validated.alternative_causes,
            confidence_level=validated.confidence_level,
            insufficient_evidence=validated.insufficient_evidence,
            prompt_tokens=llm_resp.prompt_tokens,
            completion_tokens=llm_resp.completion_tokens,
        )
    except Exception as exc:
        logger.warning("AI investigation failed for failure_event=%s: %s", failure_event.id, exc)
        inv = Investigation(
            organization_id=failure_event.organization_id,
            failure_event_id=failure_event.id,
            provider_name=provider.provider_name,
            model_name=provider.model_name,
            status="failed",
            summary="AI investigation could not be generated at this time.",
            most_likely_cause="Review the deterministic classification and original logs below; you can retry AI analysis.",
            confidence_level="low",
            insufficient_evidence=True,
            error_message=str(exc)[:500],
        )

    db.add(inv)
    db.flush()
    return inv
