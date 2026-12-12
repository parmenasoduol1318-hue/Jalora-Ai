"""In-process provider health and transient-failure cooldowns."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from app.errors import ModelEmptyResponseError

_lock = threading.RLock()
_failures: dict[tuple[str, str], dict[str, Any]] = {}
_successes: dict[str, dict[str, Any]] = {}
_failure_counts: dict[tuple[str, str], int] = {}
_latencies_ms: dict[str, float] = {}
_RETRYABLE_STATUS_CODES = {
    400, 401, 402, 403, 404, 405, 408, 413, 429, 500, 502, 503, 504,
}


class ProviderRequestError(RuntimeError):
    """Sanitized HTTP failure from a model provider."""

    def __init__(
        self,
        provider: str,
        status_code: int,
        retry_after: str | None = None,
        model: str = "",
        failure_kind: str | None = None,
    ) -> None:
        self.provider = provider
        self.status_code = status_code
        self.retry_after = retry_after
        self.model = model
        self.failure_kind = failure_kind
        self.health_recorded = False
        super().__init__(f"{provider} API returned HTTP {status_code}.")


def is_retryable_provider_error(exc: Exception) -> bool:
    if isinstance(exc, ProviderRequestError):
        if exc.status_code == 400:
            return exc.failure_kind in {"context_window", "model_unavailable"}
        return exc.status_code in _RETRYABLE_STATUS_CODES
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _RETRYABLE_STATUS_CODES - {400}
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    return isinstance(exc, ModelEmptyResponseError)


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, min(float(value), 3600.0))
    except ValueError:
        try:
            target = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        return max(0.0, min((target - datetime.now(timezone.utc)).total_seconds(), 3600.0))


def _failure_key(
    provider: str, model: str, exc: Exception, status_code: int | None,
) -> tuple[str, str]:
    # Account-credit exhaustion blocks the provider, while model-specific
    # availability, context-window, and rate-limit failures can fall through
    # to another model on that provider.
    quota_exhausted = (
        isinstance(exc, ProviderRequestError)
        and exc.failure_kind == "quota_exhausted"
    )
    model_scoped_incomplete_stream = (
        isinstance(exc, ProviderRequestError)
        and exc.failure_kind == "incomplete_stream"
    )
    return provider, model if status_code in {400, 404, 413} or (
        status_code == 429 and not quota_exhausted
    ) or model_scoped_incomplete_stream else ""


def is_quota_exhaustion(exc: Exception) -> bool:
    if isinstance(exc, ProviderRequestError):
        return exc.status_code == 402 or exc.failure_kind == "quota_exhausted"
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 402
    return False


def _authentication_failure(exc: Exception) -> bool:
    if isinstance(exc, ProviderRequestError):
        return exc.status_code in {401, 403}
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {401, 403}
    return False


def record_failure(
    provider: str,
    model: str,
    exc: Exception,
    *,
    now: float | None = None,
) -> None:
    authentication_failure = _authentication_failure(exc)
    if not is_retryable_provider_error(exc) and not authentication_failure:
        return
    status_code = (
        exc.status_code if isinstance(exc, ProviderRequestError)
        else exc.response.status_code if isinstance(exc, httpx.HTTPStatusError)
        else None
    )
    key = _failure_key(provider, model, exc, status_code)
    instant = time.time() if now is None else now
    retry_after = (
        exc.retry_after if isinstance(exc, ProviderRequestError) else None
    )
    delay = _retry_after_seconds(retry_after)
    with _lock:
        failures = _failure_counts.get(key, 0) + 1
        _failure_counts[key] = failures
        if delay is None:
            base = (
                30.0 if authentication_failure
                else 60.0 if status_code in {402, 429}
                else 15.0
            )
            delay = min(base * (2 ** min(failures - 1, 4)), 300.0)
        _failures[key] = {
            "status": "cooldown",
            "error_code": f"HTTP_{status_code}" if status_code else type(exc).__name__,
            "cooldown_until": instant + delay,
            "last_failure_at": instant,
        }


def record_success(
    provider: str,
    model: str,
    *,
    now: float | None = None,
    duration_ms: float | None = None,
) -> None:
    instant = time.time() if now is None else now
    with _lock:
        _successes[provider] = {"status": "available", "last_success_at": instant}
        if duration_ms is not None and duration_ms >= 0:
            previous = _latencies_ms.get(provider)
            _latencies_ms[provider] = (
                duration_ms if previous is None
                else (previous * 0.7) + (duration_ms * 0.3)
            )
        _failures.pop((provider, model), None)
        _failures.pop((provider, ""), None)
        _failure_counts.pop((provider, model), None)
        _failure_counts.pop((provider, ""), None)


def is_cooling_down(provider: str, model: str, *, now: float | None = None) -> bool:
    instant = time.time() if now is None else now
    with _lock:
        for key in ((provider, model), (provider, "")):
            failure = _failures.get(key)
            if failure and failure["cooldown_until"] > instant:
                return True
            if failure:
                _failures.pop(key, None)
                _failure_counts.pop(key, None)
    return False


def snapshot(provider: str | None = None, *, now: float | None = None) -> dict[str, dict[str, Any]]:
    instant = time.time() if now is None else now
    with _lock:
        names = {
            name for name, _ in _failures
        } | set(_successes)
        if provider is not None:
            names &= {provider}
        result: dict[str, dict[str, Any]] = {}
        for name in sorted(names):
            failures = [
                value for (failure_provider, _), value in _failures.items()
                if failure_provider == name
            ]
            active = [value for value in failures if value["cooldown_until"] > instant]
            latest = max(
                failures,
                key=lambda value: value.get("last_failure_at", 0),
                default=None,
            )
            success = _successes.get(name, {})
            result[name] = {
                "status": "cooldown" if active else success.get("status", "unknown"),
                "error_code": latest.get("error_code") if latest else None,
                "cooldown_seconds": int(max(
                    (value["cooldown_until"] - instant for value in active),
                    default=0,
                )),
                "last_failure_at": latest.get("last_failure_at") if latest else None,
                "last_success_at": success.get("last_success_at"),
                "latency_ms": _latencies_ms.get(name),
            }
        return result


def reset() -> None:
    """Clear provider health state for deterministic tests."""
    with _lock:
        _failures.clear()
        _successes.clear()
        _failure_counts.clear()
        _latencies_ms.clear()
