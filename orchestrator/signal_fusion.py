"""Internal signal fusion utilities for Phase 6 behavioural analytics."""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import pstdev
from typing import Any, Dict, Iterable, List, Optional, Tuple

from analytics.feature_store import (
    FeatureStoreUnavailable,
    TradeMetricsRecord,
    list_trade_metrics,
)

from .plan_builder import Plan


@dataclass(slots=True)
class _FusionComponent:
    name: str
    score: float  # normalised 0..1
    weight: float
    rationale: str


_DEFAULT_WEIGHTS = {
    "psychology": 0.3,
    "strategy_meta": 0.3,
    "market_pulse": 0.2,
    "behaviour": 0.2,
}


def _clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, value))


def _extract_strategy_metadata(plan: Plan) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    for job in getattr(plan, "jobs", []) or []:
        if not isinstance(job, dict):
            continue
        payload = job.get("payload")
        if not isinstance(payload, dict):
            continue
        symbol = payload.get("symbol")
        timeframe = payload.get("timeframe")
        if not timeframe:
            dataset = payload.get("dataset")
            if isinstance(dataset, dict):
                timeframe = dataset.get("timeframe")
            if not symbol and isinstance(dataset, dict):
                symbol = dataset.get("symbol")
        strategy = payload.get("strategy")
        metadata = strategy.get("metadata") if isinstance(strategy, dict) else None
        if metadata is not None or symbol or timeframe:
            return metadata, symbol, timeframe
    return None, None, None


def _score_psychology(envelope: Dict[str, Any]) -> Optional[_FusionComponent]:
    artifacts = envelope.get("artifacts") or {}
    psychology = artifacts.get("psychology") or {}
    score_card = psychology.get("score_card") or {}
    score_value = score_card.get("score")
    level = score_card.get("level")
    if isinstance(score_value, (int, float)):
        normalised = _clamp(float(score_value) / 100.0)
        rationale = f"Psychology score {int(round(score_value))} ({level or 'unknown'})."
        return _FusionComponent("psychology", normalised, _DEFAULT_WEIGHTS["psychology"], rationale)
    return None


def _score_strategy(metadata: Optional[Dict[str, Any]]) -> Optional[_FusionComponent]:
    if not metadata:
        return None
    meta_eval = metadata.get("meta_evaluation")
    score = None
    if isinstance(meta_eval, dict):
        raw_score = meta_eval.get("score")
        if isinstance(raw_score, (int, float)):
            score = _clamp(float(raw_score))
    if score is None:
        combo = metadata.get("indicator_combinations")
        if isinstance(combo, list) and combo:
            candidate = combo[0]
            if isinstance(candidate, dict):
                raw = candidate.get("score")
                if isinstance(raw, (int, float)):
                    score = _clamp(float(raw))
    if score is None:
        return None
    best_combo = None
    if isinstance(meta_eval, dict):
        best_combo = meta_eval.get("best_combination")
    if isinstance(best_combo, dict) and best_combo.get("features"):
        features = ", ".join(map(str, best_combo.get("features", [])))
        rationale = f"Plan meta-evaluation {score:.2f} with best combo: {features}."
    else:
        rationale = f"Plan meta-evaluation score {score:.2f}."
    return _FusionComponent("strategy_meta", score, _DEFAULT_WEIGHTS["strategy_meta"], rationale)


def _score_market_pulse(envelope: Dict[str, Any]) -> Optional[_FusionComponent]:
    metadata = envelope.get("metadata") or {}
    pulse = metadata.get("market_pulse") or {}
    pulse_value = pulse.get("pulse")
    if isinstance(pulse_value, (int, float)):
        normalised = _clamp(float(pulse_value) / 100.0)
        rationale = f"AI Market Pulse at {int(round(pulse_value))}."
        return _FusionComponent("market_pulse", normalised, _DEFAULT_WEIGHTS["market_pulse"], rationale)
    return None


def _balanced_execution_score(execution_rate: Optional[float]) -> float:
    if execution_rate is None:
        return 0.5
    return _clamp(1.0 - abs(float(execution_rate) - 0.55) / 0.55)


def _failure_avoidance_score(failure_rate: Optional[float]) -> float:
    if failure_rate is None:
        return 0.6
    return _clamp(1.0 - float(failure_rate) * 1.8)


def _score_behaviour(envelope: Dict[str, Any]) -> Optional[_FusionComponent]:
    artifacts = envelope.get("artifacts") or {}
    behaviour = artifacts.get("behaviour") or {}
    insights = behaviour.get("insights") or {}
    metrics = insights.get("metrics") or {}
    execution_rate = metrics.get("execution_rate") if isinstance(metrics, dict) else None
    failure_rate = metrics.get("failure_rate") if isinstance(metrics, dict) else None
    if execution_rate is None and failure_rate is None:
        return None
    exec_score = _balanced_execution_score(execution_rate)
    fail_score = _failure_avoidance_score(failure_rate)
    combined = _clamp((exec_score * 0.55) + (fail_score * 0.45))
    rationale_bits: List[str] = []
    if execution_rate is not None:
        rationale_bits.append(f"execution rate {execution_rate:.2f}")
    if failure_rate is not None:
        rationale_bits.append(f"failure rate {failure_rate:.2f}")
    rationale = "Behaviour discipline derived from " + ", ".join(rationale_bits) + "."
    return _FusionComponent("behaviour", combined, _DEFAULT_WEIGHTS["behaviour"], rationale)


