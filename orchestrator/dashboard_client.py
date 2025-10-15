"""Client utilities for the Solana dashboard façade."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional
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

    def as_artifact(self) -> Dict[str, Any]:
        return {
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


def fetch_latest_dataset(base_url: str) -> Optional[ChartDataset]:
    try:
        data = _http_get_json(f"{base_url}/charts")
    except (URLError, HTTPError, TimeoutError, json.JSONDecodeError):
        return None

    datasets = data.get("datasets") or []
    if not datasets:
        return None

    latest_entry = max(
        datasets,
        key=lambda d: d.get("last_modified") or "",
    )

    chart_name = latest_entry.get("chart_name")
    dataset_id = latest_entry.get("id") or (chart_name or "").rsplit(".", 1)[0]

    chart_csv_url = _build_url(base_url, latest_entry.get("chart_csv_url", ""))
    trade_csv_path = latest_entry.get("trade_csv_url")
    trade_csv_url = _build_url(base_url, trade_csv_path) if trade_csv_path else None
    dashboard_url = latest_entry.get("dashboard_url") or f"{base_url}/?dataset={chart_name}"
    png_url = f"{base_url}/charts/{dataset_id}/download.png"
    svg_url = f"{base_url}/charts/{dataset_id}/download.svg"

    return ChartDataset(
        dataset_id=dataset_id,
        dashboard_url=dashboard_url,
        chart_csv_url=chart_csv_url,
        trade_csv_url=trade_csv_url,
        png_url=png_url,
        svg_url=svg_url,
        last_modified=latest_entry.get("last_modified", ""),
    )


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