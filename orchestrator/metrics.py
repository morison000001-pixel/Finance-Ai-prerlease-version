"""Prometheus metrics instrumentation helpers for the orchestrator."""
from __future__ import annotations

import inspect
import time
from functools import wraps
from typing import Callable, Dict

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

_REGISTRY = CollectorRegistry()

_PROMPT_REQUESTS = Counter(
    "orchestrator_prompt_requests_total",
    "Total prompt orchestrations processed by the service.",
    registry=_REGISTRY,
    labelnames=("execute",),
)

_PROMPT_FAILURES = Counter(
    "orchestrator_prompt_failures_total",
    "Total prompt orchestrations that raised an exception.",
    registry=_REGISTRY,
    labelnames=("type",),
)

_PROMPT_DURATION = Histogram(
    "orchestrator_prompt_duration_seconds",
    "Observed orchestration duration in seconds.",
    registry=_REGISTRY,
    labelnames=("execute",),
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0),
)

_GUARDRAIL_VIOLATIONS = Counter(
    "orchestrator_guardrail_violations_total",
    "Guardrail violations raised when enforcing policies.",
    registry=_REGISTRY,
    labelnames=("code",),
)

_MARKET_PULSE_FRESHNESS = Gauge(
    "orchestrator_market_pulse_freshness_seconds",
    "How stale the latest market pulse snapshot is in seconds.",
    registry=_REGISTRY,
)


def _bool_label(flag: bool) -> str:
    return "true" if flag else "false"


def prompt_started(execute: bool) -> float:
    label = _bool_label(execute)
    _PROMPT_REQUESTS.labels(execute=label).inc()
    return time.perf_counter()


def prompt_finished(execute: bool, started_at: float, exc: BaseException | None = None) -> None:
    label = _bool_label(execute)
    elapsed = max(0.0, time.perf_counter() - started_at)
    _PROMPT_DURATION.labels(execute=label).observe(elapsed)
    if exc is not None:
        _PROMPT_FAILURES.labels(type=exc.__class__.__name__).inc()


def record_guardrail_violation(code: str) -> None:
    _GUARDRAIL_VIOLATIONS.labels(code=code or "unknown").inc()


def record_market_pulse_freshness(seconds: int) -> None:
    _MARKET_PULSE_FRESHNESS.set(float(max(seconds, 0)))


def export_metrics() -> bytes:
    """Return Prometheus exposition payload for the orchestrator metrics."""

    return generate_latest(_REGISTRY)


def get_registry() -> CollectorRegistry:
    return _REGISTRY


def instrument_prompt(func: Callable[..., Dict[str, object]]) -> Callable[..., Dict[str, object]]:
    """Decorator capturing prompt metrics counts, latency, and guardrail violations."""

    signature = inspect.signature(func)

    @wraps(func)
    def wrapper(*args, **kwargs):
        bound = signature.bind_partial(*args, **kwargs)
        execute_flag = bool(bound.arguments.get("execute", False))
        started_at = prompt_started(execute_flag)
        caught: BaseException | None = None
        try:
            return func(*args, **kwargs)
        except Exception as error:  # pragma: no cover - instrumentation shouldn't drop errors
            caught = error
            try:
                from .guardrails import GuardrailViolation  # type: ignore
            except Exception:  # pragma: no cover - defensive import guard
                GuardrailViolation = None  # type: ignore[assignment]
            if GuardrailViolation and isinstance(error, GuardrailViolation):  # type: ignore[arg-type]
                record_guardrail_violation(getattr(error, "code", "unknown"))
            raise
        finally:
            prompt_finished(execute_flag, started_at, caught)

    return wrapper