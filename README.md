# DeployLens — Deployment Failure Intelligence Platform

**DeployLens** helps small software engineering teams (5–30 developers) understand **why** their GitHub Actions workflows and deployments fail, whether a failure has happened before, and what to investigate next.

> DeployLens is an investigation and observability platform—not a replacement for GitHub Actions or a generic CI/CD runner dashboard.

---

## 1. Product Overview & Key Features

- **GitHub App & Webhook Ingestion**: Receives `workflow_run` and `workflow_job` webhooks (`completed`, `failure`, `cancelled`, and `rerun` attempts), verifies `X-Hub-Signature-256` HMAC signatures, deduplicates deliveries by `X-GitHub-Delivery`, and fetches logs using minimal read-only Actions & Metadata permissions.
- **Explicit Mock / Demo Mode**: When GitHub App credentials are absent, DeployLens boots transparently in Mock Mode with realistic multi-repository sample failures across all 11 failure categories—never simulating a fake production connection.
- **Secret & Credential Redaction**: Deterministically scrubs GitHub tokens, AWS keys, Bearer/Basic headers, JWTs, database passwords, PEM keys, and sensitive env values prior to analysis and AI calls.
- **11-Category Deterministic Failure Classification**: Classifies build, test, Docker, deployment config, env/credential, dependency, DB migration, network, infrastructure/resource, Kubernetes readiness/health-check, and unknown failures with line-level evidence.
- **Error Fingerprinting & Recurring Incidents**: Strips timestamps, UUIDs, runner workspace paths, SHAs, IPs, and pod hashes to group recurring failures across runs and repositories without merging unrelated errors.
- **Evidence-Grounded AI Investigation**: Separates **Confirmed Facts** from **Hypotheses**, verifies cited log lines verbatim against redacted logs, frames commits since the last successful run as temporal context (correlation != causation), flags insufficient evidence explicitly, and supports one-click regeneration and per-org opt-in.
- **Engineering Dashboard & Incident Reports**: Overview metrics & charts, repository health, searchable/filterable run history with side-by-side comparison, and structured Incident Report export in **Markdown (`.md`)** and **PDF (`.pdf`)**.

---

## 2. Architecture Overview

DeployLens uses a **modular monolith** architecture with asynchronous background workers:

```mermaid
flowchart LR
    GH[GitHub Actions & Webhooks] -->|HTTPS POST + HMAC-SHA256| API[FastAPI Backend]
    UI[Next.js + Tailwind + Recharts] -->|REST JSON + Cookies| API
    API -->|SQLAlchemy 2.0| PG[(PostgreSQL 16)]
    API -->|Enqueue| REDIS[(Redis 7)]
    REDIS -->|Consume| CELERY[Celery Workers]
    CELERY -->|Fetch Runs/Jobs/Logs| GHAPI[GitHub REST API]
    CELERY -->|Redacted Context| LLM[Modular LLM Provider]
    CELERY -->|Store Results| PG
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for deeper details.

---

## 3. Technology Stack & Prerequisites

- **Frontend**: Next.js 15 (App Router), TypeScript, Tailwind CSS, Recharts, Lucide Icons
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, fpdf2
- **Database**: PostgreSQL 16 (with SQLite variant compatibility for fast local/CI unit tests)
- **Background Queue**: Redis 7 + Celery 5
- **Prerequisites for Local / Docker Setup**:
  - Docker & Docker Compose (recommended) **or** Python 3.11+, Node.js 22+, PostgreSQL 16, Redis 7

---

## 4. Directory Structure

```text
.
├── .env.example                 # Environment variable template
├── docker-compose.yml           # Local full-stack orchestration
├── README.md                    # Project documentation
├── docs/                        # Architecture, Security, Failure Handling, API, Dev guides
├── infra/
│   ├── docker/                  # Backend, Worker, and Frontend Dockerfiles
│   └── deploy/                  # Cloud deployment configs (Render, Railway/Fly)
├── samples/
│   ├── logs/                    # 11 representative CI/CD failure logs
│   └── webhooks/                # Sample GitHub Actions webhook payloads
├── backend/
│   ├── alembic/                 # PostgreSQL schema migrations
│   ├── app/
│   │   ├── api/v1/              # FastAPI endpoints & multi-tenant OrgContext guards
│   │   ├── core/                # Config, DB, Argon2/JWT/Fernet security, JSON logs, rate limit
│   │   ├── models/              # Normalized SQLAlchemy ORM models
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   ├── services/            # GitHub client, redactor, classifier, fingerprinter, AI, reports
│   │   └── workers/             # Celery app & retry-safe background tasks
│   └── tests/                   # Unit, integration, and webhook replay scripts
└── frontend/
    └── src/
        ├── app/                 # Login, Register, Overview, Repos, Failures, History, Reports, Settings
        ├── components/          # Reusable badges, Recharts, LogViewer, InvestigationPanel
        └── lib/                 # Typed API client and domain types
```

---

## 5. Local Installation Instructions

```bash
git clone <your-repo-url> deploylens
cd deploylens
cp .env.example .env
```

Generate secure random secrets and put them in `.env`:
```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

---

## 6. Environment Variable Configuration

All configuration is centralized in `.env` (see `.env.example` for defaults):

