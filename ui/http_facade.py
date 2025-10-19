"""Lightweight HTTP façade exposing chart artifacts for downstream orchestrators.

This FastAPI app lists available Solana scalper chart exports and exposes JSON
endpoints that the prompt orchestrator can embed in responses. It now publishes
the unified response envelope described in `orchestrator/response_schema.py`
while keeping backward-compatible payload shortcuts for legacy clients. The app
also mirrors content from `solana-datasets/` under a `/static/` prefix,
provides on-demand PNG/SVG renders of the interactive chart (matching the Dash
dashboard output), and surfaces indicator leaderboard metrics for downstream
clients.
"""

from __future__ import annotations

import math
import os
from datetime import UTC, datetime
from uuid import uuid4
from io import BytesIO
from pathlib import Path

import plotly.io as pio
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from analytics import (
    IndicatorLeaderboardRecord,
    PortfolioHeatmapRecord,
    SymbolTimeframeSummaryRecord,
)
from analytics.feature_store import (
    FeatureStoreUnavailable,
    list_indicator_leaderboard,
    list_portfolio_heatmap,
    list_symbol_timeframe_summary,
)

from .solana_dashboard import (
    DATA_DIR,
    INDICATOR_FLAG_LABELS,
    build_figure,
    compute_indicator_leaderboard,
    find_chart_files,
    find_trade_file,
    load_chart_df,
    load_trade_df,
    summarize_signal_context,
    summarize_stats,
)

from orchestrator.intent_router import IntentResult
from orchestrator.plan_builder import Plan
from orchestrator.response_schema import build_response_envelope
from ml.insights import (
    get_indicator_combination_recommender,
    get_explainability_engine,
)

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