def _compute_risk_to_reward(symbol: Optional[str], timeframe: Optional[str]) -> Optional[Dict[str, Any]]:
    if not symbol or not timeframe:
        return None
    try:
        records: Iterable[TradeMetricsRecord] = list_trade_metrics(symbol=symbol, timeframe=timeframe, limit=1)
    except FeatureStoreUnavailable:
        return None
    record = next(iter(records), None)
    if record is None:
        return None
    avg_loss = record.avg_loss if record.avg_loss is not None else 0.0
    if math.isclose(avg_loss, 0.0, abs_tol=1e-9):
        return None
    ratio = record.avg_win / abs(avg_loss) if avg_loss != 0 else None
    if ratio is None or math.isnan(ratio):
        return None
    return {
        "ratio": round(ratio, 4),
        "avg_win": record.avg_win,
        "avg_loss": record.avg_loss,
        "trades_total": record.trades_total,
        "dataset_id": record.dataset_id,
    }


def _component_summary(components: List[_FusionComponent]) -> Tuple[float, List[Dict[str, Any]]]:
    usable = [component for component in components if component.weight > 0]
    if not usable:
        return 0.5, []
    total_weight = sum(component.weight for component in usable)
    if total_weight <= 0:
        total_weight = float(len(usable))
        for component in usable:
            component.weight = 1 / len(usable)
    composite = sum(component.score * component.weight for component in usable) / total_weight
    payload = [
        {
            "name": component.name,
            "score": round(component.score * 100.0, 2),
            "weight": round(component.weight / total_weight, 3),
            "rationale": component.rationale,
        }
        for component in usable
    ]
    return _clamp(composite), payload


def _compute_confidence(components: List[_FusionComponent]) -> str:
    scores = [component.score for component in components]
    if len(scores) <= 1:
        return "MEDIUM"
    spread = pstdev(scores)
    if spread <= 0.07:
        return "HIGH"
    if spread <= 0.15:
        return "MEDIUM"
    return "LOW"


def _determine_posture(score: float, psychology: Optional[_FusionComponent]) -> str:
    base = score
    if psychology is not None and psychology.score < 0.4:
        base = min(base, psychology.score + 0.1)
    if base >= 0.66:
        return "Aggressive"
    if base <= 0.4:
        return "Conservative"
    return "Balanced"


def _compose_notes(components: List[_FusionComponent], risk_payload: Optional[Dict[str, Any]]) -> List[str]:
    notes: List[str] = []
    for component in components:
        scaled = component.score
        if scaled >= 0.7:
            notes.append(f"{component.name.replace('_', ' ').title()} strongly supportive ({scaled:.2f}).")
        elif scaled <= 0.3:
            notes.append(f"{component.name.replace('_', ' ').title()} signalling caution ({scaled:.2f}).")
    if risk_payload is not None:
        ratio = risk_payload.get("ratio")
        if isinstance(ratio, (int, float)):
            if ratio >= 2.0:
                notes.append("Risk-to-reward profile favourable (≥2.0).")
            elif ratio <= 1.0:
                notes.append("Risk-to-reward profile weak (≤1.0), tighten stops or skip trades.")
            else:
                notes.append(f"Risk-to-reward profile neutral (~{ratio:.2f}).")
    return notes


def compute_internal_signal_fusion(*, plan: Plan, envelope: Dict[str, Any]) -> Dict[str, Any]:
    metadata, symbol, timeframe = _extract_strategy_metadata(plan)

    components: List[_FusionComponent] = []
    psychology_component = _score_psychology(envelope)
    if psychology_component is not None:
        components.append(psychology_component)
    strategy_component = _score_strategy(metadata)
    if strategy_component is not None:
        components.append(strategy_component)
    pulse_component = _score_market_pulse(envelope)
    if pulse_component is not None:
        components.append(pulse_component)
    behaviour_component = _score_behaviour(envelope)
    if behaviour_component is not None:
        components.append(behaviour_component)

    composite_score, component_payload = _component_summary(components)
    confidence = _compute_confidence(components)
    posture = _determine_posture(composite_score, psychology_component)

    risk_payload = _compute_risk_to_reward(symbol, timeframe)

    notes = _compose_notes(components, risk_payload)

    return {
        "composite_score": round(composite_score * 100.0, 2),
        "confidence": confidence,
        "portfolio_posture": posture,
        "components": component_payload,
        "risk_to_reward": risk_payload,
        "notes": notes,
        "context": {
            "symbol": symbol,
            "timeframe": timeframe,
        },
    }


def attach_signal_fusion(*, envelope: Dict[str, Any], plan: Plan) -> None:
    payload = compute_internal_signal_fusion(plan=plan, envelope=envelope)
    fusion_artifacts = envelope.setdefault("artifacts", {}).setdefault("fusion", {})
    fusion_artifacts["internal_signal"] = payload

    fusion_meta = envelope.setdefault("metadata", {}).setdefault("fusion", {})
    fusion_meta["composite_score"] = payload["composite_score"]
    fusion_meta["portfolio_posture"] = payload["portfolio_posture"]
    fusion_meta["confidence"] = payload["confidence"]
    risk_payload = payload.get("risk_to_reward")
    if isinstance(risk_payload, dict):
        fusion_meta["risk_to_reward_ratio"] = risk_payload.get("ratio")
        fusion_meta["backtested_trades"] = risk_payload.get("trades_total")
    fusion_meta["notes"] = payload.get("notes", [])