from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.exceptions import ContextDeskError


class RateLimitExceededError(ContextDeskError):
    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__("Rate limit exceeded", status_code=429)


@dataclass
class RateLimitBucket:
    count: int
    reset_at: datetime


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, RateLimitBucket] = {}

    async def check(self, *, key: str, limit: int, window_seconds: int) -> None:
        now = datetime.now(UTC)
        bucket = self._buckets.get(key)
        if bucket is None or bucket.reset_at <= now:
            self._buckets[key] = RateLimitBucket(
                count=1,
                reset_at=now + timedelta(seconds=window_seconds),
            )
            return
        if bucket.count >= limit:
            retry_after = max(int((bucket.reset_at - now).total_seconds()), 1)
            raise RateLimitExceededError(retry_after)
        bucket.count += 1


rate_limiter = InMemoryRateLimiter()
