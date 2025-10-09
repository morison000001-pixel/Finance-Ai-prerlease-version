"""Lightweight HTTP façade exposing chart artifacts for downstream orchestrators.

This FastAPI app lists available Solana scalper chart exports and exposes JSON
endpoints that the prompt orchestrator can embed in responses. It now publishes
the unified response envelope described in `orchestrator/response_schema.py`
while keeping backward-compatible payload shortcuts for legacy clients. The app
also mirrors content from `solana-datasets/` under a `/static/` prefix and
provides on-demand PNG/SVG renders of the interactive chart (matching the Dash
dashboard output).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4
from io import BytesIO
from pathlib import Path

import plotly.io as pio
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from .solana_dashboard import (
    DATA_DIR,
    build_figure,
    find_chart_files,
    find_trade_file,
    load_chart_df,
    load_trade_df,
)

from orchestrator.intent_router import IntentResult
from orchestrator.plan_builder import Plan
from orchestrator.response_schema import build_response_envelope

app = FastAPI(title="Solana Dashboard Facade")

app.mount("/static", StaticFiles(directory=DATA_DIR), name="static")

BASE_URL = os.getenv("SOLANA_DASH_BASE_URL", "http://127.0.0.1:8050")
FACADE_USER_ID = os.getenv("SOLANA_FACADE_USER", "facade-service")
FACADE_INTENT = "ArtifactCatalog"


def _dataset_payload(chart_path: Path) -> dict:
    trade_path = find_trade_file(chart_path)
    trade_exists = trade_path is not None and trade_path.exists()
    mtime = datetime.fromtimestamp(chart_path.stat().st_mtime, tz=UTC).isoformat()

    dataset_id = chart_path.stem
    return {
        "id": dataset_id,
        "chart_name": chart_path.name,
        "trade_name": trade_path.name if trade_exists else None,
        "chart_csv_url": f"/static/{chart_path.name}",
        "trade_csv_url": f"/static/{trade_path.name}" if trade_exists else None,
        "dashboard_url": f"{BASE_URL}/?dataset={chart_path.name}",
        "last_modified": mtime,
    }


def _dashboard_artifact(entry: dict) -> dict:
    dataset_id = entry.get("id")
    if not dataset_id:
        return {}
    return {
        "dataset_id": dataset_id,
        "links": {
            "dashboard": entry.get("dashboard_url"),
            "chart_csv": entry.get("chart_csv_url"),
            "trade_csv": entry.get("trade_csv_url"),
            "png": f"/charts/{dataset_id}/download.png",
            "svg": f"/charts/{dataset_id}/download.svg",
        },
        "last_modified": entry.get("last_modified"),
    }


def _build_catalog_envelope(*, prompt: str, entities: dict, datasets: list[dict]) -> dict:
    now = datetime.now(tz=UTC)
    dashboards = [artifact for entry in datasets if (artifact := _dashboard_artifact(entry))]
    chart_files = [entry["chart_name"] for entry in datasets if "chart_name" in entry]

    execution = {
        "status": "SUCCEEDED",
        "metrics": {
            "jobs_total": 1,
            "jobs_succeeded": 1,
            "jobs_failed": 0,
            "datasets_count": len(datasets),
        },
        "jobs": [
            {
                "job_id": f"facade-{uuid4()}",
                "type": "Catalog",
                "runner": "facade",
                "status": "SUCCEEDED",
                "artifacts": {
                    "dashboards": dashboards,
                    "datasets": datasets,
                    "chart_files": chart_files,
                },
                "metadata": {
                    "count": len(datasets),
                    **({"dataset_id": entities["dataset_id"]} if "dataset_id" in entities else {}),
                },
            }
        ],
    }

    intent = IntentResult(
        intent=FACADE_INTENT,
        confidence=1.0,
        entities=entities,
        clarifications=[],
        prompt=prompt,
    )
    plan = Plan(plan_id=str(uuid4()), jobs=[], post_processors=[])
    envelope = build_response_envelope(
        prompt=prompt,
        user_id=FACADE_USER_ID,
        intent=intent,
        plan=plan,
        execution={**execution, "post_processors": []},
        started_at=now,
        finished_at=now,
        flags={"facade": True, **entities},
    )

    # Preserve legacy payload fields for compatibility with existing clients.
    envelope["datasets"] = datasets
    envelope["count"] = len(datasets)
    if "dataset_id" in entities and datasets:
        envelope["dataset"] = datasets[0]

    return envelope


@app.get("/charts")
def list_charts() -> dict:
    chart_files = find_chart_files(DATA_DIR)
    payload = [_dataset_payload(path) for path in chart_files]
    entities = {"resource": "charts", "count": len(payload)}
    return _build_catalog_envelope(prompt="GET /charts", entities=entities, datasets=payload)


@app.get("/charts/{dataset_id}")
def chart_details(dataset_id: str) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")
    payload = _dataset_payload(chart_path)
    entities = {"resource": "charts", "dataset_id": dataset_id}
    return _build_catalog_envelope(prompt=f"GET /charts/{dataset_id}", entities=entities, datasets=[payload])


@app.get("/charts/{dataset_id}/download.{fmt}")
def download_chart_image(dataset_id: str, fmt: str):
    fmt = fmt.lower()
    if fmt not in {"png", "svg"}:
        raise HTTPException(status_code=400, detail="Format must be png or svg.")

    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df_chart = load_chart_df(chart_path)
    trade_path = find_trade_file(chart_path)
    df_trades = load_trade_df(trade_path) if trade_path and trade_path.exists() else None
    figure = build_figure(df_chart, df_trades)

    buffer = BytesIO()
    pio.write_image(figure, buffer, format=fmt, scale=2)
    buffer.seek(0)

    filename = f"{dataset_id}.{fmt}"
    media_type = "image/png" if fmt == "png" else "image/svg+xml"
    return StreamingResponse(buffer, media_type=media_type, headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.get("/healthz")
def healthcheck() -> dict:
    return {"status": "ok", "datasets": len(find_chart_files(DATA_DIR))}
