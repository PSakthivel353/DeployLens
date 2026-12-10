"""GitHub App REST API client with JWT auth, encrypted token caching, and retry/backoff."""

import io
import random
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import jwt

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import decrypt_secret, encrypt_secret

logger = get_logger(__name__)


class GitHubClientError(Exception):
    """Base error for GitHub REST API integration."""


class GitHubAuthError(GitHubClientError):
    """Raised when GitHub App credentials or installation tokens are missing/invalid."""


class GitHubRateLimitError(GitHubClientError):
    """Raised when GitHub API rate limits are exhausted."""


@dataclass
class FetchedLogResult:
    status: str  # fetched | unavailable | expired
    text: str
    truncated: bool


class GitHubAppClient:
    """Minimal-permission GitHub App client for Actions runs, jobs, and logs."""

    def __init__(self, timeout_seconds: float = 20.0, max_retries: int = 3) -> None:
        self.settings = get_settings()
        self.base_url = self.settings.github_api_base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def create_app_jwt(self) -> str:
        """Generate a short-lived RS256 JWT signed by the GitHub App private key."""
        if not self.settings.has_github_credentials:
            raise GitHubAuthError(
                "GitHub App credentials (GITHUB_APP_ID and private key) are not configured."
            )
        private_key = self.settings.load_github_private_key()
        now = int(time.time())
        payload = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": str(self.settings.github_app_id),
        }
        return jwt.encode(payload, private_key, algorithm="RS256")

    def _request_with_backoff(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        follow_redirects: bool = True,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(
                    timeout=self.timeout_seconds, follow_redirects=follow_redirects
                ) as client:
                    resp = client.request(method, url, headers=headers)

                if resp.status_code in (401,):
                    raise GitHubAuthError(
                        f"GitHub authentication rejected request ({resp.status_code})."
                    )

                is_rate_limited = resp.status_code == 429 or (
                    resp.status_code == 403
                    and resp.headers.get("X-RateLimit-Remaining") == "0"
                )
                if is_rate_limited or resp.status_code >= 500:
                    if attempt >= self.max_retries:
                        if is_rate_limited:
                            raise GitHubRateLimitError("GitHub API rate limit exceeded.")
                        raise GitHubClientError(
                            f"GitHub API returned {resp.status_code} after retries."
                        )
                    retry_after = resp.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.isdigit()
                        else min(16.0, (2**attempt) + random.uniform(0.1, 0.7))
                    )
                    logger.warning(
                        "GitHub API transient status=%s; retrying in %.2fs (attempt %s)",
                        resp.status_code,
                        delay,
                        attempt + 1,
                    )
                    time.sleep(delay)
                    continue

                return resp
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    raise GitHubClientError(
                        f"Network timeout/error talking to GitHub API: {exc}"
                    ) from exc
                delay = min(16.0, (2**attempt) + random.uniform(0.1, 0.6))
                time.sleep(delay)

        raise GitHubClientError(f"GitHub request failed: {last_exc}")

    def get_installation_token(self, installation_record) -> str:
        """Return a valid installation access token, refreshing and encrypting if expired."""
        now = datetime.now(timezone.utc)
        if (
            installation_record.encrypted_access_token
            and installation_record.token_expires_at
        ):
            expires_at = installation_record.token_expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at > now + timedelta(minutes=2):
                return decrypt_secret(installation_record.encrypted_access_token)

        app_jwt = self.create_app_jwt()
        url = f"{self.base_url}/app/installations/{installation_record.installation_id}/access_tokens"
        resp = self._request_with_backoff(
            "POST",
            url,
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if resp.status_code >= 400:
            raise GitHubAuthError(
                f"Failed to exchange installation token ({resp.status_code}): {resp.text[:200]}"
            )
        data = resp.json()
        token = data["token"]
        expires_raw = data.get("expires_at")
        expires_dt = (
            datetime.fromisoformat(expires_raw.replace("Z", "+00:00"))
            if expires_raw
            else now + timedelta(minutes=55)
        )
        installation_record.encrypted_access_token = encrypt_secret(token)
        installation_record.token_expires_at = expires_dt
        return token

    def list_installation_repositories(self, token: str) -> list[dict[str, Any]]:
        url = f"{self.base_url}/installation/repositories?per_page=100"
        resp = self._request_with_backoff(
            "GET",
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if resp.status_code >= 400:
            raise GitHubClientError(f"Unable to list repositories: {resp.status_code}")
        return resp.json().get("repositories", [])

    def list_workflow_runs(self, token: str, full_name: str, per_page: int = 20) -> list[dict[str, Any]]:
        url = f"{self.base_url}/repos/{full_name}/actions/runs?per_page={per_page}"
        resp = self._request_with_backoff(
            "GET",
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if resp.status_code >= 400:
            raise GitHubClientError(f"Unable to list workflow runs: {resp.status_code}")
        return resp.json().get("workflow_runs", [])

    def list_run_jobs(self, token: str, full_name: str, run_id: int) -> list[dict[str, Any]]:
        url = f"{self.base_url}/repos/{full_name}/actions/runs/{run_id}/jobs?per_page=100"
        resp = self._request_with_backoff(
            "GET",
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if resp.status_code >= 400:
            raise GitHubClientError(f"Unable to list run jobs: {resp.status_code}")
        return resp.json().get("jobs", [])

    def fetch_job_logs(self, token: str, full_name: str, job_id: int) -> FetchedLogResult:
        """Download logs for a single Actions job with size cap and expiry handling."""
        url = f"{self.base_url}/repos/{full_name}/actions/jobs/{job_id}/logs"
        resp = self._request_with_backoff(
            "GET",
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        if resp.status_code in (404, 410):
            return FetchedLogResult(status="expired", text="", truncated=False)
        if resp.status_code >= 400:
            return FetchedLogResult(status="unavailable", text="", truncated=False)

        max_bytes = self.settings.max_log_bytes_per_job
        raw_bytes = resp.content
        truncated = False
        if len(raw_bytes) > max_bytes:
            # Keep the tail where failure diagnostics typically reside
            raw_bytes = raw_bytes[-max_bytes:]
            truncated = True

        # Handle case where endpoint returns zip archive
        if raw_bytes[:2] == b"PK":
            try:
                with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                    parts = [
                        zf.read(name).decode("utf-8", errors="replace")
                        for name in zf.namelist()
                        if not name.endswith("/")
                    ]
                    text = "\n".join(parts)
                    return FetchedLogResult(status="fetched", text=text, truncated=truncated)
            except zipfile.BadZipFile:
                pass

        return FetchedLogResult(
            status="fetched",
            text=raw_bytes.decode("utf-8", errors="replace"),
            truncated=truncated,
        )
