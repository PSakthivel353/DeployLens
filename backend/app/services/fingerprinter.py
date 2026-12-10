"""Log normalization and stable error fingerprinting for recurring incident grouping."""

import hashlib
import re
from dataclasses import dataclass

from app.services.log_processor import LogLine

# Normalization patterns applied in order to strip variable runtime noise
_NORMALIZERS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), ""),
    (re.compile(r"##\[(?:error|warning|group|endgroup|debug)\]"), ""),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"/home/runner/work/[^/\s]+/[^/\s]+"), "<WORKSPACE>"),
    (re.compile(r"/tmp/[^\s:]+"), "<TMP_PATH>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<IP_ADDR>"),
    (re.compile(r"0x[0-9a-fA-F]{4,}"), "<HEX_ADDR>"),
    (re.compile(r"\b[0-9a-f]{12,40}\b"), "<HASH>"),
    (re.compile(r"([a-z0-9-]+)-[0-9a-f]{6,10}-[a-z0-9]{5}\b"), r"\1-<POD>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s|MB|KB|GB)\b", re.IGNORECASE), "<METRIC>"),
    (re.compile(r"\bline \d+\b", re.IGNORECASE), "line <N>"),
    (re.compile(r":\d+:\d+"), ":<L>:<C>"),
    (re.compile(r"\s+"), " "),
)


def normalize_log_line(line: str) -> str:
    """Strip timestamps, IDs, ephemeral paths, IPs, and memory addresses."""
    current = line.strip()
    for pattern, repl in _NORMALIZERS:
        current = pattern.sub(repl, current)
    return current.strip()


def token_similarity(sig_a: str, sig_b: str) -> float:
    """Compute explainable Jaccard token similarity in [0.0, 1.0]."""
    tokens_a = set(re.findall(r"[a-z0-9_<>-]+", sig_a.lower()))
    tokens_b = set(re.findall(r"[a-z0-9_<>-]+", sig_b.lower()))
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


@dataclass
class FingerprintResult:
    fingerprint_hash: str
    normalized_signature: str
    sample_message: str


class ErrorFingerprinter:
    """Generates stable error fingerprints while avoiding over-merging distinct failures."""

    def generate(
        self,
        *,
        category: str,
        evidence_lines: list[dict],
        lines: list[LogLine],
    ) -> FingerprintResult:
        raw_candidates = [e["text"] for e in evidence_lines if e.get("text")]
        if not raw_candidates and lines:
            raw_candidates = [l.text for l in lines[-3:] if l.text.strip()]

        # Prefer diagnostic lines over generic runner exit-code wrapper if others exist
        rich_candidates = [
            c for c in raw_candidates if "Process completed with exit code" not in c
        ]
        selected = (rich_candidates or raw_candidates)[:3]

        normalized_parts = [normalize_log_line(part) for part in selected]
        normalized_parts = [p for p in normalized_parts if p]

        normalized_signature = " | ".join(normalized_parts) if normalized_parts else f"{category}:no_signature"
        sample_message = selected[0][:400] if selected else "No error message captured"

        digest_input = f"{category}::{normalized_signature}".encode("utf-8")
        fingerprint_hash = hashlib.sha256(digest_input).hexdigest()

        return FingerprintResult(
            fingerprint_hash=fingerprint_hash,
            normalized_signature=normalized_signature[:1000],
            sample_message=sample_message,
        )
