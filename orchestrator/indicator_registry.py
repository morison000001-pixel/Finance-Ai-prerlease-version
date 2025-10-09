"""Utilities for loading and querying the indicator registry.

The registry is defined in ``indicator_registry.yaml`` and acts as the
single source of truth for indicator metadata across the orchestrator.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

try:  # pragma: no cover - dependency guard is exercised via runtime smoke tests
    import yaml
except ModuleNotFoundError as exc:  # pragma: no cover
    raise ModuleNotFoundError(
        "PyYAML is required to load the indicator registry. Install it with 'pip install pyyaml'."
    ) from exc


_REGISTRY_PATH = Path(__file__).with_name("indicator_registry.yaml")


@dataclass(slots=True)
class IndicatorParameter:
    """Metadata describing a configurable indicator parameter."""

    name: str
    type: str
    default: Any
    min: Any | None = None
    max: Any | None = None
    choices: Iterable[Any] | None = None

    @classmethod
    def from_mapping(cls, name: str, raw: Dict[str, Any]) -> "IndicatorParameter":
        return cls(
            name=name,
            type=str(raw.get("type", "any")),
            default=raw.get("default"),
            min=raw.get("min"),
            max=raw.get("max"),
            choices=tuple(raw.get("choices", []) or []) or None,
        )


@dataclass(slots=True)
class IndicatorDefinition:
    """Structured representation of an indicator entry."""

    id: str
    name: str
    category: str
    description: str
    ta4j_class: str
    inputs: List[Dict[str, Any]]
    parameters: Dict[str, IndicatorParameter] = field(default_factory=dict)
    supported_timeframes: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "IndicatorDefinition":
        params = {
            key: IndicatorParameter.from_mapping(key, value)
            for key, value in (raw.get("parameters") or {}).items()
        }
        return cls(
            id=str(raw["id"]).lower(),
            name=str(raw.get("name", raw["id"])),
            category=str(raw.get("category", "uncategorized")),
            description=str(raw.get("description", "")),
            ta4j_class=str(raw.get("ta4j_class", "")),
            inputs=list(raw.get("inputs", [])),
            parameters=params,
            supported_timeframes=[tf.lower() for tf in raw.get("supported_timeframes", [])],
            tags=[tag.lower() for tag in raw.get("tags", [])],
        )


@dataclass(slots=True)
class IndicatorRegistry:
    """In-memory index of indicators for quick lookup."""

    indicators: Dict[str, IndicatorDefinition]

    def get(self, indicator_id: str) -> IndicatorDefinition:
        indicator = self.indicators.get(indicator_id.lower())
        if not indicator:
            raise KeyError(f"Unknown indicator id: {indicator_id}")
        return indicator

    def list(
        self,
        *,
        category: Optional[str] = None,
        tags: Optional[Iterable[str]] = None,
        timeframe: Optional[str] = None,
    ) -> List[IndicatorDefinition]:
        tags_set = {tag.lower() for tag in tags} if tags else None
        category = category.lower() if category else None
        timeframe = timeframe.lower() if timeframe else None

        results: List[IndicatorDefinition] = []
        for indicator in self.indicators.values():
            if category and indicator.category.lower() != category:
                continue
            if tags_set and not tags_set.issubset(set(indicator.tags)):
                continue
            if timeframe and timeframe not in indicator.supported_timeframes:
                continue
            results.append(indicator)
        return results


@functools.lru_cache(maxsize=1)
def load_registry(path: Optional[Path] = None) -> IndicatorRegistry:
    """Load the indicator registry from disk (cached)."""

    registry_path = path or _REGISTRY_PATH
    if not registry_path.exists():
        raise FileNotFoundError(f"Indicator registry not found at {registry_path}")

    with registry_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    indicators_raw = raw.get("indicators") or []
    indicators = {
        entry["id"].lower(): IndicatorDefinition.from_mapping(entry)
        for entry in indicators_raw
    }
    return IndicatorRegistry(indicators=indicators)


def clear_registry_cache() -> None:
    """Reset the cached registry (used by tests or live reload hooks)."""

    load_registry.cache_clear()