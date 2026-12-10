# Local Development Guide

## Running Without Docker (SQLite / Local Services)

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

For quick local evaluation without PostgreSQL, set `DATABASE_URL=sqlite:///./deploylens_dev.db` and `MOCK_GITHUB_MODE=true` in `backend/.env`:
```powershell
uvicorn app.main:app --reload --port 8000
```

When using PostgreSQL, run migrations before starting Uvicorn:
```powershell
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 2. Celery Worker (optional locally; required for async queue)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
```
*(Note: `--pool=solo` is recommended for Celery on Windows.)*

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```

### 4. Replaying Sample Webhooks Locally
```powershell
cd backend
.\.venv\Scripts\python.exe tests\scripts\replay_webhook.py --event workflow_run
```
Pass `--delivery-id same-id-123` twice to test idempotent duplicate protection, and `--secret <GITHUB_WEBHOOK_SECRET>` to test HMAC-SHA256 verification.

## Running Tests & Quality Checks

```powershell
# Backend unit & integration tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v --cov=app

# Frontend typecheck, lint, and production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```
