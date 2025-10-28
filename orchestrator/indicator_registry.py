"""Utilities for loading and querying the indicator registry.

The registry is defined in ``indicator_registry.yaml`` and acts as the
single source of truth for indicator metadata across the orchestrator.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

try:  # pragma: no cover - dependency guard is exercised via runtime smoke tests
    import yaml
except ModuleNotFoundError as exc:  # pragma: no cover
    raise ModuleNotFoundError(
        "PyYAML is required to load the indicator registry. Install it with 'pip install pyyaml'."
    ) from exc


_REGISTRY_PATH = Path(__file__).with_name("indicator_registry.yaml")
_GENERATED_REGISTRY_PATH = Path(__file__).with_name("indicator_registry.generated.yaml")


@dataclass(slots=True)
class ConstructorParameter:
    """Represents a single constructor argument."""

    name: str
    type: str
    varargs: bool = False

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "ConstructorParameter":
        return cls(
            name=str(raw.get("name", "arg")),
            type=str(raw.get("type", "java.lang.Object")),
            varargs=bool(raw.get("varargs", False)),
        )


@dataclass(slots=True)
class ConstructorSignature:
    """Represents a constructor discovered from the ta4j catalog."""

    parameters: List[ConstructorParameter] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "ConstructorSignature":
        params = [
            ConstructorParameter.from_mapping(param)
            for param in raw.get("parameters", [])
        ]
        return cls(parameters=params)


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
    package: str
    inputs: List[Dict[str, Any]] = field(default_factory=list)
    parameters: Dict[str, IndicatorParameter] = field(default_factory=dict)
    supported_timeframes: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    signal_types: List[str] = field(default_factory=list)
    availability: str = "stable"
    dataset: Optional[str] = None
    constructors: List[ConstructorSignature] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "IndicatorDefinition":
        params = {
            key: IndicatorParameter.from_mapping(key, value)
            for key, value in (raw.get("parameters") or {}).items()
        }
        supported_timeframes_source: Sequence[str] = (
            raw.get("supported_timeframes")
            or raw.get("default_timeframes")
            or []
        )
        return cls(
            id=str(raw["id"]).lower(),
            name=str(raw.get("name", raw["id"])),
            category=str(raw.get("category", "uncategorized")),
            description=str(raw.get("description", "")),
            ta4j_class=str(raw.get("ta4j_class", "")),
            package=str(raw.get("package", "")),
            inputs=list(raw.get("inputs", [])),
            parameters=params,
            supported_timeframes=[tf.lower() for tf in supported_timeframes_source],
            tags=[tag.lower() for tag in raw.get("tags", [])],
            signal_types=[signal.lower() for signal in raw.get("signal_types", [])],
            availability=str(raw.get("availability", "stable")).lower(),
            dataset=str(raw.get("dataset")) if raw.get("dataset") else None,
            constructors=[
                ConstructorSignature.from_mapping(constructor)
                for constructor in raw.get("constructors", [])
            ],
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
        availability: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[IndicatorDefinition]:
        tags_set = {tag.lower() for tag in tags} if tags else None
        category = category.lower() if category else None
        timeframe = timeframe.lower() if timeframe else None
        availability = availability.lower() if availability else None
        needle = search.lower() if search else None

        results: List[IndicatorDefinition] = []
        for indicator in self.indicators.values():
            if category and indicator.category.lower() != category:
                continue
            if tags_set and not tags_set.issubset(set(indicator.tags)):
                continue
            if timeframe and timeframe not in indicator.supported_timeframes:
                continue
            if availability and indicator.availability.lower() != availability:
                continue
            if needle:
                haystack = " ".join(
                    filter(
                        None,
                        [
                            indicator.name.lower(),
                            indicator.description.lower(),
                            indicator.category.lower(),
                            " ".join(indicator.tags),
                            " ".join(indicator.signal_types),
                        ],
                    )
                )
                if needle not in haystack:
                    continue
            results.append(indicator)
        return sorted(results, key=lambda item: item.name.lower())


@functools.lru_cache(maxsize=1)
def load_registry(
    path: Optional[Path] = None,
    *,
    generated_path: Optional[Path] = None,
) -> IndicatorRegistry:
    """Load the indicator registry from disk (cached)."""

    base_path = path or _REGISTRY_PATH
    overlay_path = generated_path or _GENERATED_REGISTRY_PATH

    base_entries = _load_registry_entries(base_path)
    overlay_entries: List[Dict[str, Any]] = []
    if overlay_path.exists():
        overlay_entries = _load_registry_entries(overlay_path)

    merged_entries = _merge_entries(base_entries, overlay_entries)
    indicators = {
        entry["id"].lower(): IndicatorDefinition.from_mapping(entry)
        for entry in merged_entries
    }
    return IndicatorRegistry(indicators=indicators)


def clear_registry_cache() -> None:
    """Reset the cached registry (used by tests or live reload hooks)."""

    load_registry.cache_clear()


def _load_registry_entries(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Indicator registry not found at {path}")

    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    entries = raw.get("indicators") or []
    normalized: List[Dict[str, Any]] = []
    for entry in entries:
        entry_id = str(entry.get("id", "")).strip()
        if not entry_id:
            continue
        normalized.append({**entry, "id": entry_id})
    return normalized


def _merge_entries(
    base_entries: List[Dict[str, Any]],
    overlay_entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    merged: Dict[str, Dict[str, Any]] = {
        str(entry.get("id", "")).lower(): dict(entry)
        for entry in base_entries
        if entry.get("id")
    }

    for overlay in overlay_entries:
        identifier = str(overlay.get("id", "")).lower()
        if not identifier:
            continue
        target = merged.get(identifier)
        if target is None:
            merged[identifier] = dict(overlay)
            continue

        _merge_entry(target, overlay)

    return list(merged.values())


def _merge_entry(target: Dict[str, Any], overlay: Dict[str, Any]) -> None:
    for key, value in overlay.items():
        if key == "id" or value in (None, ""):
            continue

        if key == "parameters":
            existing = target.setdefault("parameters", {})
            if isinstance(existing, dict) and isinstance(value, dict):
                for param_name, param_meta in value.items():
                    existing.setdefault(param_name, param_meta)
            continue

        if key in {"supported_timeframes", "tags", "signal_types"}:
            existing_list = target.get(key) or []
            if isinstance(existing_list, list) and isinstance(value, list):
                combined = list(dict.fromkeys([*existing_list, *value]))
                target[key] = combined
            else:
                target[key] = value
            continue

        if key == "default_timeframes":
            existing_list = target.get("supported_timeframes") or []
            if isinstance(existing_list, list) and isinstance(value, list):
                combined = list(dict.fromkeys([*existing_list, *value]))
                target["supported_timeframes"] = combined
            else:
                target["supported_timeframes"] = value
            continue

        if key == "inputs":
            if not target.get(key):
                target[key] = value
            continue

        if key in {"constructors", "package", "ta4j_class"}:
            target[key] = value
            continue

        if key in {"availability", "dataset"}:
            if not target.get(key):
                target[key] = value
            continue

        if not target.get(key):
            target[key] = value