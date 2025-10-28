"""Utilities for loading curated strategy definitions.

The registry complements the indicator catalog by providing curated
strategy blueprints, their performance statistics, and associated
metadata for UI consumption.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

try:  # pragma: no cover - dependency guard exercised via runtime smoke tests
    import yaml
except ModuleNotFoundError as exc:  # pragma: no cover
    raise ModuleNotFoundError(
        "PyYAML is required to load the strategy registry. Install it with 'pip install pyyaml'."
    ) from exc


_REGISTRY_PATH = Path(__file__).with_name("strategy_registry.yaml")


@dataclass(slots=True)
class StrategyPerformance:
    """Captured performance summary for a curated strategy."""

    cagr: float
    max_drawdown: float
    sharpe: float
    sample_size: Optional[int]
    timeframe: str

    @classmethod
    def from_mapping(cls, raw: Dict[str, object]) -> "StrategyPerformance":
        sample_size_raw = raw.get("sample_size", raw.get("sampleSize"))
        return cls(
            cagr=float(raw.get("cagr", 0.0) or 0.0),
            max_drawdown=float(raw.get("max_drawdown", raw.get("maxDrawdown", 0.0)) or 0.0),
            sharpe=float(raw.get("sharpe", 0.0) or 0.0),
            sample_size=(int(sample_size_raw) if sample_size_raw is not None else None),
            timeframe=str(raw.get("timeframe", "")),
        )


@dataclass(slots=True)
class StrategyDefinition:
    """Structured representation of a strategy entry."""

    id: str
    name: str
    description: str
    indicators: List[str]
    target_market: Optional[str]
    risk_level: Optional[str]
    performance: StrategyPerformance
    tags: List[str]

    @classmethod
    def from_mapping(cls, raw: Dict[str, object]) -> "StrategyDefinition":
        indicators = [str(identifier).lower() for identifier in raw.get("indicators", [])]
        tags = [str(tag).lower() for tag in raw.get("tags", [])]
        performance_raw = raw.get("performance") or {}
        performance = StrategyPerformance.from_mapping(performance_raw)
        return cls(
            id=str(raw["id"]).lower(),
            name=str(raw.get("name", raw["id"])),
            description=str(raw.get("description", "")),
            indicators=indicators,
            target_market=str(raw.get("target_market", raw.get("targetMarket", ""))) or None,
            risk_level=str(raw.get("risk_level", raw.get("riskLevel", ""))) or None,
            performance=performance,
            tags=tags,
        )


@dataclass(slots=True)
class StrategyRegistry:
    """In-memory index of strategy definitions."""

    strategies: Dict[str, StrategyDefinition]

    def get(self, strategy_id: str) -> StrategyDefinition:
        strategy = self.strategies.get(strategy_id.lower())
        if not strategy:
            raise KeyError(f"Unknown strategy id: {strategy_id}")
        return strategy

    def list(
        self,
        *,
        indicator_ids: Optional[Iterable[str]] = None,
        risk_level: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[StrategyDefinition]:
        indicator_set = (
            None if indicator_ids is None else {item.lower() for item in indicator_ids}
        )
        risk_level = risk_level.lower() if risk_level else None
        needle = search.lower() if search else None

        results: List[StrategyDefinition] = []
        for strategy in self.strategies.values():
            if indicator_set:
                strategy_indicators = {identifier.lower() for identifier in strategy.indicators}
                if strategy_indicators.isdisjoint(indicator_set):
                    continue
            if risk_level and (strategy.risk_level or "").lower() != risk_level:
                continue
            if needle:
                haystack = " ".join(
                    filter(
                        None,
                        [
                            strategy.name.lower(),
                            strategy.description.lower(),
                            (strategy.target_market or "").lower(),
                            " ".join(strategy.tags),
                        ],
                    )
                )
                if needle not in haystack:
                    continue
            results.append(strategy)
        return sorted(results, key=lambda item: item.name.lower())


@functools.lru_cache(maxsize=1)
def load_strategy_registry(path: Optional[Path] = None) -> StrategyRegistry:
    """Load the strategy registry from disk (cached)."""

    registry_path = path or _REGISTRY_PATH

    entries = _load_registry_entries(registry_path)
    strategies = {
        entry["id"].lower(): StrategyDefinition.from_mapping(entry)
        for entry in entries
    }
    return StrategyRegistry(strategies=strategies)


def clear_strategy_registry_cache() -> None:
    """Reset the cached strategy registry (used by tests)."""

    load_strategy_registry.cache_clear()


def _load_registry_entries(path: Path) -> List[Dict[str, object]]:
    if not path.exists():
        raise FileNotFoundError(f"Strategy registry not found at {path}")

    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    entries = raw.get("strategies") or []
    normalised: List[Dict[str, object]] = []
    for entry in entries:
        identifier = str(entry.get("id", "")).strip()
        if not identifier:
            continue
        normalised.append({**entry, "id": identifier})
    return normalised
