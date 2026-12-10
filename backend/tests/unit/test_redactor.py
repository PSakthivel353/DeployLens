"""Unit tests for deterministic secret and credential redaction."""

from app.services.redactor import RedactorService


def test_redacts_tokens_keys_and_db_passwords():
    redactor = RedactorService()
    sample = (
        "Authorization: Bearer ghp_FAKE1234567890abcdef1234567890abcdef\n"
        "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE\n"
        "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n"
        "DATABASE_URL=postgresql://admin:SuperSecret99@prod-db.internal:5432/app\n"
        "STRIPE_WEBHOOK_SECRET=whsec_abcdefghijklmnopqrstuvwxyz123456\n"
        "JWT=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U\n"
        "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEAtest\n-----END RSA PRIVATE KEY-----\n"
    )
    res = redactor.redact(sample)

    assert "ghp_FAKE1234567890" not in res.redacted_text
    assert "AKIAIOSFODNN7EXAMPLE" not in res.redacted_text
    assert "wJalrXUtnFEMI" not in res.redacted_text
    assert "SuperSecret99" not in res.redacted_text
    assert "whsec_abcdefghijklmnopqrstuvwxyz" not in res.redacted_text
    assert "dozjgNryP4J3jVmNHl0w5N" not in res.redacted_text
    assert "MIIEowIBAAKCAQEAtest" not in res.redacted_text
    # Preserve env var key names for debugging context
    assert "STRIPE_WEBHOOK_SECRET=" in res.redacted_text
    assert res.redaction_count >= 6


def test_preserves_normal_error_logs():
    redactor = RedactorService()
    text = "Type error: Property 'subscriptionTier' does not exist on type 'OrganizationSummary'."
    res = redactor.redact(text)
    assert res.redacted_text == text
    assert res.redaction_count == 0
