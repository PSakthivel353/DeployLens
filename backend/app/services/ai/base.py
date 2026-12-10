"""Abstract LLM provider contract and strict investigation output schema."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field


class InvestigationEvidenceItem(BaseModel):
    line_number: int = Field(ge=0)
    excerpt: str = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=300)


class InvestigationOutput(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)
    most_likely_cause: str = Field(min_length=1, max_length=1500)
    confirmed_facts: list[str] = Field(default_factory=list)
    hypotheses: list[str] = Field(default_factory=list)
    supporting_evidence: list[InvestigationEvidenceItem] = Field(default_factory=list)
    historical_context: list[str] = Field(default_factory=list)
    recent_changes: list[str] = Field(default_factory=list)
    recommended_steps: list[str] = Field(default_factory=list)
    alternative_causes: list[str] = Field(default_factory=list)
    confidence_level: Literal["low", "medium", "high"] = "low"
    insufficient_evidence: bool = False


@dataclass
class LLMResponse:
    raw_text: str
    provider_name: str
    model_name: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


SYSTEM_PROMPT = """You are DeployLens, a senior DevOps & CI/CD failure investigator.
Analyze ONLY the provided redacted CI/CD log excerpt, deterministic classification, historical occurrences, and commit context.

CRITICAL RULES:
1. Distinguish CONFIRMED FACTS (directly observed in log lines or run metadata) from HYPOTHESES (inferred explanations).
2. NEVER claim a commit caused a failure solely because it appeared before the failure. Temporal proximity is correlation, not causation.
3. NEVER invent log lines, line numbers, code diffs, or historical incidents not present in the input.
4. If the log excerpt lacks enough diagnostic detail, set "insufficient_evidence": true, set "confidence_level": "low", and state explicitly what information is missing.
5. Respond ONLY with valid JSON matching this schema:
{
  "summary": "string",
  "most_likely_cause": "string",
  "confirmed_facts": ["string"],
  "hypotheses": ["string"],
  "supporting_evidence": [{"line_number": 1, "excerpt": "exact quote from log", "note": "why relevant"}],
  "historical_context": ["string"],
  "recent_changes": ["string"],
  "recommended_steps": ["string"],
  "alternative_causes": ["string"],
  "confidence_level": "low" | "medium" | "high",
  "insufficient_evidence": true | false
}"""


class LLMProviderError(Exception):
    """Raised when an external LLM provider fails, times out, or returns an invalid response."""


class LLMProvider(ABC):
    provider_name: str
    model_name: str

    @abstractmethod
    def generate(self, context_payload: dict) -> LLMResponse:
        """Generate a JSON investigation response from structured failure context."""
