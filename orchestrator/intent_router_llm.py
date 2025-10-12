"""LLM-backed intent interpreter with guardrails and fallback heuristics."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional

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
            "and strategy names. Respond with compact JSON containing fields: "
            "intent (string), confidence (0-1 float), entities (object of strings), clarifications (array of objects)."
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
        return cls(get_normalised_intent(intent), clamp(confidence, 0.0, 1.0), entities, clarifications)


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


class IntentRouterLLM:
    """LLM client wrapper with safety checks and fallbacks."""

    def __init__(self, *, client: Optional[httpx.Client] = None) -> None:
        self._client = client or httpx.Client(timeout=15)
        self._endpoint = os.getenv("AI_INTENT_LLM_ENDPOINT")
        self._model = os.getenv("AI_INTENT_LLM_MODEL", "gpt-4o-mini")
        self._api_key = os.getenv("AI_INTENT_LLM_API_KEY")

    def enabled(self) -> bool:
        return bool(self._endpoint and self._api_key)

    def classify(self, prompt: str) -> Optional[LLMIntentResponse]:
        if not self.enabled():
            return None
        request_payload = {
            "model": self._model,
            "messages": LLMIntentRequest(prompt).to_messages(),
            "temperature": 0.1,
            "max_tokens": 400,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        response = self._client.post(self._endpoint, headers=headers, json=request_payload)
        response.raise_for_status()
        data = response.json()
        content = extract_content(data)
        if not content:
            return None
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        return LLMIntentResponse.from_json(parsed)


def extract_content(payload: Dict[str, Any]) -> Optional[str]:
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content.strip()
        return None