"""Catalog assembly helpers for indicator and strategy explorer endpoints."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from .indicator_registry import IndicatorDefinition, load_registry
from .strategy_registry import StrategyDefinition, StrategyRegistry, load_strategy_registry
from .conversation.models import (
    IndicatorAvailability,
    IndicatorCatalogIndicator,
    IndicatorExplorerResponse,
    StrategyDefinitionSummary,
    StrategyPerformanceSummary,
)


@dataclass(slots=True)
class CatalogFilters:
    """Filter inputs recognised by the catalog assembly helpers."""

    category: Optional[str] = None
    availability: Optional[str] = None
    timeframe: Optional[str] = None
    search: Optional[str] = None
    include_all_strategies: bool = False


def build_indicator_explorer_snapshot(filters: Optional[CatalogFilters] = None) -> IndicatorExplorerResponse:
    """Construct a snapshot compatible with the frontend indicator explorer."""

    filters = filters or CatalogFilters()
    registry = load_registry()
    strategy_registry = load_strategy_registry()

    indicators = registry.list(
        category=filters.category,
        availability=filters.availability,
        timeframe=filters.timeframe,
        search=filters.search,
    )
    indicator_models = [_convert_indicator(definition) for definition in indicators]

    indicator_id_set = {model.id.lower() for model in indicator_models}
    strategies = _list_strategies(
        strategy_registry,
        indicator_ids=indicator_id_set if not filters.include_all_strategies else None,
        search=filters.search,
    )
    strategy_models = [_convert_strategy(definition) for definition in strategies]

    updated_at, dataset_version = _resolve_catalog_metadata()

    return IndicatorExplorerResponse(
        updatedAt=updated_at,
        datasetVersion=dataset_version,
        indicators=indicator_models,
        strategies=strategy_models,
    )


def list_catalog_indicators(filters: Optional[CatalogFilters] = None) -> List[IndicatorCatalogIndicator]:
    """Return indicator catalog entries matching the provided filters."""

    snapshot = build_indicator_explorer_snapshot(filters)
    return snapshot.indicators


def list_catalog_strategies(
    filters: Optional[CatalogFilters] = None,
    *,
    indicator_ids: Optional[Iterable[str]] = None,
    risk_level: Optional[str] = None,
) -> List[StrategyDefinitionSummary]:
    """Return strategy catalog entries, optionally filtered by indicator ids."""

    filters = filters or CatalogFilters(include_all_strategies=True)
    strategy_registry = load_strategy_registry()

    indicator_ids_normalised = {identifier.lower() for identifier in indicator_ids or []} or None
    strategies = _list_strategies(
        strategy_registry,
        indicator_ids=indicator_ids_normalised,
        search=filters.search,
        risk_level=risk_level,
    )
    return [_convert_strategy(definition) for definition in strategies]


def _convert_indicator(definition: IndicatorDefinition) -> IndicatorCatalogIndicator:
    availability_value = (definition.availability or "stable").lower()
    try:
        availability_enum = IndicatorAvailability(availability_value)
    except ValueError:
        availability_enum = IndicatorAvailability.STABLE

    default_timeframes = [token.upper() for token in definition.supported_timeframes]
    signal_types = [token for token in definition.signal_types if token]
    if not signal_types:
        signal_types = [token for token in definition.tags if token]

    filtered_tags = [token for token in definition.tags if token not in {"ta4j", "ta4j_service"}]

    return IndicatorCatalogIndicator(
        id=definition.id,
        name=definition.name,
        category=definition.category,
        description=definition.description,
        defaultTimeframes=default_timeframes,
        signalTypes=signal_types,
        tags=filtered_tags,
        availability=availability_enum,
        dataset=definition.dataset,
    )


def _convert_strategy(definition: StrategyDefinition) -> StrategyDefinitionSummary:
    performance = StrategyPerformanceSummary(
        cagr=definition.performance.cagr,
        maxDrawdown=definition.performance.max_drawdown,
        sharpe=definition.performance.sharpe,
        sampleSize=definition.performance.sample_size,
        timeframe=definition.performance.timeframe,
    )
    return StrategyDefinitionSummary(
        id=definition.id,
        name=definition.name,
        description=definition.description,
        indicators=definition.indicators,
        targetMarket=definition.target_market,
        riskLevel=definition.risk_level,
        performance=performance,
        tags=definition.tags,
    )


def _list_strategies(
    registry: StrategyRegistry,
    *,
    indicator_ids: Optional[Iterable[str]] = None,
    search: Optional[str] = None,
    risk_level: Optional[str] = None,
) -> List[StrategyDefinition]:
    return registry.list(indicator_ids=indicator_ids, search=search, risk_level=risk_level)
def _resolve_catalog_metadata() -> tuple[str, str]:
    timestamps = _collect_timestamps([
        Path(__file__).with_name("indicator_registry.yaml"),
        Path(__file__).with_name("indicator_registry.generated.yaml"),
        Path(__file__).with_name("strategy_registry.yaml"),
    ])
    if not timestamps:
        now = datetime.now(tz=UTC)
        return now.isoformat(), f"registry-{now.strftime('%Y%m%dT%H%M%S')}"

    latest = max(timestamps)
    return latest.isoformat(), f"registry-{latest.strftime('%Y%m%dT%H%M%S')}"


def _collect_timestamps(paths: Sequence[Path]) -> List[datetime]:
    timestamps: List[datetime] = []
    for path in paths:
        if path.exists():
            timestamps.append(datetime.fromtimestamp(path.stat().st_mtime, tz=UTC))
    return timestamps
