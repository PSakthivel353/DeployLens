"""Redis-backed sliding-window rate limiter with safe in-memory fallback."""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """Rate limiter supporting Redis with graceful fallback if Redis is unavailable."""

    def __init__(self) -> None:
        self._local_buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._redis_client = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis_client
        self._redis_checked = True
        try:
            import redis

            client = redis.from_url(get_settings().redis_url, socket_connect_timeout=0.5)
            client.ping()
            self._redis_client = client
        except Exception:
            self._redis_client = None
        return self._redis_client

    def check(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.time()
        client = self._get_redis()
        if client is not None:
            try:
                redis_key = f"rl:{key}:{int(now // window_seconds)}"
                count = client.incr(redis_key)
                if count == 1:
                    client.expire(redis_key, window_seconds + 2)
                if count > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please retry shortly.",
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("Redis rate limit fallback triggered: %s", exc)

        # In-memory fallback
        with self._lock:
            bucket = self._local_buckets[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please retry shortly.",
                )
            bucket.append(now)


rate_limiter = RateLimiter()


def rate_limit_dependency(scope: str, limit: int | None = None, window_seconds: int = 60):
    """FastAPI dependency enforcing rate limits per client IP and scope."""

    def _dep(request: Request) -> None:
        max_reqs = limit or get_settings().rate_limit_per_minute
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check(f"{scope}:{client_ip}", max_reqs, window_seconds)

    return _dep
