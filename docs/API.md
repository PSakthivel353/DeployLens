# DeployLens REST API Reference

Base prefix: `/api/v1`

Authentication uses either the `deploylens_access_token` HTTP-only cookie or `Authorization: Bearer <token>`. Multi-tenant endpoints accept `X-Organization-Id: <org_uuid>` (defaults to the user's primary organization).

## Health
- `GET /health` — Liveness probe (`status`, `mock_mode`, `llm_provider`).
- `GET /health/ready` — Readiness probe checking PostgreSQL and Redis connectivity.

## Authentication & Organizations
- `POST /auth/register` — Create user + organization (`owner` role).
- `POST /auth/login` — Authenticate and set cookie + return JWT.
- `POST /auth/logout` — Clear session cookie.
- `GET /auth/me` — Current user and organization memberships.
- `GET /organizations/current` — Current org settings, AI data notice, and mock status.
- `PATCH /organizations/current` — Update org `name`, `ai_enabled`, `log_retention_days` (admin/owner).
- `GET /organizations/current/audit-logs` — List organization audit log entries (admin/owner).
- `POST /organizations/current/seed-mock` — Seed sample mock repos and 11 failure scenarios (only when `MOCK_GITHUB_MODE=true`).

## Dashboard, Repositories & History
- `GET /dashboard/overview?days=14` — Run totals, success rate, trends, category breakdown, recent failures, and recurring fingerprints.
- `GET /repositories` — Connected repositories with health metrics.
- `GET /repositories/{repo_id}` — Repository runs and recent failures.
- `GET /runs` — Search and filter runs (`search`, `repository_id`, `branch`, `conclusion`, `category`, `date_from`, `date_to`).

## Failures, Fingerprints & AI Investigation
- `GET /failures` — List failure events (`category`, `repository_id`).
- `GET /failures/{failure_id}` — Full failure detail, redacted logs, evidence lines, fingerprint, similar incidents, and latest AI investigation.
- `POST /failures/{failure_id}/investigate` — Regenerate AI investigation (rate-limited; requires `ai_enabled=true`).
- `GET /fingerprints` — Recurring error fingerprints ordered by frequency.
- `GET /fingerprints/{fingerprint_id}` — Fingerprint details, affected repos, and all matching failure occurrences.

## Incident Reports
- `GET /reports` — List saved incident reports.
- `POST /reports` — Generate a structured incident report for `failure_event_id`.
- `GET /reports/{report_id}/export?format=markdown|pdf` — Download report as `.md` or `.pdf`.

## GitHub Webhooks, Installations & Background Jobs
- `POST /webhooks/github` — GitHub webhook receiver (`X-GitHub-Event`, `X-GitHub-Delivery`, `X-Hub-Signature-256`).
- `GET /github/status` — GitHub App configuration and mock-mode status.
- `GET /github/installations` — List connected GitHub App installations.
- `POST /github/installations/connect` — Verify and connect a live GitHub App installation ID (admin/owner).
- `GET /jobs` — Inspect background `processing_jobs`.
- `POST /jobs/{job_id}/retry` — Safely retry a failed webhook processing job (admin/owner).
