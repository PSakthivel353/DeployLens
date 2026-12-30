# Cloud Deployment Guide (Render & Railway)

DeployLens consists of five components:
1. **PostgreSQL 16** (managed database)
2. **Redis 7** (broker + result backend + rate limiter)
3. **Backend API** (`infra/docker/backend.Dockerfile`, runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`)
4. **Celery Worker** (`infra/docker/worker.Dockerfile`, runs `celery -A app.workers.celery_app:celery_app worker --loglevel=info`) — *required only for live async GitHub webhook ingestion; not required for Mock/Demo MVP mode*
5. **Frontend Web** (`infra/docker/frontend.Dockerfile`, requires `NEXT_PUBLIC_API_URL` at **build time**)

---

## Option 1: Render (Free Tier MVP)

> **Free-tier note:** Render's free tier supports `web` services, PostgreSQL (`plan: free`), and Redis (`plan: free`), but **does not include free Background Workers**. In `render.yaml`, `MOCK_GITHUB_MODE=true` and `SEED_DEMO_DATA_ON_STARTUP=true` are enabled so the MVP demo works out of the box without a worker. Free web services sleep after 15 minutes of inactivity (~30–60s cold start on first request).

1. Push this repository to GitHub (`.env` is gitignored).
2. In Render Dashboard: **New + → Blueprint**, select your repo (Render automatically reads `infra/deploy/render.yaml` if selected, or `render.yaml` if moved/linked).
3. When prompted for `sync: false` variables:
   - Leave `CORS_ORIGINS`, `FRONTEND_URL`, and `NEXT_PUBLIC_API_URL` as placeholders for the initial deploy, or set them once Render assigns your URLs:
     - On **deploylens-backend**:
       - `CORS_ORIGINS=https://<your-frontend>.onrender.com`
       - `FRONTEND_URL=https://<your-frontend>.onrender.com`
     - On **deploylens-frontend**:
       - `NEXT_PUBLIC_API_URL=https://<your-backend>.onrender.com`
4. **Important:** After setting `NEXT_PUBLIC_API_URL` on `deploylens-frontend`, trigger **Manual Deploy → Clear build cache & deploy** on `deploylens-frontend` so Next.js bakes the backend URL into the client bundle.
5. Open `https://<your-frontend>.onrender.com/login` and sign in with:
   - **Email:** `demo@deploylens.dev`
   - **Password:** `DemoPassword123!`

---

## Option 2: Railway (Free Trial / Hobby Tier — Supports Full Stack + Worker)

Railway's free trial ($5 credit) supports **all 5 services**, including the Celery worker.

1. Push this repository to GitHub.
2. In Railway: **New Project → Deploy from GitHub repo**.
3. Add **PostgreSQL** and **Redis** databases in the same Railway project (`+ New → Database`).
4. Add three services from the same GitHub repo, setting each service's **Dockerfile Path** in **Settings → Build**:
   - **Backend (`deploylens-backend`)**: `infra/docker/backend.Dockerfile`
     - Generate a public domain in **Settings → Networking** (e.g. `https://backend-xxxx.up.railway.app`).
     - Set environment variables:
       - `DATABASE_URL=${{Postgres.DATABASE_URL}}`
       - `REDIS_URL=${{Redis.REDIS_URL}}`
       - `CELERY_BROKER_URL=${{Redis.REDIS_URL}}`
       - `CELERY_RESULT_BACKEND=${{Redis.REDIS_URL}}`
       - `SECRET_KEY=<generate 48+ random chars>`
       - `ENCRYPTION_KEY=<generate valid Fernet key>`
       - `ENVIRONMENT=production`
       - `COOKIE_SECURE=true`
       - `MOCK_GITHUB_MODE=true`
       - `SEED_DEMO_DATA_ON_STARTUP=true`
       - `LLM_PROVIDER=mock`
       - `CORS_ORIGINS=https://<your-frontend-domain>.up.railway.app`
       - `FRONTEND_URL=https://<your-frontend-domain>.up.railway.app`
   - **Worker (`deploylens-worker`)** *(optional for mock mode, required for real webhooks)*: `infra/docker/worker.Dockerfile`
     - Set the same `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `SECRET_KEY`, `ENCRYPTION_KEY`, `ENVIRONMENT=production`, `MOCK_GITHUB_MODE=true`, `LLM_PROVIDER=mock`.
   - **Frontend (`deploylens-frontend`)**: `infra/docker/frontend.Dockerfile`
     - Generate a public domain in **Settings → Networking**.
     - Set environment variable:
       - `NEXT_PUBLIC_API_URL=https://<your-backend-domain>.up.railway.app`
     - Redeploy the frontend after setting `NEXT_PUBLIC_API_URL` so Next.js bakes it during `npm run build`.

---

## Switching from Mock Mode to Live GitHub + AI (Optional)

When ready to connect a real GitHub App and LLM:
1. Set `MOCK_GITHUB_MODE=false` and `SEED_DEMO_DATA_ON_STARTUP=false` on Backend & Worker.
2. Add `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY`, and `GITHUB_WEBHOOK_SECRET`.
3. Set `LLM_PROVIDER` (`openai`, `anthropic`, or `gemini`) and the matching API key.
4. Point your GitHub App Webhook URL to `https://<your-backend-domain>/api/v1/webhooks/github`.
5. Verify `GET https://<your-backend-domain>/api/v1/health/ready` returns `database: up` and `redis: up`.
