"""Modular deterministic failure classifier across 11 CI/CD & deployment categories."""

import re
from dataclasses import dataclass

from app.models.failure import FailureCategory
from app.services.log_processor import LogLine

CATEGORY_LABELS: dict[str, str] = {
    FailureCategory.BUILD.value: "Build Failure",
    FailureCategory.TEST.value: "Test Failure",
    FailureCategory.DOCKER.value: "Docker & Container Failure",
    FailureCategory.DEPLOYMENT_CONFIG.value: "Deployment Configuration Failure",
    FailureCategory.ENV_CREDENTIALS.value: "Environment & Credential Issue",
    FailureCategory.DEPENDENCY.value: "Dependency Installation Failure",
    FailureCategory.DB_MIGRATION.value: "Database Migration Failure",
    FailureCategory.NETWORK.value: "Network & Connectivity Failure",
    FailureCategory.INFRA_RESOURCE.value: "Infrastructure & Resource Failure",
    FailureCategory.K8S_HEALTHCHECK.value: "Kubernetes Health-Check / Readiness Failure",
    FailureCategory.UNKNOWN.value: "Unknown / Unclassified Failure",
}


@dataclass(frozen=True)
class ClassifierRule:
    name: str
    category: FailureCategory
    patterns: tuple[re.Pattern[str], ...]
    base_confidence: float = 0.85
    priority: int = 50


@dataclass
class ClassificationResult:
    category: str
    category_label: str
    confidence: float
    matched_rule: str
    error_summary: str
    evidence_lines: list[dict]


