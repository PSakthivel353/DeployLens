"""Log parsing, ANSI stripping, and bounded error context extraction."""

import re
from dataclasses import dataclass

ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


@dataclass
class LogLine:
    line_number: int
    text: str


def strip_ansi(text: str) -> str:
    """Remove terminal ANSI color/cursor escape sequences."""
    return ANSI_ESCAPE_RE.sub("", text)


def parse_log_lines(raw_text: str) -> list[LogLine]:
    """Normalize line endings, strip ANSI codes, and return 1-indexed lines."""
    if not raw_text:
        return []
    cleaned = strip_ansi(raw_text).replace("\r\n", "\n").replace("\r", "\n")
    return [
        LogLine(line_number=idx, text=line)
        for idx, line in enumerate(cleaned.split("\n"), start=1)
    ]


def extract_relevant_excerpt(
    lines: list[LogLine],
    evidence_line_numbers: list[int],
    max_chars: int = 12000,
    context_radius: int = 4,
) -> str:
    """
    Build a bounded, line-numbered log excerpt prioritizing lines around
    matched failure evidence plus the tail of the log.
    """
    if not lines:
        return ""

    selected_indices: set[int] = set()
    total = len(lines)
    for ln in evidence_line_numbers:
        idx = ln - 1
        for offset in range(max(0, idx - context_radius), min(total, idx + context_radius + 1)):
            selected_indices.add(offset)

    # Always include the final 25 lines for exit status context
    for offset in range(max(0, total - 25), total):
        selected_indices.add(offset)

    ordered = sorted(selected_indices)
    chunks: list[str] = []
    prev_idx: int | None = None
    char_count = 0
    for idx in ordered:
        if prev_idx is not None and idx > prev_idx + 1:
            sep = "... [truncated intermediate lines] ..."
            if char_count + len(sep) + 1 <= max_chars:
                chunks.append(sep)
                char_count += len(sep) + 1
        entry = f"L{lines[idx].line_number}: {lines[idx].text}"
        if char_count + len(entry) + 1 > max_chars:
            break
        chunks.append(entry)
        char_count += len(entry) + 1
        prev_idx = idx

    return "\n".join(chunks)
