"""Heuristic indicator explorer to rank candidates for a given context."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from .indicator_registry import IndicatorDefinition, IndicatorRegistry, load_registry
from .strategy_compiler import StrategyBlueprint


@dataclass(slots=True)
class IndicatorScore:
    """Represents an indicator recommendation with a lightweight score."""

    id: str
    score: float
    rationale: str
    metadata: Dict[str, object]


@dataclass(slots=True)
class ExplorationResult:
    """Summary of ranked indicators for the supplied strategy context."""

    symbol: str
    timeframe: str
    lookback: str
    recommendations: List[IndicatorScore]


class IndicatorExplorer:
    """Simple heuristic explorer that ranks indicators using registry metadata."""

    def __init__(self, registry: IndicatorRegistry | None = None) -> None:
        self._registry = registry or load_registry()

    def explore(
        self,
        *,
        symbol: str,
        timeframe: str,
        lookback: str,
        blueprint: StrategyBlueprint,
        candidate_ids: Optional[Iterable[str]] = None,
    ) -> ExplorationResult:
        """Return a ranking of indicators relevant to the prompt context.

        The initial heuristic prioritises indicators explicitly mentioned in the
        blueprint, followed by other indicators that support the requested
        timeframe. Scores are presently simplistic placeholders (1.0 for
        matches, 0.5 for compatible indicators) until performance data is
        available.
        """
        symbol = symbol.upper()
        timeframe = timeframe.lower()
        lookback = lookback.lower()

        if candidate_ids is None:
            candidate_ids = self._collect_candidates(timeframe, blueprint)

        recommendations: List[IndicatorScore] = []
        seen: set[str] = set()

        for indicator_id in candidate_ids:
            try:
                definition = self._registry.get(indicator_id)
            except KeyError:
                continue
            score, rationale = self._score_indicator(definition, blueprint, timeframe)
            recommendations.append(
                IndicatorScore(
                    id=definition.id,
                    score=score,
                    rationale=rationale,
                    metadata={
                        "display_name": definition.name,
                        "category": definition.category,
                        "tags": definition.tags,
                        "supported_timeframes": definition.supported_timeframes,
                    },
                )
            )
            seen.add(definition.id)

        # Append compatible indicators not already suggested.
        for definition in self._registry.indicators.values():
            if definition.id in seen:
                continue
            if timeframe not in definition.supported_timeframes:
                continue
            score, rationale = self._score_indicator(definition, blueprint, timeframe, mentioned=False)
            recommendations.append(
                IndicatorScore(
                    id=definition.id,
                    score=score,
                    rationale=rationale,
                    metadata={
                        "display_name": definition.name,
                        "category": definition.category,
                        "tags": definition.tags,
                        "supported_timeframes": definition.supported_timeframes,
                    },
                )
            )

        # Sort by score (desc) then name for deterministic output.
        recommendations.sort(key=lambda item: (-item.score, item.metadata.get("display_name", item.id)))
        return ExplorationResult(symbol=symbol, timeframe=timeframe, lookback=lookback, recommendations=recommendations)

    def _collect_candidates(self, timeframe: str, blueprint: StrategyBlueprint) -> List[str]:
        mentioned = [spec.id for spec in blueprint.indicators]
        return [indicator_id for indicator_id in mentioned if timeframe in self._registry.get(indicator_id).supported_timeframes]

    def _score_indicator(
        self,
        definition: IndicatorDefinition,
        blueprint: StrategyBlueprint,
        timeframe: str,
        *,
        mentioned: bool = True,
    ) -> tuple[float, str]:
        if mentioned:
            return 1.0, "Mentioned in strategy description"
        if timeframe in definition.supported_timeframes:
            return 0.5, "Compatible with requested timeframe"
        return 0.1, "Heuristic fallback"
