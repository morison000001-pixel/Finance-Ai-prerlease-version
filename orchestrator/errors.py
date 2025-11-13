"""Reusable API error helpers and taxonomy mapping."""
from __future__ import annotations

import re
from typing import Any, Dict, NoReturn, Optional

from fastapi import HTTPException

from .guardrails import GuardrailViolation


_GUARDRAIL_CODE_MAP: Dict[str, str] = {
    "SymbolNotAllowed": "GUARDRAIL_SYMBOL_NOT_ALLOWED",
    "LookbackTooLarge": "GUARDRAIL_LOOKBACK_TOO_LARGE",
    "MlFilterUnavailable": "GUARDRAIL_ML_FILTER_UNAVAILABLE",
    "MlFilterMissing": "GUARDRAIL_ML_FILTER_MISSING",
    "MlFilterDisabled": "GUARDRAIL_ML_FILTER_DISABLED",
    "MlFilterThresholdInvalid": "GUARDRAIL_ML_FILTER_THRESHOLD_INVALID",
    "MlFilterThresholdTooLow": "GUARDRAIL_ML_FILTER_THRESHOLD_TOO_LOW",
    "MlFilterModelMissing": "GUARDRAIL_ML_FILTER_MODEL_MISSING",
    "ConcurrentLimitExceeded": "GUARDRAIL_CONCURRENT_LIMIT_EXCEEDED",
    "SignalDisclaimerRequired": "GUARDRAIL_DISCLAIMER_REQUIRED",
}


def _camel_to_kebab(name: str) -> str:
    pattern = re.compile(r"(?<!^)(?=[A-Z])")
    return pattern.sub("_", name).upper()


def canonical_guardrail_code(raw_code: Optional[str]) -> str:
    if not raw_code:
        return "GUARDRAIL_UNKNOWN"
    if raw_code in _GUARDRAIL_CODE_MAP:
        return _GUARDRAIL_CODE_MAP[raw_code]
    return f"GUARDRAIL_{_camel_to_kebab(raw_code)}"


def make_error_detail(code: str, message: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "code": code,
        "message": message,
    }
    if details:
        payload["details"] = details
    return payload


def make_error_response(detail: Dict[str, Any]) -> Dict[str, Any]:
    response = {"error": detail}
    return response


def coerce_error_detail(
    detail: Any,
    *,
    default_code: str = "API_ERROR",
    default_message: str = "An unexpected error occurred.",
) -> Dict[str, Any]:
    if isinstance(detail, dict):
        code = str(detail.get("code") or default_code)
        message = str(detail.get("message") or default_message)
        payload = {
            "code": code,
            "message": message,
        }
        if detail.get("details") is not None:
            payload["details"] = detail.get("details")
        return payload
    if isinstance(detail, str):
        sanitized = detail.strip()
        return {
            "code": default_code,
            "message": sanitized or default_message,
        }
    payload = {
        "code": default_code,
        "message": default_message,
    }
    if detail is not None:
        payload["details"] = detail
    return payload


def raise_http_error(
    status_code: int,
    code: str,
    message: str,
    *,
    details: Optional[Dict[str, Any]] = None,
    cause: Optional[BaseException] = None,
) -> NoReturn:
    detail = make_error_detail(code, message, details)
    if cause is not None:
        raise HTTPException(status_code=status_code, detail=detail) from cause
    raise HTTPException(status_code=status_code, detail=detail)


def guardrail_error_detail(exc: GuardrailViolation) -> Dict[str, Any]:
    code = canonical_guardrail_code(exc.code)
    details = exc.details if isinstance(exc.details, dict) and exc.details else None
    return make_error_detail(code, str(exc), details)
