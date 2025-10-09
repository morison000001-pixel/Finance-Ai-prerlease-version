from fastapi.testclient import TestClient

from ui.http_facade import app


client = TestClient(app)


def test_list_charts_returns_envelope():
    response = client.get("/charts")
    assert response.status_code == 200
    payload = response.json()

    assert "metadata" in payload
    assert payload.get("count") == len(payload.get("datasets", []))
    assert payload["metadata"].get("flags", {}).get("resource") == "charts"
    assert "artifacts" in payload
    assert isinstance(payload["artifacts"].get("dashboards", []), list)


def test_chart_details_returns_envelope():
    listing = client.get("/charts").json()
    datasets = listing.get("datasets", [])
    if not datasets:
        return  # nothing to validate against

    dataset_id = datasets[0]["id"]
    detail_response = client.get(f"/charts/{dataset_id}")
    assert detail_response.status_code == 200

    detail = detail_response.json()
    assert detail["dataset"]["id"] == dataset_id
    assert detail["metadata"].get("flags", {}).get("dataset_id") == dataset_id
