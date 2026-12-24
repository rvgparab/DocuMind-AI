"""Thread-safe in-memory sliding-window rate limiter for single-process deployment."""

from collections import deque
from dataclasses import dataclass
import math
import threading
import time

from fastapi import Depends, Request, status

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.core.exceptions import AppException
from app.models.user import User


@dataclass(frozen=True)
class RateLimitDecision:
    """Result of evaluating one request against a sliding-window bucket."""

    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class InMemorySlidingWindowRateLimiter:
    """Thread-safe sliding-window limiter using monotonic clocks and bounded memory."""

    def __init__(self, *, max_tracked_keys: int = 10000) -> None:
        self._lock = threading.Lock()
        self._windows: dict[tuple[str, str], deque[float]] = {}
        self._max_tracked_keys = max(100, max_tracked_keys)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (used in automated tests)."""
        with self._lock:
            self._windows.clear()

    def _prune_expired(self, cutoff: float) -> None:
        """Evict empty/stale buckets to prevent unbounded memory growth on 8 GB RAM."""
        expired_keys = [
            bucket_key
            for bucket_key, timestamps in self._windows.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for bucket_key in expired_keys:
            self._windows.pop(bucket_key, None)

        # If still at capacity under high-cardinality abuse, evict oldest buckets.
        if len(self._windows) >= self._max_tracked_keys:
            overflow = len(self._windows) - self._max_tracked_keys + 1
            for bucket_key in list(self._windows.keys())[:overflow]:
                self._windows.pop(bucket_key, None)

    def check(
        self,
        *,
        bucket: str,
        key: str,
        limit: int,
        window_seconds: int,
        now: float | None = None,
    ) -> RateLimitDecision:
        """Record an attempt if allowed, or report retry delay when limit is exceeded."""
        effective_limit = max(1, int(limit))
        effective_window = max(1, int(window_seconds))
        current_time = time.monotonic() if now is None else float(now)
        cutoff = current_time - effective_window
        bucket_key = (bucket, key)

        with self._lock:
            timestamps = self._windows.get(bucket_key)
            if timestamps is not None:
                while timestamps and timestamps[0] <= cutoff:
                    timestamps.popleft()
                if not timestamps:
                    self._windows.pop(bucket_key, None)
                    timestamps = None

            if timestamps is not None and len(timestamps) >= effective_limit:
                oldest = timestamps[0]
                retry_after = max(1, math.ceil((oldest + effective_window) - current_time))
                return RateLimitDecision(
                    allowed=False,
                    limit=effective_limit,
                    remaining=0,
                    retry_after_seconds=retry_after,
                )

            if timestamps is None:
                if len(self._windows) >= self._max_tracked_keys:
                    self._prune_expired(cutoff)
                timestamps = deque()
                self._windows[bucket_key] = timestamps

            timestamps.append(current_time)
            remaining = max(0, effective_limit - len(timestamps))
            return RateLimitDecision(
                allowed=True,
                limit=effective_limit,
                remaining=remaining,
                retry_after_seconds=0,
            )


rate_limiter = InMemorySlidingWindowRateLimiter()


def get_client_identifier(request: Request) -> str:
    """Resolve the direct socket client address (ignores unverified proxy headers)."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _enforce_limit(*, bucket: str, key: str, limit: int) -> None:
    if not settings.rate_limit_enabled:
        return

    decision = rate_limiter.check(
        bucket=bucket,
        key=key,
        limit=limit,
        window_seconds=settings.rate_limit_window_seconds,
    )
    if not decision.allowed:
        raise AppException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error_code="RATE_LIMIT_EXCEEDED",
            message="Too many requests. Please wait before trying again.",
            details={
                "bucket": bucket,
                "retry_after_seconds": decision.retry_after_seconds,
            },
            headers={"Retry-After": str(decision.retry_after_seconds)},
        )


def rate_limit_auth(request: Request) -> None:
    """Apply IP-based throttling on unauthenticated auth endpoints (/register, /login)."""
    _enforce_limit(
        bucket="auth",
        key=f"ip:{get_client_identifier(request)}",
        limit=settings.rate_limit_auth_requests,
    )


def rate_limit_upload(current_user: User = Depends(get_current_user)) -> None:
    """Apply per-user throttling on PDF uploads to protect sequential worker and storage."""
    _enforce_limit(
        bucket="upload",
        key=f"user:{current_user.id}",
        limit=settings.rate_limit_upload_requests,
    )


def rate_limit_chat(current_user: User = Depends(get_current_user)) -> None:
    """Apply per-user throttling on CPU-bound local LLM question-answering requests."""
    _enforce_limit(
        bucket="chat",
        key=f"user:{current_user.id}",
        limit=settings.rate_limit_chat_requests,
    )


def rate_limit_reports(current_user: User = Depends(get_current_user)) -> None:
    """Apply per-user throttling on multi-step CPU-bound research report creation."""
    _enforce_limit(
        bucket="reports",
        key=f"user:{current_user.id}",
        limit=settings.rate_limit_reports_requests,
    )