def _clean_float(value: float | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _serialize_timestamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    return str(value)


def _indicator_payload(record: IndicatorLeaderboardRecord) -> dict:
    ingested_at = record.ingested_at
    if isinstance(ingested_at, datetime):
        ingested_iso = ingested_at.astimezone(UTC).isoformat()
    else:
        ingested_iso = str(ingested_at)

    return {
        "dataset_id": record.dataset_id,
        "source_path": record.source_path,
        "symbol": record.symbol,
        "timeframe": record.timeframe,
        "run_label": record.run_label,
        "rank": record.rank,
        "trades_total": record.trades_total,
        "win_rate": record.win_rate,
        "expectancy": record.expectancy,
        "avg_return_pct": record.avg_return_pct,
        "net_return_pct": record.net_return_pct,
        "hold_minutes_avg": record.hold_minutes_avg,
        "ingested_at": ingested_iso,
        "tags": record.tags,
    }


def _heatmap_payload(record: PortfolioHeatmapRecord) -> dict:
    return {
        "symbol": record.symbol,
        "timeframe": record.timeframe,
        "expectancy_best": _clean_float(record.expectancy_best),
        "expectancy_avg": _clean_float(record.expectancy_avg),
        "win_rate_avg": _clean_float(record.win_rate_avg),
        "trades_total": record.trades_total,
        "run_count": record.run_count,
    }


def _timeframe_summary_payload(record: SymbolTimeframeSummaryRecord) -> dict:
    return {
        "dataset_id": record.dataset_id,
        "source_path": record.source_path,
        "symbol": record.symbol,
        "timeframe": record.timeframe,
        "run_label": record.run_label,
        "trades_total": record.trades_total,
        "win_rate": _clean_float(record.win_rate),
        "expectancy": _clean_float(record.expectancy),
        "avg_return_pct": _clean_float(record.avg_return_pct),
        "net_return_pct": _clean_float(record.net_return_pct),
        "hold_minutes_avg": _clean_float(record.hold_minutes_avg),
        "ingested_at": record.ingested_at.astimezone(UTC).isoformat(),
        "tags": record.tags,
    }


@app.get("/charts/{dataset_id}/indicators")
def chart_indicator_stats(dataset_id: str) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    trade_path = find_trade_file(chart_path)
    if trade_path is None or not trade_path.exists():
        raise HTTPException(status_code=404, detail="Trade dataset not found for this chart.")

    df_trades = load_trade_df(trade_path)
    leaderboard, baseline = compute_indicator_leaderboard(df_trades)

    indicators = []
    for item in leaderboard:
        win_rate = _clean_float(item["win_rate"])
        avg_return = _clean_float(item["avg_return"])
        delta = None
        if win_rate is not None and baseline is not None and not math.isnan(baseline):
            delta = win_rate - baseline

        indicators.append(
            {
                "id": item["id"],
                "label": item["label"],
                "activations": item["activations"],
                "activation_share": _clean_float(item["activation_share"]),
                "win_rate": win_rate,
                "avg_return": avg_return,
                "delta_vs_baseline": _clean_float(delta),
                "display_name": INDICATOR_FLAG_LABELS.get(item["id"], item["label"]),
            }
        )

    return {
        "dataset_id": dataset_id,
        "baseline_win_rate": _clean_float(baseline),
        "count": len(indicators),
        "indicators": indicators,
    }


@app.get("/insights/indicator-combinations")
def indicator_combinations_endpoint(
    symbol: str = Query("SOLUSDT", description="Target symbol, e.g. SOLUSDT"),
    timeframe: str = Query("1m", description="Target timeframe, e.g. 1m"),
    top_n: int = Query(5, ge=1, le=10, description="Maximum number of combinations to return"),
    min_support: int = Query(10, ge=0, le=10_000, description="Minimum positive support threshold"),
) -> dict:
    symbol_normalized = symbol.upper()
    timeframe_normalized = timeframe.lower()

    recommender = get_indicator_combination_recommender()
    combinations = recommender.recommend(
        symbol=symbol_normalized,
        timeframe=timeframe_normalized,
        top_n=top_n,
        min_support=min_support,
    )

    explainability = get_explainability_engine().signal_explanations()

    return {
        "symbol": symbol_normalized,
        "timeframe": timeframe_normalized,
        "count": len(combinations),
        "combinations": [combo.as_dict() for combo in combinations],
        "explanations": explainability,
    }


@app.get("/analytics/indicator-leaderboard")
def global_indicator_leaderboard(
    per_group: int = Query(3, ge=1, le=10, description="Number of entries per symbol/timeframe bucket"),
    symbol: str | None = Query(None, description="Filter by exact symbol, e.g. SOLUSDT"),
    timeframe: str | None = Query(None, description="Filter by timeframe, e.g. 1h"),
    min_trades: int = Query(5, ge=0, le=100_000, description="Discard runs with fewer trades"),
) -> dict:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        raise HTTPException(status_code=503, detail="Feature store not configured")

    try:
        records = list_indicator_leaderboard(
            Path(store_env),
            per_group=per_group,
            symbol=symbol,
            timeframe=timeframe,
            min_trades=min_trades,
        )
    except FeatureStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = [_indicator_payload(record) for record in records]
    return {
        "count": len(payload),
        "per_group": per_group,
        "symbol": symbol,
        "timeframe": timeframe,
        "min_trades": min_trades,
        "items": payload,
    }


@app.get("/analytics/portfolio-heatmap")
def portfolio_heatmap(
    symbol: str | None = Query(None, description="Filter by exact symbol, e.g. SOLUSDT"),
    timeframe: str | None = Query(None, description="Filter by timeframe, e.g. 1h"),
    min_trades: int = Query(5, ge=0, le=100_000, description="Discard runs with fewer trades"),
) -> dict:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        raise HTTPException(status_code=503, detail="Feature store not configured")

    try:
        records = list_portfolio_heatmap(
            Path(store_env),
            symbol=symbol,
            timeframe=timeframe,
            min_trades=min_trades,
        )
    except FeatureStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = [_heatmap_payload(record) for record in records]
    best_expectancies = [record.expectancy_best for record in records if not math.isnan(record.expectancy_best)]
    win_rate_avgs = [record.win_rate_avg for record in records if not math.isnan(record.win_rate_avg)]

    summary = {
        "runs_total": sum(record.run_count for record in records),
        "trades_total": sum(record.trades_total for record in records),
        "buckets": len(records),
        "expectancy_best_max": _clean_float(max(best_expectancies) if best_expectancies else None),
        "win_rate_avg_max": _clean_float(max(win_rate_avgs) if win_rate_avgs else None),
    }

    return {
        "count": len(payload),
        "symbol": symbol,
        "timeframe": timeframe,
        "min_trades": min_trades,
        "summary": summary,
        "items": payload,
    }


@app.get("/analytics/symbol/{symbol}/timeframe-summary")
def symbol_timeframe_summary(
    symbol: str,
    min_trades: int = Query(5, ge=0, le=100_000, description="Discard runs with fewer trades"),
    limit: int | None = Query(None, ge=1, le=100, description="Optional cap on number of timeframe buckets"),
) -> dict:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        raise HTTPException(status_code=503, detail="Feature store not configured")

    try:
        records = list_symbol_timeframe_summary(
            Path(store_env),
            symbol=symbol,
            min_trades=min_trades,
            limit=limit,
        )
    except FeatureStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = [_timeframe_summary_payload(record) for record in records]

    return {
        "count": len(payload),
        "symbol": symbol,
        "min_trades": min_trades,
        "limit": limit,
        "items": payload,
    }


@app.get("/charts/{dataset_id}/summary")
def chart_summary(dataset_id: str) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df_chart = load_chart_df(chart_path)
    trade_path = find_trade_file(chart_path)
    df_trades = load_trade_df(trade_path) if trade_path and trade_path.exists() else None

    stats = summarize_stats(df_chart, df_trades)

    summary = {
        "bars": stats.get("bars"),
        "last_bar": _serialize_timestamp(stats.get("last_bar")),
        "entries": stats.get("entries"),
        "exits": stats.get("exits"),
        "equity_multiple": _clean_float(stats.get("equity_multiple")),
        "trade_count": stats.get("trade_count"),
        "win_rate": _clean_float(stats.get("win_rate")),
        "avg_hold": _clean_float(stats.get("avg_hold")),
        "avg_return": _clean_float(stats.get("avg_return")),
    }

    return {
        "dataset_id": dataset_id,
        "summary": summary,
        "has_trades": df_trades is not None and not df_trades.empty,
    }


@app.get("/charts/{dataset_id}/signals")
def chart_signals(dataset_id: str) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df_chart = load_chart_df(chart_path)
    trade_path = find_trade_file(chart_path)
    df_trades = load_trade_df(trade_path) if trade_path and trade_path.exists() else None

    summary = summarize_signal_context(df_chart, df_trades)
    return {"dataset_id": dataset_id, **summary}


def _normalize_value(value):
    if hasattr(value, "item"):
        try:
            value = value.item()
        except Exception:  # pragma: no cover - defensive fallback
            value = value

    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)
    if isinstance(value, int):
        return int(value)
    return value


