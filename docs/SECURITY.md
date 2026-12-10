# Security & Privacy Architecture

CI/CD logs frequently expose environment variable names, URLs, and accidentally printed secrets. DeployLens treats logs and GitHub credentials as sensitive data.

## Implemented Controls

1. **Multi-Tenant Isolation**:
   - Every tenant resource carries `organization_id`.
   - `get_org_context` validates `OrganizationMember` membership for the authenticated user before any query runs, rejecting cross-tenant `X-Organization-Id` headers with `403 Forbidden` and foreign resource IDs with `404 Not Found`.
2. **Authentication & Password Storage**:
   - Passwords are hashed with **Argon2id** (`argon2-cffi`).
   - Session tokens are signed HS256 JWTs delivered via `HttpOnly`, `SameSite=Lax` cookies (`COOKIE_SECURE=true` in production) and `Authorization: Bearer` headers.
3. **Encryption at Rest**:
   - GitHub App installation access tokens are encrypted with **Fernet** (`ENCRYPTION_KEY`) before persisting to `github_installations.encrypted_access_token`.
4. **Secret & Credential Redaction (`app/services/redactor.py`)**:
   - Runs deterministically on logs before failure pipeline analysis and again defensively before building any AI prompt.
   - Scrubs GitHub PATs (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`), AWS access key IDs (`AKIA`/`ASIA`), OpenAI/Anthropic/Stripe-style keys, `Authorization: Bearer/Basic/Token` headers, JWTs, database URI passwords, PEM private key blocks, and sensitive `KEY=VALUE` assignments while keeping variable names visible for troubleshooting.
5. **External AI Data Transmission & Opt-In**:
   - Organizations default to `ai_enabled=false` (except the explicit local demo workspace).
   - When enabled, only **redacted** log excerpts (bounded by `LLM_MAX_LOG_CHARS`), failure category metadata, and commit titles are sent to the configured provider (`LLM_PROVIDER`).
   - AI investigation can be disabled per organization (`ai_enabled=false`) or server-wide (`LLM_PROVIDER=disabled`).
6. **Webhook Signature Verification**:
   - `POST /api/v1/webhooks/github` verifies `X-Hub-Signature-256` over raw request bytes using `hmac.compare_digest`.
7. **Rate Limiting, Retention & Audit Logging**:
   - Redis-backed sliding-window rate limiter (`app/core/rate_limit.py`) protects auth, webhook, and AI regeneration endpoints.
   - Configurable `log_retention_days` (1–365 days) scrubbed by `deploylens.enforce_log_retention`.
   - `audit_logs` records registration, login, settings updates, GitHub installation connections, investigation regenerations, report creation, and job retries.

## Minimum GitHub App Permissions

Configure your GitHub App with **read-only** permissions:
- **Repository Actions**: `Read-only`
- **Repository Metadata**: `Read-only`
- Subscribe only to `Workflow run` and `Workflow job` webhook events.
