# DeployLens Architecture

DeployLens is a **modular monolith** built for small software engineering teams (5–30 developers) to investigate and track CI/CD and deployment failures from GitHub Actions.

## System Components

```mermaid
flowchart LR
    GH[GitHub Actions & Webhooks] -->|HTTPS POST + X-Hub-Signature-256| API[FastAPI Backend]
    UI[Next.js + Tailwind + Recharts] -->|REST JSON + HTTP-only Cookies| API
    API -->|SQLAlchemy 2.0| PG[(PostgreSQL 16)]
    API -->|Task Queue| REDIS[(Redis 7)]
    REDIS -->|Consume| CELERY[Celery Workers]
    CELERY -->|Actions REST API + ZIP Logs| GHAPI[GitHub REST API]
    CELERY -->|Redacted Context + Schema| LLM[Modular LLM Provider]
    CELERY -->|Persist Events & Investigations| PG
```

## Core Subsystems

1. **API Layer (`backend/app/api/v1/`)**: FastAPI routers enforcing JWT/cookie authentication and organization-level tenancy (`OrgContext`) via `app/api/deps.py`.
2. **Webhook Ingestion (`services/webhook_service.py`, `services/ingestion_service.py`)**: Verifies `X-Hub-Signature-256` HMAC signatures, deduplicates deliveries by `X-GitHub-Delivery`, records `processing_jobs`, and handles `workflow_run` / `workflow_job` completions, cancellations, and reruns.
3. **Log & Failure Intelligence (`services/log_processor.py`, `redactor.py`, `classifier.py`, `fingerprinter.py`)**:
   - Strips ANSI codes and bounds log excerpts.
   - Redacts credentials, tokens, JWTs, PEM keys, and database passwords before LLM transmission.
   - Classifies failures into 11 deterministic categories with line-level evidence.
   - Normalizes variable tokens (timestamps, UUIDs, SHAs, pod hashes, runner workspace paths) and generates SHA-256 fingerprints + token similarity matching.
4. **Modular AI Investigator (`services/ai/`)**: Supports `mock`, `openai`, `anthropic`, `gemini`, or `disabled`. Enforces strict JSON schema separation between `confirmed_facts` and `hypotheses`, validates cited log lines verbatim, and links `previous_successful_run_id` commits as temporal context (correlation != causation).
5. **Incident Reports (`services/report_service.py`)**: Generates structured Markdown and pure-Python `fpdf2` PDF reports.
6. **Frontend Dashboard (`frontend/src/`)**: Next.js App Router + Tailwind CSS + Recharts.

## Data Model Overview

All tenant-owned tables (`repositories`, `github_installations`, `workflow_runs`, `workflow_jobs`, `error_fingerprints`, `failure_events`, `investigations`, `incident_reports`, `processing_jobs`, `audit_logs`) include `organization_id` foreign keys and composite indexes.
