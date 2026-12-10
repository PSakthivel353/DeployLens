# Cloud Deployment Guide (Render / Railway / Fly.io)

DeployLens is structured as a modular monolith with four runtime processes:

1. **PostgreSQL 16** (managed database)
2. **Redis 7** (broker + result backend + rate limiter)
3. **Backend API** (`infra/docker/backend.Dockerfile`, run `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`)
4. **Celery Worker** (`infra/docker/worker.Dockerfile`, run `celery -A app.workers.celery_app:celery_app worker --loglevel=info`)
5. **Frontend Web** (`infra/docker/frontend.Dockerfile`, set `NEXT_PUBLIC_API_URL=https://api.yourdomain.com`)

## Required Production Environment Variables

- `ENVIRONMENT=production`
- `COOKIE_SECURE=true`
- `SECRET_KEY` (48+ random bytes)
- `ENCRYPTION_KEY` (valid 32-byte URL-safe base64 Fernet key)
- `CORS_ORIGINS=https://app.yourdomain.com`
- `MOCK_GITHUB_MODE=false`
- `SEED_DEMO_DATA_ON_STARTUP=false`
- `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY`, `GITHUB_WEBHOOK_SECRET`
- `LLM_PROVIDER` (`openai`, `anthropic`, `gemini`, or `disabled`) and corresponding provider API key

## Post-Deploy Verification

1. Verify `GET https://api.yourdomain.com/api/v1/health/ready` reports `database: up` and `redis: up`.
2. Update your GitHub App webhook URL to `https://api.yourdomain.com/api/v1/webhooks/github`.
3. Deliver a test `ping` webhook from GitHub App settings and confirm `202 Accepted`.
