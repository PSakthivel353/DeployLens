"""Tests for background task retry behavior and GitHub rate-limit backoff."""

import httpx
import respx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import get_settings
from app.services.github_client import GitHubAppClient, GitHubRateLimitError


def _generate_test_rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")


@respx.mock
def test_github_client_retries_on_500_and_succeeds(monkeypatch):
    monkeypatch.setenv("GITHUB_APP_ID", "123")
    monkeypatch.setenv("GITHUB_PRIVATE_KEY", _generate_test_rsa_pem())
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.github_client.time.sleep", lambda _s: None)

    try:
        route = respx.get("https://api.github.com/repos/acme/app/actions/runs?per_page=20").mock(
            side_effect=[
                httpx.Response(502, json={"message": "Bad Gateway"}),
                httpx.Response(200, json={"workflow_runs": [{"id": 1}]}),
            ]
        )
        client = GitHubAppClient(max_retries=2)
        runs = client.list_workflow_runs("token", "acme/app")
        assert len(runs) == 1
        assert route.call_count == 2
    finally:
        get_settings.cache_clear()


@respx.mock
def test_github_client_raises_rate_limit_after_exhausting_retries(monkeypatch):
    monkeypatch.setenv("GITHUB_APP_ID", "123")
    monkeypatch.setenv("GITHUB_PRIVATE_KEY", _generate_test_rsa_pem())
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.github_client.time.sleep", lambda _s: None)

    try:
        respx.get("https://api.github.com/repos/acme/app/actions/runs?per_page=20").mock(
            return_value=httpx.Response(
                403,
                headers={"X-RateLimit-Remaining": "0", "Retry-After": "1"},
                json={"message": "API rate limit exceeded"},
            )
        )
        client = GitHubAppClient(max_retries=1)
        try:
            client.list_workflow_runs("token", "acme/app")
            assert False, "Expected GitHubRateLimitError"
        except GitHubRateLimitError:
            pass
    finally:
        get_settings.cache_clear()