DEFAULT_RULES: tuple[ClassifierRule, ...] = (
    ClassifierRule(
        name="k8s_probe_or_rollout",
        category=FailureCategory.K8S_HEALTHCHECK,
        priority=100,
        base_confidence=0.93,
        patterns=(
            re.compile(r"Readiness probe failed|Liveness probe failed|Startup probe failed", re.IGNORECASE),
            re.compile(r"CrashLoopBackOff|ImagePullBackOff|ErrImagePull", re.IGNORECASE),
            re.compile(r"exceeded its progress deadline|rollout status.*failed", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="database_migration",
        category=FailureCategory.DB_MIGRATION,
        priority=95,
        base_confidence=0.92,
        patterns=(
            re.compile(r"alembic\.runtime\.migration|alembic\.util\.exc", re.IGNORECASE),
            re.compile(r"DuplicateColumn|UndefinedTable|UndefinedColumn|relation .* does not exist", re.IGNORECASE),
            re.compile(r"prisma migrate|flyway.*failed|liquibase.*exception|django\.db\.migrations", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="docker_container",
        category=FailureCategory.DOCKER,
        priority=90,
        base_confidence=0.91,
        patterns=(
            re.compile(r"buildx failed|ERROR:\s*failed to solve|failed to calculate checksum", re.IGNORECASE),
            re.compile(r"Dockerfile:\d+|COPY --from=.*not found|docker: Error response from daemon", re.IGNORECASE),
            re.compile(r"manifest unknown|pull access denied for", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="env_and_credentials",
        category=FailureCategory.ENV_CREDENTIALS,
        priority=88,
        base_confidence=0.9,
        patterns=(
            re.compile(r"Missing required environment variable|environment variable .* is not set", re.IGNORECASE),
            re.compile(r"Credential validation failed|HTTP 401 Unauthorized|HTTP 403 Forbidden|InvalidClientTokenId|SignatureDoesNotMatch", re.IGNORECASE),
            re.compile(r"Permission denied \(publickey\)|Authentication failed for", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="dependency_installation",
        category=FailureCategory.DEPENDENCY,
        priority=85,
        base_confidence=0.9,
        patterns=(
            re.compile(r"npm error code ERESOLVE|ERESOLVE could not resolve|peer .* from .*", re.IGNORECASE),
            re.compile(r"ResolutionImpossible|No matching distribution found|Could not find a version that satisfies", re.IGNORECASE),
            re.compile(r"Cargo\.lock needs to be updated|poetry\.lock|pip subprocess to install build dependencies", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="network_connectivity",
        category=FailureCategory.NETWORK,
        priority=82,
        base_confidence=0.89,
        patterns=(
            re.compile(r"i/o timeout|context deadline exceeded|Client\.Timeout exceeded", re.IGNORECASE),
            re.compile(r"ECONNREFUSED|ETIMEDOUT|ENOTFOUND|ECONNRESET|Temporary failure in name resolution", re.IGNORECASE),
            re.compile(r"TLS handshake timeout|Could not resolve host", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="infrastructure_resource",
        category=FailureCategory.INFRA_RESOURCE,
        priority=80,
        base_confidence=0.9,
        patterns=(
            re.compile(r"JavaScript heap out of memory|Allocation failed - .* out of memory", re.IGNORECASE),
            re.compile(r"exit code 137|OOMKilled|Cannot allocate memory|MemoryError", re.IGNORECASE),
            re.compile(r"No space left on device|ENOSPC", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="deployment_config",
        category=FailureCategory.DEPLOYMENT_CONFIG,
        priority=75,
        base_confidence=0.88,
        patterns=(
            re.compile(r"Error:\s*UPGRADE FAILED|YAML parse error|error converting YAML to JSON|did not find expected key", re.IGNORECASE),
            re.compile(r"Helm template validation failed|terraform\s+.*Error:|Invalid value: .* spec\.", re.IGNORECASE),
            re.compile(r"kustomize.*error|Error validating data when validating", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="test_failure",
        category=FailureCategory.TEST,
        priority=70,
        base_confidence=0.88,
        patterns=(
            re.compile(r"AssertionError|=== FAILURES ===|\d+ failed, \d+ passed", re.IGNORECASE),
            re.compile(r"FAIL\s+src/|Test Suites:\s+\d+ failed|vitest.*FAIL|jest.*FAIL", re.IGNORECASE),
            re.compile(r"--- FAIL:\s+Test", re.IGNORECASE),
        ),
    ),
    ClassifierRule(
        name="build_failure",
        category=FailureCategory.BUILD,
        priority=60,
        base_confidence=0.84,
        patterns=(
            re.compile(r"Failed to compile\.|Type error:|error TS\d+:", re.IGNORECASE),
            re.compile(r"SyntaxError:|ModuleNotFoundError:|Cannot find module|COMPILATION ERROR", re.IGNORECASE),
            re.compile(r"vite build.*error|webpack.*Module not found|tsc .* exited with", re.IGNORECASE),
        ),
    ),
)


class FailureClassifier:
    """Modular rule-based failure classifier."""

    def __init__(self, rules: tuple[ClassifierRule, ...] = DEFAULT_RULES) -> None:
        self.rules = sorted(rules, key=lambda r: r.priority, reverse=True)

    def classify(self, lines: list[LogLine], job_name: str = "") -> ClassificationResult:
        if not lines:
            return ClassificationResult(
                category=FailureCategory.UNKNOWN.value,
                category_label=CATEGORY_LABELS[FailureCategory.UNKNOWN.value],
                confidence=0.25,
                matched_rule="no_log_lines",
                error_summary=f"Job '{job_name or 'unknown'}' failed with no log lines available.",
                evidence_lines=[],
            )

        best_rule: ClassifierRule | None = None
        best_score = 0.0
        best_evidence: list[dict] = []

        for rule in self.rules:
            matches: list[dict] = []
            matched_patterns = 0
            for pat in rule.patterns:
                pat_matched = False
                for line in lines:
                    if pat.search(line.text):
                        pat_matched = True
                        if all(e["line_number"] != line.line_number for e in matches):
                            matches.append(
                                {
                                    "line_number": line.line_number,
                                    "text": line.text[:500],
                                    "pattern": pat.pattern,
                                }
                            )
                if pat_matched:
                    matched_patterns += 1

            if matches:
                # Score combines priority, pattern breadth, and hit count
                score = rule.priority + (matched_patterns * 6.0) + min(len(matches), 5)
                if score > best_score:
                    best_score = score
                    best_rule = rule
                    best_evidence = matches[:8]

        if best_rule is not None:
            confidence = min(0.98, best_rule.base_confidence + 0.02 * min(len(best_evidence), 3))
            summary = self._pick_summary(best_evidence)
            return ClassificationResult(
                category=best_rule.category.value,
                category_label=CATEGORY_LABELS[best_rule.category.value],
                confidence=round(confidence, 2),
                matched_rule=best_rule.name,
                error_summary=summary,
                evidence_lines=best_evidence,
            )

        # Fallback: extract any line containing error/fatal/exit code
        fallback_evidence: list[dict] = []
        fallback_re = re.compile(r"(?i)\b(error|fatal|exception|failed|exit code)\b")
        for line in lines:
            if fallback_re.search(line.text):
                fallback_evidence.append(
                    {"line_number": line.line_number, "text": line.text[:500], "pattern": "generic_error_keyword"}
                )
        if not fallback_evidence and lines:
            tail = [l for l in lines[-3:] if l.text.strip()]
            fallback_evidence = [
                {"line_number": l.line_number, "text": l.text[:500], "pattern": "tail_line"}
                for l in tail
            ]

        summary = self._pick_summary(fallback_evidence) or "Failure occurred without recognizable error pattern."
        return ClassificationResult(
            category=FailureCategory.UNKNOWN.value,
            category_label=CATEGORY_LABELS[FailureCategory.UNKNOWN.value],
            confidence=0.4,
            matched_rule="fallback_unknown",
            error_summary=summary,
            evidence_lines=fallback_evidence[:6],
        )

    @staticmethod
    def _pick_summary(evidence: list[dict]) -> str:
        if not evidence:
            return ""
        for item in evidence:
            txt = item["text"]
            if "Process completed with exit code" not in txt:
                return txt[:300]
        return evidence[0]["text"][:300]
