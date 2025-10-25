from __future__ import annotations

import json
from pathlib import Path

import yaml

from orchestrator.indicator_registry import load_registry, clear_registry_cache


def _write_yaml(path: Path, payload: dict) -> None:
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")


def test_load_registry_merges_generated_overlay(tmp_path: Path) -> None:
    manual_path = tmp_path / "registry.yaml"
    generated_path = tmp_path / "registry.generated.yaml"

    manual_payload = {
        "indicators": [
            {
                "id": "rsi",
                "name": "Relative Strength Index",
                "category": "momentum",
                "description": "Manual description",
                "ta4j_class": "legacy.RSI",
                "inputs": [{"type": "price_series", "field": "close"}],
                "parameters": {
                    "period": {
                        "type": "int",
                        "default": 14,
                    }
                },
                "supported_timeframes": ["1h"],
                "tags": ["oscillator"],
            }
        ]
    }
    generated_payload = {
        "indicators": [
            {
                "id": "rsi",
                "ta4j_class": "org.ta4j.core.indicators.RSIIndicator",
                "package": "org.ta4j.core.indicators",
                "constructors": [
                    {
                        "parameters": [
                            {
                                "name": "indicator",
                                "type": "org.ta4j.core.Indicator",
                                "varargs": False,
                            },
                            {
                                "name": "barCount",
                                "type": "int",
                                "varargs": False,
                            },
                        ]
                    }
                ],
                "tags": ["ta4j"],
            }
        ]
    }

    _write_yaml(manual_path, manual_payload)
    _write_yaml(generated_path, generated_payload)

    clear_registry_cache()
    registry = load_registry(path=manual_path, generated_path=generated_path)

    indicator = registry.get("rsi")
    assert indicator.name == "Relative Strength Index"
    assert indicator.description == "Manual description"
    assert indicator.ta4j_class == "org.ta4j.core.indicators.RSIIndicator"
    assert indicator.package == "org.ta4j.core.indicators"
    assert {param.name for param in indicator.constructors[0].parameters} == {
        "indicator",
        "barCount",
    }
    assert indicator.parameters["period"].default == 14
    assert set(indicator.tags) == {"oscillator", "ta4j"}
