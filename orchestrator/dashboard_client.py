"""Client utilities for the Solana dashboard façade."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass
class ChartDataset:
    dataset_id: str
    dashboard_url: str
    chart_csv_url: str
    trade_csv_url: Optional[str]
    png_url: str
    svg_url: str
    last_modified: str
    chart_name: Optional[str] = None
    trade_name: Optional[str] = None

    def as_artifact(self) -> Dict[str, Any]:
        payload = {
            "dataset_id": self.dataset_id,
            "links": {
                "dashboard": self.dashboard_url,
                "chart_csv": self.chart_csv_url,
                "trade_csv": self.trade_csv_url,
                "png": self.png_url,
                "svg": self.svg_url,
            },
            "last_modified": self.last_modified,
        }
        if self.chart_name is not None:
            payload["chart_name"] = self.chart_name
        if self.trade_name is not None:
            payload["trade_name"] = self.trade_name
        return payload


def get_facade_base_url() -> Optional[str]:
    url = os.getenv("SOLANA_FACADE_URL")
    if not url:
        return None
    return url.rstrip("/")


def _build_url(base_url: str, path: str) -> str:
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return f"{base_url}{path}" if path.startswith("/") else f"{base_url}/{path}"


def _http_get_json(url: str) -> Dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json"})
    with urlopen(request, timeout=5) as response:
        payload = response.read()
    return json.loads(payload.decode("utf-8"))


def _parse_dataset_entry(base_url: str, entry: Dict[str, Any]) -> Optional[ChartDataset]:
    if not isinstance(entry, dict):
        return None

    chart_name = entry.get("chart_name")
    dataset_id = entry.get("id") or (chart_name or "").rsplit(".", 1)[0]
    chart_csv_path = entry.get("chart_csv_url")
    if not dataset_id or not chart_csv_path:
        return None

    trade_csv_path = entry.get("trade_csv_url")
    dashboard_path = entry.get("dashboard_url") or (f"/?dataset={chart_name}" if chart_name else "/")

    return ChartDataset(
        dataset_id=dataset_id,
        dashboard_url=_build_url(base_url, dashboard_path),
        chart_csv_url=_build_url(base_url, chart_csv_path),
        trade_csv_url=_build_url(base_url, trade_csv_path) if trade_csv_path else None,
        png_url=f"{base_url}/charts/{dataset_id}/download.png",
        svg_url=f"{base_url}/charts/{dataset_id}/download.svg",
        last_modified=entry.get("last_modified", ""),
        chart_name=chart_name,
        trade_name=entry.get("trade_name"),
    )


def fetch_latest_dataset(base_url: str) -> Optional[ChartDataset]:
    try:
        data = _http_get_json(f"{base_url}/charts")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError):
        return None

    datasets = data.get("datasets") or []
    if not datasets:
        return None

    latest_entry = max(datasets, key=lambda d: d.get("last_modified") or "")
    return _parse_dataset_entry(base_url, latest_entry)


def list_datasets(base_url: str) -> List[ChartDataset]:
    try:
        data = _http_get_json(f"{base_url}/charts")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError):
        return []

    datasets = data.get("datasets") or []
    parsed: List[ChartDataset] = []
    for entry in datasets:
        dataset = _parse_dataset_entry(base_url, entry)
        if dataset is not None:
            parsed.append(dataset)
    return parsed


def fetch_dataset(base_url: str, dataset_id: str) -> Optional[ChartDataset]:
    try:
        payload = _http_get_json(f"{base_url}/charts/{dataset_id}")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError):
        return None

    dataset_entry = payload.get("dataset")
    if not dataset_entry:
        datasets = payload.get("datasets") or []
        dataset_entry = datasets[0] if datasets else None
    if not dataset_entry:
        return None

    dataset_entry.setdefault("id", dataset_id)
    if "chart_name" not in dataset_entry and dataset_entry.get("chart_csv_url"):
        path = dataset_entry["chart_csv_url"]
        dataset_entry["chart_name"] = path.split("/")[-1]
    return _parse_dataset_entry(base_url, dataset_entry)


def fetch_indicator_leaderboard(base_url: str, dataset_id: str) -> Optional[Dict[str, Any]]:
    try:
        payload = _http_get_json(f"{base_url}/charts/{dataset_id}/indicators")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None

    payload.setdefault("dataset_id", dataset_id)

    indicators = payload.get("indicators")
    if indicators is None:
        payload["indicators"] = []

    return payload


def fetch_dataset_indicator_stats(base_url: str, dataset_id: str) -> Optional[Dict[str, Any]]:
    return fetch_indicator_leaderboard(base_url, dataset_id)


def fetch_dataset_summary(base_url: str, dataset_id: str) -> Optional[Dict[str, Any]]:
    try:
        payload = _http_get_json(f"{base_url}/charts/{dataset_id}/summary")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None

    payload.setdefault("dataset_id", dataset_id)
    summary = payload.get("summary")
    if isinstance(summary, dict):
        return summary

    return None


def fetch_dataset_signals(base_url: str, dataset_id: str) -> Optional[Dict[str, Any]]:
    try:
        payload = _http_get_json(f"{base_url}/charts/{dataset_id}/signals")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None

    payload.setdefault("dataset_id", dataset_id)
    return payload