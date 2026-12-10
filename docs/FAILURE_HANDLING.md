# Reliability & Failure Handling

DeployLens is engineered to degrade gracefully when external APIs, workers, or AI providers experience outages.

## Handled Real-World Failure Scenarios

| Scenario | Handling & Recovery Strategy |
| :--- | :--- |
| **GitHub API rate limits (403/429)** | `GitHubAppClient` honors `Retry-After` headers and applies exponential backoff + jitter. If retries exhaust, `ProcessingJob` is marked `failed` with the error message and can be retried safely from Settings. |
| **GitHub API downtime / timeouts** | Bounded HTTP timeouts (`20s`) with retries; Celery tasks retry up to 4 times with exponential backoff and jitter. |
| **Webhook retries & duplicate deliveries** | `webhook_events.delivery_id` has a unique DB constraint (`X-GitHub-Delivery`). Duplicate deliveries return `202` with `duplicate: true` without re-processing. |
| **Missing, incomplete, or expired logs (404/410)** | `fetch_job_logs` records `log_fetch_status = "expired"` or `"unavailable"`. Workflow run, job, and failure classification metadata are still preserved. |
| **Very large log files** | Downloads are capped by `MAX_LOG_BYTES_PER_JOB` (default 5 MB); oversized logs keep the tail and mark `log_truncated = true`. |
| **Redis / Celery worker downtime** | Rate limiter falls back to an in-memory sliding window. Webhook ingestion checks broker reachability quickly and processes inline if Redis is unreachable locally, or records `ProcessingJob` for retry. |
| **Database connection failures** | Connection pool uses `pool_pre_ping=True`; `/api/v1/health/ready` reports `database: down` for orchestrator readiness probes. |
| **AI provider outages, rate limits, or malformed JSON** | `generate_and_store_investigation` catches provider/schema errors and saves `Investigation(status="failed", error_message=...)`. Users can still view logs, classification, and fingerprints, and click **Regenerate**. |
| **Invalid or expired GitHub credentials** | `GitHubAppClient` refreshes cached installation tokens 2 minutes before expiry; invalid credentials raise `GitHubAuthError` without retrying indefinitely. |
| **Workflow rerun multiple times** | `workflow_runs` keys uniquely on `(repository_id, github_run_id, attempt)`. When a later rerun succeeds for the same commit/workflow, prior `FailureEvent.rerun_succeeded` is updated to `true`. |
| **Worker restart mid-task** | Celery uses `task_acks_late=True` and `task_reject_on_worker_lost=True`, plus `task_soft_time_limit=120s` / `task_time_limit=180s`. |
