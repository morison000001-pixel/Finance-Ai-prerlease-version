"""Quota and guardrail helpers for orchestrator Phase 5."""
from __future__ import annotations

import math
import os
import re
from pathlib import Path
from contextlib import contextmanager
from threading import Lock
from typing import Any, Dict, Iterator, List, Optional

from .intent_router import IntentResult
from .plan_builder import Plan
from .ml_filter import build_ml_filter_summary


class GuardrailViolation(RuntimeError):
    """Raised when a request breaches a configured guardrail."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.details = details or {}


_active_slots: Dict[str, int] = {}
_active_lock = Lock()


def _get_allowed_symbols() -> Optional[set[str]]:
    raw = os.getenv("AI_ALLOWED_SYMBOLS")
    if not raw:
        return None
    symbols = {token.strip().upper() for token in raw.split(",") if token.strip()}
    return symbols or None


_LOOKBACK_PATTERN = re.compile(r"^(?P<value>\d+)(?P<unit>[dwmy])$", re.IGNORECASE)
_UNIT_TO_DAYS = {
    "d": 1,
    "w": 7,
    "m": 30,
    "y": 365,
}


def _parse_lookback_to_days(value: str) -> Optional[int]:
    match = _LOOKBACK_PATTERN.match(value.strip())
    if not match:
        return None
    amount = int(match.group("value"))
    unit = match.group("unit").lower()
    factor = _UNIT_TO_DAYS.get(unit)
    if factor is None:
        return None
    return amount * factor


def _extract_plan_symbols(plan: Plan, intent: IntentResult) -> List[str]:
    symbols: List[str] = []
    if isinstance(intent.entities, dict):
        entity_symbol = intent.entities.get("symbol")
        if isinstance(entity_symbol, str):
            symbols.append(entity_symbol.upper())

    for job in getattr(plan, "jobs", []) or []:
        if not isinstance(job, dict):
            continue
        payload = job.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        symbol = payload.get("symbol")
        if isinstance(symbol, str):
            symbols.append(symbol.upper())
        dataset = payload.get("dataset")
        if not isinstance(dataset, dict):
            dataset = {}
        dataset_symbol = dataset.get("symbol")
        if isinstance(dataset_symbol, str):
            symbols.append(dataset_symbol.upper())

    return [sym for sym in symbols if sym]


def _extract_plan_lookbacks(plan: Plan, intent: IntentResult) -> List[str]:
    lookbacks: List[str] = []
    if isinstance(intent.entities, dict):
        entity_lookback = intent.entities.get("lookback")
        if isinstance(entity_lookback, str):
            lookbacks.append(entity_lookback)

    for job in getattr(plan, "jobs", []) or []:
        if not isinstance(job, dict):
            continue
        payload = job.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        dataset = payload.get("dataset")
        if not isinstance(dataset, dict):
            dataset = {}
        lookback = dataset.get("lookback")
        if isinstance(lookback, str):
            lookbacks.append(lookback)

    return lookbacks


def enforce_plan_policies(*, user_id: str, intent: IntentResult, plan: Plan) -> None:
    allowed = _get_allowed_symbols()
    if allowed:
        for symbol in _extract_plan_symbols(plan, intent):
            if symbol not in allowed:
                raise GuardrailViolation(
                    code="SymbolNotAllowed",
                    message=f"Symbol '{symbol}' is not permitted for user {user_id}",
                    status_code=403,
                    details={"symbol": symbol, "allowed": sorted(allowed)},
                )

    max_lookback_env = os.getenv("AI_MAX_LOOKBACK_DAYS", "365")
    try:
        max_lookback_days = int(max_lookback_env)
    except ValueError:
        max_lookback_days = 365

    if max_lookback_days > 0:
        for lookback in _extract_plan_lookbacks(plan, intent):
            days = _parse_lookback_to_days(lookback)
            if days is None:
                continue
            if days > max_lookback_days:
                raise GuardrailViolation(
                    code="LookbackTooLarge",
                    message=(
                        f"Requested lookback '{lookback}' exceeds the maximum of {max_lookback_days} days"
                    ),
                    status_code=422,
                    details={"requested": lookback, "limit_days": max_lookback_days},
                )

    _enforce_ml_filter_requirements(plan)


def _enforce_ml_filter_requirements(plan: Plan) -> None:
        jobs = getattr(plan, "jobs", []) or []
        if not jobs:
            return

        summary = build_ml_filter_summary()
        if not summary.get("ready", False):
            model_info = summary.get("model", {}) if isinstance(summary, dict) else {}
            raise GuardrailViolation(
                code="MlFilterUnavailable",
                message="Machine-learning trade filter unavailable; execution paused until the model is restored.",
                status_code=503,
                details={
                    "model_path": model_info.get("resolved_path") or model_info.get("path"),
                    "exists": model_info.get("exists"),
                },
            )

        tolerance = summary.get("threshold_tolerance", 0.0)
        recommended = summary.get("recommended_threshold")
        fallback_threshold = summary.get("threshold")
        min_allowed: Optional[float] = None
        for candidate in (recommended, fallback_threshold):
            if isinstance(candidate, (int, float)) and not math.isnan(candidate):
                min_allowed = max(0.01, candidate - tolerance)
                break

        model_info = summary.get("model", {}) if isinstance(summary, dict) else {}
        expected_path_raw = model_info.get("resolved_path") or model_info.get("path")
        expected_path = None
        if isinstance(expected_path_raw, str) and expected_path_raw:
            expected_path = Path(expected_path_raw).expanduser()

        for job in jobs:
            if not isinstance(job, dict):
                continue
            payload = job.get("payload")
            if not isinstance(payload, dict):
                continue
            ml_filter = payload.get("ml_filter")
            job_details = {
                "job_id": job.get("job_id"),
                "job_type": job.get("type"),
            }

            if not isinstance(ml_filter, dict):
                raise GuardrailViolation(
                    code="MlFilterMissing",
                    message="ML trade filter configuration is required for all generated jobs.",
                    status_code=409,
                    details=job_details,
                )

            if not ml_filter.get("enabled", True):
                raise GuardrailViolation(
                    code="MlFilterDisabled",
                    message="ML trade filter must remain enabled to satisfy execution guardrails.",
                    status_code=409,
                    details=job_details,
                )

            raw_threshold = ml_filter.get("threshold")
            try:
                threshold_value = float(raw_threshold)
            except (TypeError, ValueError):
                raise GuardrailViolation(
                    code="MlFilterThresholdInvalid",
                    message="ML trade filter threshold must be a numeric value between 0 and 1.",
                    status_code=409,
                    details={**job_details, "threshold": raw_threshold},
                )

            if not 0.0 < threshold_value < 1.0:
                raise GuardrailViolation(
                    code="MlFilterThresholdInvalid",
                    message="ML trade filter threshold must be between 0 and 1 (exclusive).",
                    status_code=409,
                    details={**job_details, "threshold": threshold_value},
                )

            if min_allowed is not None and threshold_value < min_allowed:
                raise GuardrailViolation(
                    code="MlFilterThresholdTooLow",
                    message="ML trade filter threshold is below the recommended safety floor.",
                    status_code=409,
                    details={**job_details, "threshold": threshold_value, "minimum": round(min_allowed, 4)},
                )

            model_path_raw = ml_filter.get("model_path")
            model_path: Optional[Path] = None
            if isinstance(model_path_raw, str) and model_path_raw.strip():
                model_path = Path(model_path_raw).expanduser()
            elif expected_path is not None:
                model_path = expected_path

            if model_path is not None and not model_path.exists():
                raise GuardrailViolation(
                    code="MlFilterModelMissing",
                    message="ML trade filter model file could not be located.",
                    status_code=503,
                    details={**job_details, "model_path": str(model_path)},
                )


def max_concurrent_executions() -> int:
    raw = os.getenv("AI_MAX_CONCURRENT_EXECUTIONS_PER_USER", "1")
    try:
        value = int(raw)
    except ValueError:
        value = 1
    return max(0, value)


@contextmanager
def acquire_execution_slot(user_id: str, limit: int) -> Iterator[None]:
    if limit <= 0:
        yield
        return

    with _active_lock:
        current = _active_slots.get(user_id, 0)
        if current >= limit:
            raise GuardrailViolation(
                code="ConcurrentLimitExceeded",
                message="Maximum concurrent executions reached for this user",
                status_code=429,
                details={"limit": limit, "user_id": user_id},
            )
        _active_slots[user_id] = current + 1

    try:
        yield
    finally:
        with _active_lock:
            remaining = _active_slots.get(user_id, 0) - 1
            if remaining <= 0:
                _active_slots.pop(user_id, None)
            else:
                _active_slots[user_id] = remaining


_DEFAULT_SIGNAL_DISCLAIMER = (
    "Trading digital assets carries significant risk. Past performance is not indicative of future results. "
    "Do not execute trades you do not fully understand."
)


def signal_disclaimer_text() -> str:
    return os.getenv("AI_SIGNAL_DISCLAIMER_TEXT", _DEFAULT_SIGNAL_DISCLAIMER)


def signal_disclaimer_required(intent: IntentResult, plan: Plan) -> bool:
    if intent.intent == "Signal":
        return True
    for job in getattr(plan, "jobs", []) or []:
        if isinstance(job, dict) and job.get("type") == "Signal":
            return True
    return False
