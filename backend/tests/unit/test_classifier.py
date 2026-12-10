"""Unit tests verifying deterministic classification across all 11 failure categories."""

from pathlib import Path
import pytest

from app.models.failure import FailureCategory
from app.services.classifier import FailureClassifier
from app.services.log_processor import parse_log_lines

SAMPLES_DIR = Path(__file__).resolve().parents[3] / "samples" / "logs"

EXPECTED_MAPPINGS = [
    ("build_failure_ts.log", FailureCategory.BUILD),
    ("test_failure_pytest.log", FailureCategory.TEST),
    ("docker_build_failure.log", FailureCategory.DOCKER),
    ("deployment_config_yaml.log", FailureCategory.DEPLOYMENT_CONFIG),
    ("env_credentials_missing.log", FailureCategory.ENV_CREDENTIALS),
    ("dependency_npm_conflict.log", FailureCategory.DEPENDENCY),
    ("db_migration_alembic.log", FailureCategory.DB_MIGRATION),
    ("network_timeout_registry.log", FailureCategory.NETWORK),
    ("infra_oom_killed.log", FailureCategory.INFRA_RESOURCE),
    ("k8s_readiness_probe.log", FailureCategory.K8S_HEALTHCHECK),
    ("unknown_exit_code.log", FailureCategory.UNKNOWN),
]


@pytest.mark.parametrize("filename,expected_category", EXPECTED_MAPPINGS)
def test_sample_logs_classify_into_expected_categories(
    filename: str, expected_category: FailureCategory
):
    raw = (SAMPLES_DIR / filename).read_text(encoding="utf-8")
    lines = parse_log_lines(raw)
    result = FailureClassifier().classify(lines, job_name="ci-job")
    assert result.category == expected_category.value
    assert len(result.evidence_lines) >= 1
    assert result.error_summary
