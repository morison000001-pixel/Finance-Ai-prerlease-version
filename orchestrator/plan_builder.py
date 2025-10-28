"""Execution plan builder turning intents into job payloads.

For now this builds single-job plans targeted at the existing TA4J backtest or
signal runners. Future iterations can expand this into a DAG of tasks and add
persistence/auditing hooks.
"""
from __future__ import annotations

import uuid
from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Any, Dict

from ml.insights import (
    get_explainability_engine,
    get_indicator_combination_recommender,
    get_meta_evaluator,
)
from .ml_filter import build_ml_filter_summary, default_model_path
from .indicator_registry import IndicatorDefinition, IndicatorRegistry, load_registry
from .indicator_explorer import IndicatorExplorer
from .intent_router import IntentResult
from .strategy_compiler import StrategyBlueprint, compile_strategy


@dataclass
class Plan:
    plan_id: str
    jobs: list[Dict[str, Any]]
    post_processors: list[Dict[str, Any]]


def build_plan(result: IntentResult, *, user_id: str | None = None) -> Plan:
    plan_id = str(uuid.uuid4())
    jobs: list[Dict[str, Any]] = []
    post_processors: list[Dict[str, Any]] = []

    symbol = (result.entities.get("symbol") or "SOLUSDT").upper()
    requested_timeframes = result.entities.get("timeframes")
    default_timeframe = (result.entities.get("timeframe") or "1m").lower()
    timeframes: list[str] = []
    if isinstance(requested_timeframes, list):
        for timeframe in requested_timeframes:
            if not isinstance(timeframe, str):
                continue
            normalized = timeframe.lower()
            if normalized not in timeframes:
                timeframes.append(normalized)
    if not timeframes:
        timeframes.append(default_timeframe)
    lookback = result.entities.get("lookback", "1y")

    registry = load_registry()
    strategy_name = _normalize_strategy_name(result.entities.get("strategy"))
    if strategy_name not in registry.indicators:
        strategy_name = "rsi"
    strategy_description = result.entities.get("strategy_description") or result.entities.get("strategy_text") or result.prompt
    blueprint = compile_strategy(strategy_description, registry=registry, default_indicator=strategy_name)
    primary_spec = blueprint.primary
    indicator_definition = registry.get(primary_spec.id)
    indicator_params = primary_spec.params or _build_indicator_params(indicator_definition)
    explorer = IndicatorExplorer(registry)
    exploration = explorer.explore(
        symbol=symbol,
        timeframe=default_timeframe,
        lookback=str(lookback),
        blueprint=blueprint,
    )

    ml_filter_summary = build_ml_filter_summary()
    model_path = ml_filter_summary.get("model", {}).get("path") or str(default_model_path())
    ml_threshold = ml_filter_summary.get("threshold", 0.6)

    base_payload = {
        "symbol": symbol,
        "dataset": {
            "source": "binance",
            "lookback": lookback,
            "end_time": None,
        },
        "strategy": {
            "name": indicator_definition.id,
            "params": indicator_params,
            "metadata": {
                "display_name": indicator_definition.name,
                "category": indicator_definition.category,
                "tags": indicator_definition.tags,
                "source": blueprint.name,
                "indicators": _serialize_blueprint(blueprint),
                "recommendations": _serialize_recommendations(exploration),
            },
        },
        "timeframe": default_timeframe,
        "ml_filter": {
            "enabled": ml_filter_summary.get("enabled", True),
            "model_path": model_path,
            "threshold": ml_threshold,
        },
    }

    combination_recommender = get_indicator_combination_recommender()
    explainability_engine = get_explainability_engine()
    meta_evaluator = get_meta_evaluator()

    combinations = combination_recommender.recommend(
        symbol=symbol,
        timeframe=default_timeframe,
        top_n=5,
    )

    strategy_metadata = base_payload["strategy"].setdefault("metadata", {})
    if combinations:
        strategy_metadata["indicator_combinations"] = [combo.as_dict() for combo in combinations]

    meta_summary = meta_evaluator.evaluate(blueprint, combinations)
    if meta_summary:
        strategy_metadata["meta_evaluation"] = meta_summary

    strategy_metadata["explanations"] = explainability_engine.plan_explanations(
        blueprint,
        combinations,
    )
    strategy_metadata["ml_filter"] = ml_filter_summary

    if result.intent == "Backtest":
        for timeframe in timeframes:
            payload = deepcopy(base_payload)
            payload["timeframe"] = timeframe
            dataset = payload.setdefault("dataset", {})
            dataset["interval"] = timeframe
            metadata = dataset.setdefault("metadata", {})
            metadata["requested_timeframes"] = timeframes
            metadata["timeframe"] = timeframe
            payload.setdefault("metadata", {})["timeframe"] = timeframe
            payload["run_label"] = timeframe
            jobs.append(_build_job("Backtest", "java-ta4j", payload))
        post_processors.extend([
            {"type": "Chart", "config": {"format": "html", "interactive": True}},
            {"type": "DatasetExport", "config": {"format": "csv"}},
        ])
    elif result.intent == "Signal":
        jobs.append(_build_job("Signal", "python-ml", base_payload))
        post_processors.append({"type": "SignalCard", "config": {"top_n": 3}})
    elif result.intent == "Scan":
        jobs.append(_build_job("Scan", "python-ml", base_payload))
        post_processors.append({"type": "OpportunityTable", "config": {"metric": "sharpe"}})
    elif result.intent == "HoldAdvice":
        jobs.append(_build_job("HoldAdvice", "python-ml", base_payload))
        post_processors.append({"type": "Narrative", "config": {"template": "weekly_hold"}})
    else:
        jobs.append(_build_job("Clarify", "prompt-gateway", {
            "prompt": result.entities,
        }))

    # Attach audit metadata placeholder for downstream systems.
    if user_id:
        for job in jobs:
            job.setdefault("metadata", {})["user_id"] = user_id

    return Plan(plan_id=plan_id, jobs=jobs, post_processors=post_processors)


def _build_job(job_type: str, runner: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": str(uuid.uuid4()),
        "type": job_type,
        "runner": runner,
        "payload": payload,
    }


def _normalize_strategy_name(raw_strategy: Any | None) -> str:
    if not raw_strategy:
        return "rsi"
    strategy = str(raw_strategy).lower().strip()
    aliases = {
        "rsi_baseline": "rsi",
        "rsi_strategy": "rsi",
        "macd_strategy": "macd",
    }
    return aliases.get(strategy, strategy)


def _resolve_indicator(registry: IndicatorRegistry, strategy_name: str) -> IndicatorDefinition:
    try:
        return registry.get(strategy_name)
    except KeyError:
        # Fallback to RSI baseline (guaranteed to exist) when strategy is unknown.
        return registry.get("rsi")


def _build_indicator_params(indicator: IndicatorDefinition) -> Dict[str, Any]:
    params: Dict[str, Any] = {}
    for name, definition in indicator.parameters.items():
        params[name] = definition.default
    return params


def _serialize_blueprint(blueprint: StrategyBlueprint) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for spec in blueprint.indicators:
        serialized.append({
            "id": spec.id,
            "params": spec.params,
            "metadata": spec.metadata,
        })
    return serialized


def _serialize_recommendations(exploration) -> list[dict[str, Any]]:
    recommendations: list[dict[str, Any]] = []
    for score in exploration.recommendations[:5]:
        recommendations.append({
            "id": score.id,
            "score": score.score,
            "rationale": score.rationale,
            "metadata": score.metadata,
        })
    return recommendations
