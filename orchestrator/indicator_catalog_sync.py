"""Synchronize ta4j catalog descriptors with the orchestrator registry."""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

import yaml

_REGISTRY_HEADER = (
    "# Auto-generated file. Edits will be overwritten by indicator_catalog_sync.py\n"
    "# Source of truth: indicator_registry.yaml (manual overrides) + ta4j catalog JSON\n"
)


@dataclass(slots=True)
class CatalogParameter:
    name: str
    type: str
    varargs: bool = False

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "CatalogParameter":
        return cls(
            name=str(raw.get("name", "arg")),
            type=str(raw.get("type", "java.lang.Object")),
            varargs=bool(raw.get("varargs", False)),
        )


@dataclass(slots=True)
class CatalogConstructor:
    parameters: List[CatalogParameter]

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "CatalogConstructor":
        params = [CatalogParameter.from_mapping(param) for param in raw.get("parameters", [])]
        return cls(parameters=params)


@dataclass(slots=True)
class CatalogEntry:
    id: str
    class_name: str
    simple_name: str
    package_name: str
    abstract_class: bool
    interfaces: List[str]
    constructors: List[CatalogConstructor]

    @classmethod
    def from_mapping(cls, raw: Dict[str, Any]) -> "CatalogEntry":
        return cls(
            id=str(raw.get("id", "")).strip(),
            class_name=str(raw.get("className", "")),
            simple_name=str(raw.get("simpleName", "")),
            package_name=str(raw.get("packageName", "")),
            abstract_class=bool(raw.get("abstractClass", False)),
            interfaces=[str(item) for item in raw.get("interfaces", [])],
            constructors=[
                CatalogConstructor.from_mapping(constructor)
                for constructor in raw.get("constructors", [])
            ],
        )


def load_catalog(path: Path) -> List[CatalogEntry]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = [CatalogEntry.from_mapping(item) for item in data]
    return [entry for entry in entries if entry.id]


def load_manual_registry(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Manual registry not found at {path}")
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def merge_catalog_with_registry(
    manual: Dict[str, Any],
    catalog: Sequence[CatalogEntry],
) -> Dict[str, Any]:
    indicators: List[Dict[str, Any]] = list(manual.get("indicators", []) or [])
    by_id: Dict[str, Dict[str, Any]] = {
        str(entry.get("id", "")).lower(): entry for entry in indicators if entry.get("id")
    }

    for entry in catalog:
        if entry.abstract_class:
            continue
        identifier = entry.id.lower()
        constructors_payload = [
            {
                "parameters": [
                    {
                        "name": param.name,
                        "type": param.type,
                        "varargs": param.varargs,
                    }
                    for param in constructor.parameters
                ]
            }
            for constructor in entry.constructors
        ]

        payload = {
            "id": entry.id,
            "ta4j_class": entry.class_name,
            "package": entry.package_name,
            "constructors": constructors_payload,
            "tags": _infer_tags(entry.package_name, constructors_payload),
        }

        existing = by_id.get(identifier)
        if existing:
            _merge_indicator(existing, payload)
            continue

        new_entry = {
            "id": entry.id,
            "name": _humanize(entry.simple_name) or entry.id.upper(),
            "category": _infer_category(entry.package_name),
            "description": "",
            **payload,
            "inputs": [],
            "parameters": {},
            "supported_timeframes": [],
        }
        indicators.append(new_entry)
        by_id[identifier] = new_entry

    indicators.sort(key=lambda item: item.get("id", ""))
    return {"indicators": indicators}


def write_registry(path: Path, data: Dict[str, Any]) -> None:
    serialized = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    path.write_text(_REGISTRY_HEADER + serialized, encoding="utf-8")


def _merge_indicator(target: Dict[str, Any], overlay: Dict[str, Any]) -> None:
    for key, value in overlay.items():
        if key == "id" or value in (None, ""):
            continue

        if key == "constructors":
            target[key] = value
            continue

        if key == "tags":
            current = target.get(key) or []
            if isinstance(current, list):
                additions = value if isinstance(value, list) else [value]
                target[key] = list(dict.fromkeys([*current, *additions]))
            else:
                target[key] = value
            continue

        target[key] = value


def _infer_category(package_name: str) -> str:
    package_lower = package_name.lower()
    mapping = {
        ".momentum": "momentum",
        ".trend": "trend",
        ".volume": "volume",
        ".volatility": "volatility",
        ".statistics": "statistics",
        ".pattern": "pattern",
        ".bollinger": "volatility",
    }
    for fragment, category in mapping.items():
        if fragment in package_lower:
            return category
    return "uncategorized"


def _infer_tags(package_name: str, constructors_payload: Iterable[Dict[str, Any]]) -> List[str]:
    tags: List[str] = []
    category = _infer_category(package_name)
    if category != "uncategorized":
        tags.append(category)
    if constructors_payload:
        tags.append("ta4j")
    return list(dict.fromkeys(tags))


def _humanize(simple_name: str) -> str:
    if not simple_name:
        return ""
    trimmed = simple_name.replace("Indicator", "").strip()
    if not trimmed:
        trimmed = simple_name
    humanized = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", trimmed)
    humanized = humanized.replace("_", " ").strip()
    return re.sub(r"\s+", " ", humanized)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sync ta4j catalog with orchestrator registry")
    parser.add_argument("catalog", type=Path, help="Path to ta4j catalog JSON")
    parser.add_argument(
        "--manual",
        type=Path,
        default=Path(__file__).with_name("indicator_registry.yaml"),
        help="Path to manual registry overrides",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).with_name("indicator_registry.generated.yaml"),
        help="Output path for the generated registry",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not write files; print a short summary instead",
    )
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    catalog_entries = load_catalog(args.catalog)
    manual_registry = load_manual_registry(args.manual)
    merged = merge_catalog_with_registry(manual_registry, catalog_entries)

    if args.dry_run:
        print(json.dumps({"indicators": len(merged.get("indicators", []))}, indent=2))
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_registry(args.output, merged)
    print(f"Wrote {len(merged.get('indicators', []))} indicators to {args.output}")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
