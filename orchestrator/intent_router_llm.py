"""LLM-backed intent interpreter with guardrails and fallback heuristics."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx


@dataclass(slots=True)
class LLMIntentRequest:
    prompt: str
    locale: str = "fa-IR"

    def to_messages(self) -> list[dict[str, str]]:
        system = (
            "You are an intent classification assistant for a trading copilot. "
            "Identify the user's primary intent among: Backtest, Signal, Scan, HoldAdvice, Unknown. "
            "Extract any mentioned symbol (like BTCUSDT), timeframe (e.g. 1h), lookback (e.g. 30d), "
            "and strategy names. Respond ONLY with JSON containing: intent (string), confidence (0-1 float), "
            "entities (object of strings), clarifications (array of objects)."
        )
        user = self.prompt
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]


@dataclass(slots=True)
class LLMIntentResponse:
    intent: str
    confidence: float
    entities: Dict[str, Any]
    clarifications: list[Dict[str, Any]]

    @classmethod
    def from_json(cls, payload: Dict[str, Any]) -> "LLMIntentResponse":
        intent = str(payload.get("intent") or "Unknown")
        try:
            confidence = float(payload.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        entities = payload.get("entities")
        if not isinstance(entities, dict):
            entities = {}
        clarifications = payload.get("clarifications")
        if not isinstance(clarifications, list):
            clarifications = []
        return cls(
            intent=get_normalised_intent(intent),
            confidence=clamp(confidence, 0.0, 1.0),
            entities=_sanitise_entities(entities),
            clarifications=_sanitise_clarifications(clarifications),
        )


def get_normalised_intent(intent: str) -> str:
    value = intent.strip().lower()
    mapping = {
        "backtest": "Backtest",
        "signal": "Signal",
        "scan": "Scan",
        "hold": "HoldAdvice",
        "holdadvice": "HoldAdvice",
        "hold_advice": "HoldAdvice",
    }
    return mapping.get(value, intent.title()) if value else "Unknown"


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _sanitise_entities(entities: Dict[str, Any]) -> Dict[str, str]:
    sanitized: Dict[str, str] = {}
    for key, value in entities.items():
        if value is None:
            continue
        if isinstance(value, (int, float, bool)):
            sanitized[str(key)] = str(value)
        elif isinstance(value, str):
            sanitized[str(key)] = value.strip()
    return {k: v for k, v in sanitized.items() if v}


def _sanitise_clarifications(items: List[Any]) -> list[Dict[str, Any]]:
    cleaned: list[Dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            cleaned.append({str(k): v for k, v in item.items()})
    return cleaned


ALLOWED_INTENTS = {"Backtest", "Signal", "Scan", "HoldAdvice", "Unknown"}


class IntentRouterLLM:
    """LLM client wrapper with validation and self-check retries."""

    def __init__(self, *, client: Optional[httpx.Client] = None, max_attempts: int = 2) -> None:
        self._client = client or httpx.Client(timeout=15)
        self._endpoint = os.getenv("AI_INTENT_LLM_ENDPOINT")
        self._model = os.getenv("AI_INTENT_LLM_MODEL", "gpt-4o-mini")
        self._api_key = os.getenv("AI_INTENT_LLM_API_KEY")
        self._max_attempts = max(1, max_attempts)
        self._accept_confidence = float(os.getenv("AI_INTENT_LLM_ACCEPT_CONFIDENCE", "0.55"))
        self._return_floor_confidence = float(os.getenv("AI_INTENT_LLM_RETURN_FLOOR", "0.35"))

    def enabled(self) -> bool:
        return bool(self._endpoint and self._api_key)

    def classify(self, prompt: str) -> Optional[LLMIntentResponse]:
        if not self.enabled():
            return None

        messages = LLMIntentRequest(prompt).to_messages()
        headers = self._build_headers()

        last_candidate: Optional[LLMIntentResponse] = None
        last_content: Optional[str] = None
        last_reason: Optional[str] = None

        for attempt in range(self._max_attempts):
            payload = self._build_request(messages)
            data = self._post(payload, headers)
            content = extract_content(data)
            last_content = content

            parsed = self._parse_content(content)
            if parsed is None:
                last_reason = "Invalid JSON payload"
                messages = self._build_followup_messages(prompt, last_content, last_reason)
                continue

            candidate = LLMIntentResponse.from_json(parsed)
            if not self._is_supported_intent(candidate.intent):
                last_candidate = None
                last_reason = "Unsupported intent label"
                messages = self._build_followup_messages(prompt, last_content, last_reason)
                continue

            if self._should_accept(candidate):
                return candidate

            last_candidate = candidate
            last_reason = self._derive_retry_reason(candidate)
            messages = self._build_followup_messages(prompt, last_content, last_reason)

        if last_candidate and last_candidate.confidence >= self._return_floor_confidence:
            return last_candidate
        return None

    def _build_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _build_request(self, messages: list[dict[str, str]]) -> Dict[str, Any]:
        return {
            "model": self._model,
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": 400,
        }

    def _post(self, payload: Dict[str, Any], headers: Dict[str, str]) -> Dict[str, Any]:
        response = self._client.post(self._endpoint, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()

    def _parse_content(self, content: Optional[str]) -> Optional[Dict[str, Any]]:
        if not content:
            return None
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        return parsed

    def _should_accept(self, candidate: LLMIntentResponse) -> bool:
        if candidate.intent == "Unknown":
            return False
        if candidate.confidence < self._accept_confidence:
            return False
        if not candidate.entities.get("symbol") and not candidate.entities.get("timeframe"):
            return False
        return True

    def _derive_retry_reason(self, candidate: LLMIntentResponse) -> str:
        missing: List[str] = []
        if not candidate.entities.get("symbol"):
            missing.append("symbol (e.g. BTCUSDT)")
        if not candidate.entities.get("timeframe"):
            missing.append("timeframe (e.g. 1h)")
        if candidate.confidence < self._accept_confidence:
            missing.append(f"confidence >= {self._accept_confidence:.2f}")
        if not missing:
            return "Ensure response includes required trading metadata."
        return "Please include " + ", ".join(missing) + "."

    def _build_followup_messages(
        self,
        prompt: str,
        previous_content: Optional[str],
        reason: Optional[str],
    ) -> list[dict[str, str]]:
        base = LLMIntentRequest(prompt).to_messages()
        if previous_content:
            base.append({"role": "assistant", "content": previous_content})
        instruction = (
            "Reclassify the prompt. Use only these intents: Backtest, Signal, Scan, HoldAdvice, Unknown. "
            "Return strictly valid JSON. "
        )
        if reason:
            instruction += f"Fix the previous issue: {reason} "
        instruction += (
            "Populate entities with strings for symbol/timeframe/lookback when present. "
            "If unavailable, add a clarifications array asking for them." 
        )
        base.append({"role": "user", "content": instruction})
        return base

    def _is_supported_intent(self, intent: str) -> bool:
        return intent in ALLOWED_INTENTS


def extract_content(payload: Dict[str, Any]) -> Optional[str]:
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
        return None