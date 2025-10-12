"""Rule-based intent router for trading prompts.

This module is a lightweight placeholder until an LLM-based interpreter is
integrated. It covers common prompt patterns described in the roadmap (backtest,
signal request, market scan, hold advice) and extracts key entities so the
execution planner can schedule the right jobs.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional
from time import monotonic

from .intent_router_llm import IntentRouterLLM, LLMIntentResponse
from .intent_telemetry import log_intent_decision


_INTENT_KEYWORDS = {
    "Backtest": [
        r"\bbacktest\b",
        r"\bبک\s*تست\b",
        r"\bمحاسبه\s+بک\s*تست\b",
    ],
    "Signal": [
        r"\bسیگنال\b",
        r"\bsignal\b",
        r"\bentry\b",
    ],
    "Scan": [
        r"\bbest\s+opportunit",
        r"\bاسکن\b",
        r"\bopportunity\b",
    ],
    "HoldAdvice": [
        r"\bhold\b",
        r"\bهولد\b",
        r"\bسرمایه\b",
    ],
}

_SYMBOL_PATTERN = re.compile(r"\b([A-Z]{2,10})(USDT|USD|BTC|ETH)\b")
_TIMEFRAME_PATTERN = re.compile(r"\b(\d+)(m|h|d|w)\b", re.IGNORECASE)
_LOOKBACK_PATTERN = re.compile(r"\b(\d+)(day|d|week|w|month|m|year|y)\b", re.IGNORECASE)
_STRATEGY_PATTERN = re.compile(r"strategy\s+([\w-]+)|استراتژی\s+(\w+)", re.IGNORECASE)


@dataclass
class IntentResult:
    intent: str
    confidence: float
    entities: Dict[str, object] = field(default_factory=dict)
    clarifications: list[dict] = field(default_factory=list)
    prompt: str | None = None


def classify_intent(prompt: str) -> str:
    normalized = prompt.lower()
    for intent, patterns in _INTENT_KEYWORDS.items():
        if any(re.search(pattern, normalized) for pattern in patterns):
            return intent
    # Fallback heuristics
    if "backtest" in normalized or "بک" in normalized:
        return "Backtest"
    if "signal" in normalized or "سیگنال" in normalized:
        return "Signal"
    if "hold" in normalized or "هولد" in normalized:
        return "HoldAdvice"
    return "Unknown"


def extract_entities(prompt: str) -> Dict[str, object]:
    entities: Dict[str, object] = {}

    symbol = _extract_symbol(prompt)
    if symbol:
        entities["symbol"] = symbol

    lookback = _extract_lookback(prompt)

    timeframes = _extract_timeframes(prompt)
    if lookback:
        timeframes = [tf for tf in timeframes if tf.lower() != lookback.lower()]
    if timeframes:
        entities["timeframe"] = timeframes[0]
        if len(timeframes) > 1:
            entities["timeframes"] = timeframes

    if lookback:
        entities["lookback"] = lookback

    strategy = _extract_strategy(prompt)
    if strategy:
        entities["strategy"] = strategy

    return entities


def _extract_symbol(prompt: str) -> Optional[str]:
    match = _SYMBOL_PATTERN.search(prompt.upper())
    if match:
        return "".join(match.groups())
    return None


def _extract_timeframes(prompt: str) -> list[str]:
    matches = _TIMEFRAME_PATTERN.findall(prompt)
    if not matches:
        return []
    seen: set[str] = set()
    ordered: list[str] = []
    for value, unit in matches:
        timeframe = f"{value}{unit}".lower()
        if timeframe not in seen:
            seen.add(timeframe)
            ordered.append(timeframe)
    return ordered


def _extract_timeframe(prompt: str) -> Optional[str]:
    timeframes = _extract_timeframes(prompt)
    if timeframes:
        return timeframes[0]
    return None


def _extract_lookback(prompt: str) -> Optional[str]:
    match = _LOOKBACK_PATTERN.search(prompt)
    if not match:
        return None
    value, unit = match.groups()
    unit = unit.lower()
    unit = {
        "day": "d",
        "d": "d",
        "week": "w",
        "w": "w",
        "month": "m",
        "m": "m",
        "year": "y",
        "y": "y",
    }.get(unit, unit)
    return f"{value}{unit}"


def _extract_strategy(prompt: str) -> Optional[str]:
    match = _STRATEGY_PATTERN.search(prompt)
    if not match:
        return None
    return next(filter(None, match.groups()), None)


_llm_router: Optional[IntentRouterLLM] = None


def _get_llm_router() -> IntentRouterLLM:
    global _llm_router
    if _llm_router is None:
        _llm_router = IntentRouterLLM()
    return _llm_router


def interpret_prompt(prompt: str, default_confidence: float = 0.6) -> IntentResult:
    llm_router = _get_llm_router()
    llm_result: Optional[LLMIntentResponse] = None
    llm_latency_ms: Optional[int] = None
    if llm_router.enabled():
        start = monotonic()
        try:
            llm_result = llm_router.classify(prompt)
            llm_latency_ms = int((monotonic() - start) * 1000)
        except Exception:
            llm_latency_ms = int((monotonic() - start) * 1000)
            log_intent_decision(
                prompt=prompt,
                intent="Unknown",
                confidence=0.0,
                entities={},
                source="llm_error",
                llm_latency_ms=llm_latency_ms,
                error="LLM classify failure",
            )
            llm_result = None

    if llm_result:
        entities = extract_entities(prompt)
        merged_entities = {**entities, **llm_result.entities}
        clarifications = list(llm_result.clarifications or [])
        if "symbol" not in merged_entities:
            clarifications.append({
                "question": "کدوم جفت ارز مدنظرت هست؟",
                "reason": "MissingSymbol",
            })
        confidence = max(llm_result.confidence, default_confidence if llm_result.intent != "Unknown" else 0.2)
        log_intent_decision(
            prompt=prompt,
            intent=llm_result.intent,
            confidence=confidence,
            entities=merged_entities,
            source="llm",
            llm_latency_ms=llm_latency_ms,
        )
        return IntentResult(
            intent=llm_result.intent,
            confidence=confidence,
            entities=merged_entities,
            clarifications=clarifications,
            prompt=prompt,
        )

    intent = classify_intent(prompt)
    entities = extract_entities(prompt)
    confidence = default_confidence

    if intent == "Unknown":
        confidence = 0.2
    elif not entities.get("symbol"):
        confidence = 0.45

    clarifications: list[dict] = []
    if "symbol" not in entities:
        clarifications.append({
            "question": "کدوم جفت ارز مدنظرت هست؟",
            "reason": "MissingSymbol",
        })

    log_intent_decision(
        prompt=prompt,
        intent=intent,
        confidence=confidence,
        entities=entities,
        source="heuristic",
    )

    return IntentResult(
        intent=intent,
        confidence=confidence,
        entities=entities,
        clarifications=clarifications,
        prompt=prompt,
    )
