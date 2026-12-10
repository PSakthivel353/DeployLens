"""Deterministic local evidence-grounded investigation provider for offline/mock mode."""

import json

from app.models.failure import FailureCategory
from app.services.ai.base import LLMProvider, LLMResponse

_CATEGORY_GUIDANCE: dict[str, dict] = {
    FailureCategory.BUILD.value: {
        "hypothesis": "Compilation or type-checking failed due to a mismatch between source types/imports and the current build configuration.",
        "steps": [
            "Reproduce the build step locally using the exact lockfile and Node/compiler version from the runner.",
            "Inspect the file and symbol referenced in the compiler diagnostic line.",
            "Check if a recent interface or schema change left consumers un-updated.",
        ],
        "alternatives": [
            "Stale build cache or missing generated code step prior to compilation.",
            "TypeScript/compiler version drift between local dev and CI.",
        ],
    },
    FailureCategory.TEST.value: {
        "hypothesis": "One or more automated test assertions failed during test execution.",
        "steps": [
            "Run the specific failing test case locally with verbose assertion diff output.",
            "Verify test fixtures, rounding/boundary assumptions, and timezone/environment parity.",
            "Check whether an external mock or seed state changed.",
        ],
        "alternatives": [
            "Flaky timing-dependent or order-dependent test.",
            "Intentional behavior change whose test expectations were not updated.",
        ],
    },
    FailureCategory.DOCKER.value: {
        "hypothesis": "Container image build or layer copy failed because a referenced build artifact or base image layer was missing.",
        "steps": [
            "Inspect the failing Dockerfile instruction and verify the preceding build stage produced the expected output path.",
            "Check `.dockerignore` rules to ensure required artifacts are not excluded.",
            "Run `docker build --no-cache` locally to rule out stale BuildKit layer caches.",
        ],
        "alternatives": [
            "Changed `WORKDIR` or build output directory in an upstream stage.",
            "Upstream base image tag change or missing registry credentials.",
        ],
    },
    FailureCategory.DEPLOYMENT_CONFIG.value: {
        "hypothesis": "Deployment manifest/chart rendering failed due to syntax or schema validation errors.",
        "steps": [
            "Run `helm template --debug` or manifest linter against the failing chart/environment values.",
            "Inspect indentation and templating expressions near the reported line number.",
        ],
        "alternatives": [
            "Missing environment-specific values override file in CI.",
            "Kubernetes API version deprecation in target cluster.",
        ],
    },
    FailureCategory.ENV_CREDENTIALS.value: {
        "hypothesis": "A required runtime environment variable or upstream authentication credential was missing, expired, or rejected.",
        "steps": [
            "Verify the referenced secret/variable is configured in the target GitHub Environment or repository secrets.",
            "Confirm workflow permissions and `env:` mappings pass the secret to the failing step.",
            "Check whether the upstream token or key was recently rotated or expired.",
        ],
        "alternatives": [
            "Pull request from a fork where repository secrets are intentionally withheld by GitHub Actions.",
            "Environment name mismatch between workflow YAML and GitHub Environment settings.",
        ],
    },
    FailureCategory.DEPENDENCY.value: {
        "hypothesis": "Package manager dependency resolution failed due to incompatible peer/transitive version constraints.",
        "steps": [
            "Inspect the conflicting package and peer dependency versions printed in the resolver output.",
            "Regenerate and commit the lockfile locally after aligning compatible package versions.",
            "Avoid bypassing lockfile checks in CI unless temporarily triaging.",
        ],
        "alternatives": [
            "Upstream registry yanked or updated an unpinned transitive dependency.",
            "Corrupted CI dependency cache.",
        ],
    },
    FailureCategory.DB_MIGRATION.value: {
        "hypothesis": "Database schema migration failed against the target database state (e.g., object already exists or schema drift).",
        "steps": [
            "Inspect the migration revision and compare `alembic_version` / migration history against actual DB schema.",
            "Check whether a previous partial migration run left schema changes applied without recording the revision.",
            "Test the migration cleanly against a fresh database snapshot.",
        ],
        "alternatives": [
            "Manual schema hotfix applied directly to target database outside migrations.",
            "Concurrent migration jobs running simultaneously.",
        ],
    },
    FailureCategory.NETWORK.value: {
        "hypothesis": "An outbound network request to an external registry or service timed out or failed DNS/TLS handshake.",
        "steps": [
            "Check external service status (e.g., GitHub Container Registry, npm, PyPI) at the failure timestamp.",
            "Rerun the workflow to verify whether the outage was transient.",
            "Review runner firewall/egress allowlists and timeout thresholds if failures persist.",
        ],
        "alternatives": [
            "Transient upstream registry rate limiting or packet loss.",
            "Misconfigured registry hostname or proxy setting.",
        ],
    },
    FailureCategory.INFRA_RESOURCE.value: {
        "hypothesis": "The CI runner process exhausted available memory or disk capacity and was terminated by the OS/runtime.",
        "steps": [
            "Check process memory limits (e.g., `NODE_OPTIONS=--max-old-space-size=...`) or disable heavy source-map generation if unneeded.",
            "Profile bundle/test memory growth or split large jobs across runners.",
            "Verify runner disk usage if `ENOSPC` occurred.",
        ],
        "alternatives": [
            "Memory leak in bundler plugin or test suite.",
            "Insufficient runner tier size for current project scale.",
        ],
    },
    FailureCategory.K8S_HEALTHCHECK.value: {
        "hypothesis": "Kubernetes rollout stalled because new pods failed readiness/liveness probes or entered CrashLoopBackOff.",
        "steps": [
            "Inspect pod startup logs (`kubectl logs --previous`) and `kubectl describe pod` events in the target namespace.",
            "Verify the health-check endpoint path, port, and `initialDelaySeconds` match application startup time.",
            "Confirm database/dependency connectivity from inside the cluster.",
        ],
        "alternatives": [
            "Missing runtime env var causing immediate process crash before probe server binds.",
            "Insufficient CPU/memory requests throttling startup beyond probe timeout.",
        ],
    },
}


