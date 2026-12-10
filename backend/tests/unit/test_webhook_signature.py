"""Unit tests for GitHub webhook HMAC-SHA256 signature verification."""

import hashlib
import hmac

from app.services.webhook_service import verify_github_signature


def test_valid_github_signature():
    secret = "super-secret-webhook-key"
    body = b'{"action":"completed"}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_github_signature(body, sig, secret) is True


def test_invalid_or_tampered_signature_rejected():
    secret = "super-secret-webhook-key"
    body = b'{"action":"completed"}'
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    assert verify_github_signature(b'{"action":"tampered"}', sig, secret) is False
    assert verify_github_signature(body, "sha256=deadbeef", secret) is False
    assert verify_github_signature(body, "sha1=abcdef", secret) is False
    assert verify_github_signature(body, None, secret) is False
    assert verify_github_signature(body, sig, "") is False
