"""Unit tests for log normalization and stable error fingerprinting."""

from app.models.failure import FailureCategory
from app.services.classifier import FailureClassifier
from app.services.fingerprinter import ErrorFingerprinter, normalize_log_line, token_similarity
from app.services.log_processor import parse_log_lines


def test_normalize_strips_timestamps_ids_paths_and_pod_hashes():
    line = (
        "2026-12-08T19:10:13.100Z Pod checkout-service-7f9b8c-xk29p "
        "at /home/runner/work/app/app/src/index.ts:48:19 request 550e8400-e29b-41d4-a716-446655440000"
    )
    norm = normalize_log_line(line)
    assert "2026-12-08" not in norm
    assert "7f9b8c-xk29p" not in norm
    assert "/home/runner/work" not in norm
    assert "550e8400" not in norm
    assert "<POD>" in norm
    assert "<WORKSPACE>" in norm
    assert "<UUID>" in norm


def test_identical_errors_across_runs_produce_same_fingerprint():
    fp = ErrorFingerprinter()
    clf = FailureClassifier()

    log_a = (
        "2026-12-08T10:00:01.100Z Connecting to 10.0.0.5:5432\n"
        "2026-12-08T10:00:02.200Z sqlalchemy.exc.ProgrammingError: (psycopg.errors.DuplicateColumn) "
        'column "tax_rate_bps" of relation "invoices" already exists\n'
    )
    log_b = (
        "2026-12-09T14:22:09.999Z Connecting to 10.0.1.8:5432\n"
        "2026-12-09T14:22:10.500Z sqlalchemy.exc.ProgrammingError: (psycopg.errors.DuplicateColumn) "
        'column "tax_rate_bps" of relation "invoices" already exists\n'
    )

    lines_a = parse_log_lines(log_a)
    lines_b = parse_log_lines(log_b)
    clf_a = clf.classify(lines_a)
    clf_b = clf.classify(lines_b)

    res_a = fp.generate(category=clf_a.category, evidence_lines=clf_a.evidence_lines, lines=lines_a)
    res_b = fp.generate(category=clf_b.category, evidence_lines=clf_b.evidence_lines, lines=lines_b)

    assert res_a.fingerprint_hash == res_b.fingerprint_hash
    assert res_a.normalized_signature == res_b.normalized_signature


def test_unrelated_errors_never_share_fingerprint():
    fp = ErrorFingerprinter()
    res_a = fp.generate(
        category=FailureCategory.DB_MIGRATION.value,
        evidence_lines=[{"line_number": 2, "text": 'DuplicateColumn: column "tax_rate_bps" already exists'}],
        lines=[],
    )
    res_b = fp.generate(
        category=FailureCategory.DB_MIGRATION.value,
        evidence_lines=[{"line_number": 2, "text": 'UndefinedTable: relation "audit_events" does not exist'}],
        lines=[],
    )
    assert res_a.fingerprint_hash != res_b.fingerprint_hash
    assert token_similarity(res_a.normalized_signature, res_b.normalized_signature) < 0.85
