"""Aggregated visualization surfaces for Phase 4 dashboards."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from analytics.feature_store import (
    FeatureStoreUnavailable,
    list_indicator_leaderboard as list_store_indicator_leaderboard,
    list_portfolio_heatmap,
    list_symbol_timeframe_summary,
)

from .dashboard_client import (
    ChartDataset,
    fetch_dataset,
    fetch_dataset_indicator_stats,
    fetch_dataset_signals,
    fetch_dataset_summary,
    fetch_latest_dataset,
    get_facade_base_url,
)
from ml.insights import (
    IndicatorCombination,
    get_indicator_combination_recommender,
    get_explainability_engine,
)


@dataclass(slots=True)
class DashboardSurface:
    dataset: ChartDataset
    summary: Optional[Dict[str, Any]]
    signals: Optional[Dict[str, Any]]
    indicator_stats: Optional[Dict[str, Any]]
    indicator_combinations: List[IndicatorCombination]
    explanations: Optional[Dict[str, Any]]
    feature_store: Dict[str, Any]
    meta: Dict[str, Any]
    errors: List[str]


class SurfaceUnavailable(RuntimeError):
    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


def build_dashboard_surface(
    dataset_id: Optional[str] = None,
    *,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
    top_n: int = 5,
    min_support: int = 10,
    min_trades: int = 5,
) -> DashboardSurface:
    base_url = get_facade_base_url()
    if not base_url:
        raise SurfaceUnavailable("SOLANA_FACADE_URL not configured", status_code=503)

    dataset = _resolve_dataset(base_url, dataset_id)
    effective_symbol, effective_timeframe = _resolve_symbol_timeframe(dataset, symbol, timeframe)

    summary, signals, indicator_stats, errors = _collect_facade_artifacts(
        base_url,
        dataset.dataset_id,
    )

    combinations, explanations = _collect_indicator_combinations(
        symbol=effective_symbol,
        timeframe=effective_timeframe,
        top_n=top_n,
        min_support=min_support,
    )

    feature_store = _collect_feature_store_payload(
        symbol=effective_symbol,
        timeframe=effective_timeframe,
        min_trades=min_trades,
        errors=errors,
    )

    meta = {
        "base_url": base_url,
        "dataset_id": dataset.dataset_id,
        "symbol": effective_symbol,
        "timeframe": effective_timeframe,
        "combination_count": len(combinations),
    }

    return DashboardSurface(
        dataset=dataset,
        summary=summary,
        signals=signals,
        indicator_stats=indicator_stats,
        indicator_combinations=combinations,
        explanations=explanations,
        feature_store=feature_store,
        meta=meta,
        errors=errors,
    )


def _resolve_dataset(base_url: str, dataset_id: Optional[str]) -> ChartDataset:
    if dataset_id:
        dataset = fetch_dataset(base_url, dataset_id)
        if dataset is None:
            raise SurfaceUnavailable(f"Dataset '{dataset_id}' not found", status_code=404)
        return dataset

    dataset = fetch_latest_dataset(base_url)
    if dataset is None:
        raise SurfaceUnavailable("No datasets available", status_code=404)
    return dataset


def _resolve_symbol_timeframe(
    dataset: ChartDataset,
    symbol_override: Optional[str],
    timeframe_override: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    inferred_symbol, inferred_timeframe = _infer_from_dataset_id(dataset.dataset_id)

    symbol = _normalize_symbol(symbol_override) or inferred_symbol
    timeframe = _normalize_timeframe(timeframe_override) or inferred_timeframe
    return symbol, timeframe


def _collect_facade_artifacts(
    base_url: str,
    dataset_id: str,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []

    summary = fetch_dataset_summary(base_url, dataset_id)
    if summary is None:
        errors.append("Failed to fetch chart summary")

    signals = fetch_dataset_signals(base_url, dataset_id)
    if signals is None:
        errors.append("Failed to fetch signal cards")

    indicator_stats = fetch_dataset_indicator_stats(base_url, dataset_id)
    if indicator_stats is None:
        errors.append("Failed to fetch indicator stats")

    return summary, signals, indicator_stats, errors


def _collect_indicator_combinations(
    *,
    symbol: Optional[str],
    timeframe: Optional[str],
    top_n: int,
    min_support: int,
) -> Tuple[List[IndicatorCombination], Optional[Dict[str, Any]]]:
    if not symbol or not timeframe:
        return [], None

    recommender = get_indicator_combination_recommender()
    combinations = recommender.recommend(
        symbol=symbol,
        timeframe=timeframe,
        top_n=top_n,
        min_support=min_support,
    )

    explanations = get_explainability_engine().signal_explanations()
    return combinations, explanations


def _collect_feature_store_payload(
    *,
    symbol: Optional[str],
    timeframe: Optional[str],
    min_trades: int,
    errors: List[str],
) -> Dict[str, Any]:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        return {}

    path = Path(store_env)
    payload: Dict[str, Any] = {}

    if symbol:
        try:
            leaderboard_records = list_store_indicator_leaderboard(
                path,
                per_group=3,
                symbol=symbol,
                timeframe=None,
                min_trades=min_trades,
            )
            payload["indicator_leaderboard"] = [record.as_dict() for record in leaderboard_records]
        except FeatureStoreUnavailable as exc:
            errors.append(str(exc))

        try:
            timeframe_records = list_symbol_timeframe_summary(
                path,
                symbol=symbol,
                min_trades=min_trades,
                limit=8,
            )
            payload["timeframe_summary"] = [record.as_dict() for record in timeframe_records]
        except FeatureStoreUnavailable as exc:
            errors.append(str(exc))

        try:
            heatmap_records = list_portfolio_heatmap(
                path,
                symbol=symbol,
                timeframe=timeframe,
                min_trades=min_trades,
            )
            payload["portfolio_heatmap"] = [record.as_dict() for record in heatmap_records]
        except FeatureStoreUnavailable as exc:
            errors.append(str(exc))

    return payload


def _infer_from_dataset_id(dataset_id: str) -> Tuple[Optional[str], Optional[str]]:
    symbol: Optional[str] = None
    timeframe: Optional[str] = None
    for token in dataset_id.split("_"):
        if symbol is None and token.isupper() and 2 < len(token) <= 12:
            symbol = token
        if timeframe is None and _looks_like_timeframe(token):
            timeframe = token.lower()
    return symbol, timeframe


def _looks_like_timeframe(token: str) -> bool:
    if not token:
        return False
    suffix = token[-1].lower()
    if suffix not in {"m", "h", "d", "w"}:
        return False
    return token[:-1].isdigit()


def _normalize_symbol(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip().upper()
    return value or None


def _normalize_timeframe(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = value.strip().lower()
    return value or None