| Variable | Purpose |
| :--- | :--- |
| `SECRET_KEY` | Signs JWT authentication tokens |
| `ENCRYPTION_KEY` | Fernet key encrypting stored GitHub installation tokens |
| `DATABASE_URL` | SQLAlchemy PostgreSQL connection string |
| `REDIS_URL` / `CELERY_*` | Redis broker, result backend, and rate-limiter store |
| `MOCK_GITHUB_MODE` | `true` enables explicit Mock/Demo mode when GitHub creds are absent |
| `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY*`, `GITHUB_WEBHOOK_SECRET` | GitHub App authentication & HMAC webhook verification |
| `LLM_PROVIDER` | `mock`, `openai`, `anthropic`, `gemini`, or `disabled` |

---

## 7. Database Setup & Migrations

With PostgreSQL running (via Docker Compose or local Postgres):
```bash
cd backend
alembic upgrade head
```

---

## 8. Starting Frontend, Backend, Redis & Workers Manually

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for complete step-by-step commands for running each service individually on Windows or Linux/macOS.

---

## 9. Running With Docker Compose

```bash
docker compose up --build
```
Services started:
- Frontend: `http://localhost:3000`
- Backend API & OpenAPI docs: `http://localhost:8000/docs`
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`
- Celery Worker: consumes background tasks automatically

When `MOCK_GITHUB_MODE=true` and `SEED_DEMO_DATA_ON_STARTUP=true`, sign in at `http://localhost:3000/login` using the seeded demo account:
- **Email**: `demo@deploylens.dev`
- **Password**: `DemoPassword123!`

---

## 10. Configuring and Connecting a GitHub App

1. In GitHub: **Settings → Developer settings → GitHub Apps → New GitHub App**.
2. Set **Webhook URL** to `https://<your-domain>/api/v1/webhooks/github` and set a strong **Webhook secret**.
3. Grant minimum read-only repository permissions:
   - **Actions**: `Read-only`
   - **Metadata**: `Read-only`
4. Subscribe to events: **Workflow run** and **Workflow job**.
5. Generate and download a **Private key (`.pem`)** (never commit it to Git).
6. Set `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH` (or `GITHUB_PRIVATE_KEY`), `GITHUB_WEBHOOK_SECRET`, and `MOCK_GITHUB_MODE=false` in `.env`.
7. Install the App on your GitHub organization/repositories and connect the installation ID in DeployLens Settings or via `POST /api/v1/github/installations/connect`.

---

## 11. Configuring Webhooks for Local Development

1. Forward local port `8000` using a tunnel (e.g., `smee`, `ngrok http 8000`, or Cloudflare Tunnel) and set the GitHub App Webhook URL to `<tunnel-url>/api/v1/webhooks/github`.
2. Or replay the included sample webhook payloads locally without external network access:
   ```bash
   python backend/tests/scripts/replay_webhook.py --event workflow_run
   ```

---

## 12. Configuring the AI Provider

1. Set `LLM_PROVIDER` in `.env` to `openai`, `anthropic`, `gemini`, `mock`, or `disabled`.
2. Supply the matching key (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`).
3. In the DeployLens **Settings** page, toggle **Enable AI-Powered Failure Investigation** for your organization (orgs default to `false` until opted in).

---

## 13. Running Tests

```bash
# Backend unit & integration tests (30 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app

# Frontend TypeScript check, ESLint, and production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

---

## 14. Common Errors & Troubleshooting

- **`GITHUB_WEBHOOK_SECRET is not configured` (401 on webhook)**: Either set `GITHUB_WEBHOOK_SECRET` in `.env` and sign requests with `X-Hub-Signature-256`, or in local mock mode pass `X-DeployLens-Mock-Webhook: true`.
- **Database connection refused**: Ensure PostgreSQL is running and `DATABASE_URL` credentials match `.env`.
- **Celery tasks stuck in `queued`**: Confirm the Celery worker process is running and connected to the same `CELERY_BROKER_URL` Redis instance.
- **GitHub logs show `expired`**: GitHub Actions expires workflow logs after its retention period (default 90 days) and returns `410 Gone`; DeployLens preserves failure metadata gracefully.

---

## 15. Deployment Instructions

See [infra/deploy/render.yaml](infra/deploy/render.yaml) and [infra/deploy/railway.md](infra/deploy/railway.md) for production cloud deployment configuration, required environment variables, and post-deploy verification.

---

## 16. Security & Privacy Considerations

See [docs/SECURITY.md](docs/SECURITY.md) for details on multi-tenant organization isolation, Argon2id + JWT cookies, Fernet encryption at rest, pre-LLM secret redaction, rate limiting, retention scrubbing, and audit logging.

---

## 17. Current Limitations & Future Improvements

### Known Product Limitations
- **Logs may lack root cause**: CI logs do not always capture upstream infrastructure state, external SaaS outages, or silent script failures.
- **Similar logs are not always identical causes**: Deterministic normalization reduces false splits, but distinct problems producing identical error messages will share a fingerprint.
- **AI explanations can be incorrect**: LLM diagnoses are probabilistic hypotheses—never guaranteed root causes. Always verify against raw logs.
- **GitHub permission boundaries**: Missing Actions read permissions or expired logs restrict what DeployLens can retrieve.
- **Historical comparisons depend on collected data**: Newly connected repositories start with zero historical baseline.
- **Correlation does not imply causation**: Commits appearing since the last successful run are temporal context only and did not necessarily cause the failure.
- **External AI trade-offs**: Using cloud LLM providers introduces cost, availability, and external data-transmission considerations (mitigated by redaction and the per-org opt-in toggle).

### Future Improvements
- GitHub OAuth SSO login alongside email/password auth.
- Slack / Microsoft Teams incident notifications for newly recurring high-frequency fingerprints.
- Diff-aware commit file indexing via GitHub App Contents (`read-only`) permission.
- Custom user-defined classifier rules per organization.