class MockEvidenceProvider(LLMProvider):
    """Generates strictly evidence-grounded investigations offline without external API calls."""

    provider_name = "mock"
    model_name = "deploylens-evidence-v1"

    def generate(self, context_payload: dict) -> LLMResponse:
        category = context_payload.get("category", FailureCategory.UNKNOWN.value)
        category_label = context_payload.get("category_label", "Unknown Failure")
        repo_name = context_payload.get("repository_name", "repository")
        job_name = context_payload.get("job_name", "job")
        evidence_lines = context_payload.get("evidence_lines") or []
        log_excerpt = (context_payload.get("redacted_log_excerpt") or "").strip()
        history = context_payload.get("historical_occurrences") or {}
        recent_commits = context_payload.get("recent_commits") or []

        has_rich_log = bool(log_excerpt) and len(evidence_lines) > 0 and category != FailureCategory.UNKNOWN.value
        guidance = _CATEGORY_GUIDANCE.get(category)

        confirmed_facts = [
            f"Job '{job_name}' in '{repo_name}' failed and was deterministically classified as '{category_label}'."
        ]
        supporting_evidence = []
        for item in evidence_lines[:4]:
            ln = int(item.get("line_number") or 0)
            txt = str(item.get("text") or "").strip()
            if ln > 0 and txt:
                confirmed_facts.append(f"Log line L{ln} reported: {txt[:180]}")
                supporting_evidence.append(
                    {
                        "line_number": ln,
                        "excerpt": txt[:300],
                        "note": "Matched deterministic failure pattern",
                    }
                )

        if not log_excerpt:
            confirmed_facts.append("No job log content was available during ingestion.")

        hist_list: list[str] = []
        occ_count = int(history.get("occurrence_count") or 1)
        if occ_count > 1:
            hist_list.append(
                f"This normalized error signature has occurred {occ_count} times across "
                f"{history.get('affected_repos_count', 1)} repository/repositories (first seen {history.get('first_seen_at', 'earlier')})."
            )
        else:
            hist_list.append("No prior matching incidents recorded for this fingerprint in this organization.")

        recent_list: list[str] = []
        for commit in recent_commits[:3]:
            recent_list.append(
                f"Commit {commit.get('sha', '')[:7]} ({commit.get('branch', 'main')}): "
                f"{commit.get('message') or 'No commit message'} — listed for temporal context only; not confirmed as root cause."
            )
        if not recent_list:
            recent_list.append("No prior successful baseline run recorded to diff recent commits.")

        if has_rich_log and guidance:
            summary = f"{category_label} in job '{job_name}': {context_payload.get('error_summary', '')[:220]}"
            most_likely = guidance["hypothesis"]
            hypotheses = [guidance["hypothesis"]]
            steps = guidance["steps"]
            alternatives = guidance["alternatives"]
            confidence = "high" if len(supporting_evidence) >= 2 else "medium"
            insufficient = False
        else:
            summary = (
                f"Job '{job_name}' exited with a failure, but available log evidence is insufficient "
                "to isolate a specific root cause."
            )
            most_likely = (
                "Insufficient diagnostic detail in captured logs. A custom script or runner step exited non-zero without detailed error output."
            )
            hypotheses = [
                "A custom release script or step exited non-zero without printing stderr diagnostics."
            ]
            steps = [
                "Inspect the custom script or step executed just before the non-zero exit code.",
                "Enable verbose/debug logging (`ACTIONS_STEP_DEBUG=true`) and rerun the workflow.",
            ]
            alternatives = [
                "Log output was truncated, expired, or suppressed by the executed command.",
            ]
            confidence = "low"
            insufficient = True

        result = {
            "summary": summary,
            "most_likely_cause": most_likely,
            "confirmed_facts": confirmed_facts,
            "hypotheses": hypotheses,
            "supporting_evidence": supporting_evidence,
            "historical_context": hist_list,
            "recent_changes": recent_list,
            "recommended_steps": steps,
            "alternative_causes": alternatives,
            "confidence_level": confidence,
            "insufficient_evidence": insufficient,
        }
        return LLMResponse(
            raw_text=json.dumps(result),
            provider_name=self.provider_name,
            model_name=self.model_name,
        )
