"""Deterministic secret and credential redaction for CI/CD logs."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RedactionRule:
    name: str
    pattern: re.Pattern[str]
    replacement: str


REDACTION_RULES: tuple[RedactionRule, ...] = (
    RedactionRule(
        name="pem_private_key",
        pattern=re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.MULTILINE,
        ),
        replacement="[REDACTED_PRIVATE_KEY]",
    ),
    RedactionRule(
        name="github_token",
        pattern=re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
        replacement="[REDACTED_GITHUB_TOKEN]",
    ),
    RedactionRule(
        name="aws_access_key_id",
        pattern=re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        replacement="[REDACTED_AWS_KEY_ID]",
    ),
    RedactionRule(
        name="provider_api_key",
        pattern=re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{16,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|whsec_[A-Za-z0-9_-]{16,}|rk_live_[A-Za-z0-9]{16,})\b"),
        replacement="[REDACTED_API_KEY]",
    ),
    RedactionRule(
        name="bearer_or_basic_auth",
        pattern=re.compile(r"(?i)(Authorization\s*:\s*(?:Bearer|Basic|Token)\s+)([^\s\"']+)", re.IGNORECASE),
        replacement=r"\1[REDACTED_TOKEN]",
    ),
    RedactionRule(
        name="jwt_token",
        pattern=re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        replacement="[REDACTED_JWT]",
    ),
    RedactionRule(
        name="connection_string_credentials",
        pattern=re.compile(
            r"((?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp)://[^:\s/@]+:)([^@\s]+)(@)",
            re.IGNORECASE,
        ),
        replacement=r"\1[REDACTED_PASSWORD]\3",
    ),
    RedactionRule(
        name="env_secret_assignment",
        pattern=re.compile(
            r"(?i)\b([A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_KEY|PRIVATE_KEY|ACCESS_KEY|CLIENT_SECRET)[A-Z0-9_]*\s*[=:]\s*)(?!\[REDACTED)([^\s\"';,]+|\"[^\"]+\"|'[^']+')",
        ),
        replacement=r"\1[REDACTED]",
    ),
)


@dataclass
class RedactionResult:
    redacted_text: str
    redaction_count: int
    matched_rule_names: list[str]


class RedactorService:
    """Scrubs credentials, tokens, private keys, and DB passwords before storage/LLM use."""

    def __init__(self, rules: tuple[RedactionRule, ...] = REDACTION_RULES) -> None:
        self.rules = rules

    def redact(self, text: str) -> RedactionResult:
        if not text:
            return RedactionResult(redacted_text="", redaction_count=0, matched_rule_names=[])

        current = text
        total_count = 0
        matched: list[str] = []

        for rule in self.rules:
            current, count = rule.pattern.subn(rule.replacement, current)
            if count > 0:
                total_count += count
                matched.append(rule.name)

        return RedactionResult(
            redacted_text=current,
            redaction_count=total_count,
            matched_rule_names=matched,
        )