def _serialize_dataframe(df, limit: int | None = None) -> list[dict]:
    if limit is not None and limit >= 0:
        df = df.head(limit)
    records = df.to_dict(orient="records")
    normalized: list[dict] = []
    for record in records:
        normalized.append({key: _normalize_value(value) for key, value in record.items()})
    return normalized


@app.get("/charts/{dataset_id}/trades.json")
def chart_trades_json(
    dataset_id: str,
    limit: int | None = Query(None, ge=0, le=50_000, description="Optional cap on number of trade rows"),
) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    trade_path = find_trade_file(chart_path)
    if trade_path is None or not trade_path.exists():
        raise HTTPException(status_code=404, detail="Trade dataset not found for this chart.")

    df_trades = load_trade_df(trade_path)
    rows = _serialize_dataframe(df_trades, limit=limit)
    return {
        "dataset_id": dataset_id,
        "source": trade_path.name,
        "total_rows": len(df_trades),
        "limit": limit,
        "columns": list(df_trades.columns),
        "data": rows,
    }


@app.get("/charts/{dataset_id}/chart.json")
def chart_bars_json(
    dataset_id: str,
    limit: int | None = Query(None, ge=0, le=50_000, description="Optional cap on number of chart rows"),
) -> dict:
    chart_path = DATA_DIR / f"{dataset_id}.csv"
    if not chart_path.exists():
        raise HTTPException(status_code=404, detail="Dataset not found.")

    df_chart = load_chart_df(chart_path)
    rows = _serialize_dataframe(df_chart, limit=limit)
    return {
        "dataset_id": dataset_id,
        "source": chart_path.name,
        "total_rows": len(df_chart),
        "limit": limit,
        "columns": list(df_chart.columns),
        "data": rows,
    }


@app.get("/healthz")
def healthcheck() -> dict:
    return {"status": "ok", "datasets": len(find_chart_files(DATA_DIR))}
