"""HTTP client for interacting with the ta4j-service catalog endpoints."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import requests

DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_BASE_URL = "http://localhost:8085"


class Ta4jServiceError(RuntimeError):
    """Raised when the ta4j-service cannot be reached or returns an error."""


@dataclass(slots=True)
class CatalogQuery:
    category: Optional[str] = None
    availability: Optional[str] = None
    timeframe: Optional[str] = None
    search: Optional[str] = None
    include_all_strategies: bool = False

    def to_params(self) -> Dict[str, str]:
        params: Dict[str, str] = {}
        if self.category:
            params["category"] = self.category
        if self.availability:
            params["availability"] = self.availability
        if self.timeframe:
            params["timeframe"] = self.timeframe
        if self.search:
            params["search"] = self.search
        if self.include_all_strategies:
            params["includeAllStrategies"] = "true"
        return params


@dataclass(slots=True)
class SignalExecutionRequestPayload:
    indicator_id: str
    timeframe: str
    symbol: str
    parameters: Dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "indicatorId": self.indicator_id,
            "timeframe": self.timeframe,
            "symbol": self.symbol,
        }
        if self.parameters:
            payload["parameters"] = self.parameters
        return payload


@dataclass(slots=True)
class SignalExecutionResponsePayload:
    job_id: str
    status: str


def _resolve_base_url(base_url: Optional[str] = None) -> str:
    url = base_url or os.getenv("TA4J_SERVICE_URL") or DEFAULT_BASE_URL
    return url.rstrip("/")


def fetch_indicator_catalog(
    *,
    query: Optional[CatalogQuery] = None,
    base_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """Fetch the indicator explorer snapshot from ta4j-service.

    Args:
        query: Optional :class:`CatalogQuery` with server-side filters.
        base_url: Override the ta4j-service base URL (falls back to ``TA4J_SERVICE_URL`` env).
        timeout: Request timeout in seconds (defaults to ``DEFAULT_TIMEOUT_SECONDS``).
    Returns:
        Parsed JSON payload as a dictionary compatible with the frontend contract.
    Raises:
        Ta4jServiceError: If the endpoint cannot be reached or returns an error response.
    """

    resolved_url = f"{_resolve_base_url(base_url)}/catalog/indicators"
    params = query.to_params() if query else {}
    request_timeout = timeout or DEFAULT_TIMEOUT_SECONDS

    try:
        response = requests.get(resolved_url, params=params, timeout=request_timeout)
    except requests.RequestException as exc:  # pragma: no cover - network error path
        raise Ta4jServiceError(f"Failed to reach ta4j-service at {resolved_url}: {exc}") from exc

    if response.status_code >= 400:
        detail = response.text.strip() or response.reason
        raise Ta4jServiceError(
            f"ta4j-service responded with HTTP {response.status_code}: {detail}"
        )

    try:
        payload = response.json()
    except ValueError as exc:  # pragma: no cover - invalid JSON path
        raise Ta4jServiceError("ta4j-service returned invalid JSON payload") from exc

    if not isinstance(payload, dict):  # pragma: no cover - schema guard
        raise Ta4jServiceError("Unexpected ta4j-service response structure")

    return payload


def request_signal_execution(
    request: SignalExecutionRequestPayload,
    *,
    base_url: Optional[str] = None,
    timeout: Optional[float] = None,
) -> SignalExecutionResponsePayload:
    """Submit a signal execution request to ta4j-service."""

    resolved_url = f"{_resolve_base_url(base_url)}/signals/execute"
    request_timeout = timeout or DEFAULT_TIMEOUT_SECONDS

    try:
        response = requests.post(
            resolved_url,
            json=request.to_json(),
            timeout=request_timeout,
        )
    except requests.RequestException as exc:  # pragma: no cover - network error path
        raise Ta4jServiceError(f"Failed to reach ta4j-service at {resolved_url}: {exc}") from exc

    if response.status_code >= 400:
        detail = response.text.strip() or response.reason
        raise Ta4jServiceError(
            f"ta4j-service responded with HTTP {response.status_code}: {detail}"
        )

    try:
        payload = response.json()
    except ValueError as exc:  # pragma: no cover - invalid JSON path
        raise Ta4jServiceError("ta4j-service returned invalid JSON payload") from exc

    if not isinstance(payload, dict):  # pragma: no cover - schema guard
        raise Ta4jServiceError("Unexpected ta4j-service response structure")

    job_id = payload.get("jobId") or payload.get("job_id")
    status = payload.get("status")
    if not job_id or not status:
        raise Ta4jServiceError("ta4j-service response missing jobId or status")

    return SignalExecutionResponsePayload(job_id=str(job_id), status=str(status))
