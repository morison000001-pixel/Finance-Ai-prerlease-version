from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient  # type: ignore

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from orchestrator.conversation.api import app


def test_indicator_explorer_endpoint_filters_indicators_and_strategies() -> None:
    client = TestClient(app)
    response = client.get("/v1/indicators/explore", params={"category": "fusion"})

    assert response.status_code == 200
    payload = response.json()

    assert payload["updatedAt"]
    assert payload["datasetVersion"].startswith("registry-")

    indicators = payload["indicators"]
    assert indicators, "expected at least one indicator in fusion category"
    assert all(indicator["category"].lower() == "fusion" for indicator in indicators)
    assert all("availability" in indicator for indicator in indicators)

    indicator_ids = {indicator["id"] for indicator in indicators}
    for strategy in payload["strategies"]:
        assert any(ind in indicator_ids for ind in strategy["indicators"])


def test_indicator_explorer_include_all_strategies_flag() -> None:
    client = TestClient(app)

    baseline = client.get("/v1/indicators/explore", params={"category": "fusion"})
    expanded = client.get(
        "/v1/indicators/explore",
        params={"category": "fusion", "includeAllStrategies": "true"},
    )

    assert baseline.status_code == 200
    assert expanded.status_code == 200

    baseline_ids = {item["id"] for item in baseline.json()["strategies"]}
    expanded_ids = {item["id"] for item in expanded.json()["strategies"]}

    assert "strategy.breakout_shield.v2" not in baseline_ids
    assert "strategy.breakout_shield.v2" in expanded_ids


def test_catalog_indicators_endpoint_supports_search() -> None:
    client = TestClient(app)
    response = client.get("/v1/catalog/indicators", params={"search": "sma"})

    assert response.status_code == 200
    indicators = response.json()
    assert indicators
    assert any("sma" in indicator["id"] for indicator in indicators)


def test_catalog_strategies_endpoint_filters_by_indicator_and_risk() -> None:
    client = TestClient(app)
    response = client.get(
        "/v1/catalog/strategies",
        params={"indicator": "fusion.signal_matrix.v1", "risk_level": "low"},
    )

    assert response.status_code == 200
    strategies = response.json()
    assert strategies
    assert all("fusion.signal_matrix.v1" in item["indicators"] for item in strategies)
    assert all(item["riskLevel"].lower() == "low" for item in strategies)
