"""Rule-based strategy compiler transforming text into indicator blueprints."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence

from .indicator_registry import IndicatorDefinition, IndicatorRegistry, load_registry


@dataclass(slots=True)
class IndicatorSpec:
    """Compiled indicator configuration for execution."""

    id: str
    params: Dict[str, object]
    metadata: Dict[str, object]


@dataclass(slots=True)
class StrategyBlueprint:
    """Represents a compiled strategy composed of one or more indicators."""

    name: str
    description: str
    indicators: List[IndicatorSpec]

    @property
    def primary(self) -> IndicatorSpec:
        return self.indicators[0]


_INDICATOR_SYNONYMS: Dict[str, Sequence[str]] = {
    "rsi": ("rsi", "relative strength", "آر اس آی", "قدرت نسبی"),
    "macd": ("macd", "m.a.c.d", "مکدی"),
    "bollinger_bands": ("bollinger", "bands", "بولینگر"),
    "ema": ("ema", "exponential moving", "ایما"),
    "adx": ("adx", "directional index", "ای دی ایکس"),
    "ichimoku": ("ichimoku", "cloud", "ایچیموکو"),
    "stochastic": ("stochastic", "k%D", "استوکاستیک"),
    "atr": ("atr", "true range", "تی آر"),
}


def compile_strategy(
    description: str | None,
    *,
    registry: IndicatorRegistry | None = None,
    default_indicator: str = "rsi",
) -> StrategyBlueprint:
    """Compile a textual strategy description into an executable blueprint.

    The current implementation is deliberately simple: it scans for indicator
    keywords, falls back to the default indicator if none are mentioned, and
    returns their default parameter sets. Param extraction hooks can be added as
    the NLP layer matures.
    """
    if registry is None:
        registry = load_registry()

    text = (description or "").lower()
    indicator_ids = _match_indicators(text)
    if not indicator_ids:
        indicator_ids = [default_indicator]

    specs: List[IndicatorSpec] = []
    for indicator_id in indicator_ids:
        try:
            definition = registry.get(indicator_id)
        except KeyError:
            continue
        params = {name: param.default for name, param in definition.parameters.items()}
        specs.append(IndicatorSpec(
            id=definition.id,
            params=params,
            metadata={
                "display_name": definition.name,
                "category": definition.category,
                "tags": definition.tags,
            },
        ))

    if not specs:
        fallback_id = default_indicator if default_indicator in registry.indicators else "rsi"
        definition = registry.get(fallback_id)
        specs.append(IndicatorSpec(
            id=definition.id,
            params={name: param.default for name, param in definition.parameters.items()},
            metadata={
                "display_name": definition.name,
                "category": definition.category,
                "tags": definition.tags,
            },
        ))

    name = specs[0].id if len(specs) == 1 else "multi_indicator"
    return StrategyBlueprint(name=name, description=description or "", indicators=specs)


def _match_indicators(text: str) -> List[str]:
    positions: List[tuple[str, int]] = []
    for indicator_id, synonyms in _INDICATOR_SYNONYMS.items():
        best_idx = None
        for term in synonyms:
            match = re.search(r"\b" + re.escape(term) + r"\b", text)
            if match:
                idx = match.start()
                if best_idx is None or idx < best_idx:
                    best_idx = idx
        if best_idx is not None:
            positions.append((indicator_id, best_idx))
    positions.sort(key=lambda item: item[1])
    seen: set[str] = set()
    ordered: List[str] = []
    for indicator_id, _ in positions:
        if indicator_id not in seen:
            seen.add(indicator_id)
            ordered.append(indicator_id)
    return ordered
