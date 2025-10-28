"""Utilities for building structured orchestrator responses."""
from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from .intent_router import IntentResult
from .plan_builder import Plan
from .dashboard_client import (
    fetch_latest_dataset,
    fetch_indicator_leaderboard,
    fetch_dataset_summary,
    get_facade_base_url,
)


def _to_iso(dt: datetime | None) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(UTC).isoformat()


def _aggregate_artifacts(execution: Dict[str, Any] | None) -> Dict[str, list[Any]]:
    charts: list[Any] = []
    chart_files: list[Any] = []
    datasets: list[Any] = []
    logs: list[Any] = []
    dashboards: list[Any] = []
    reports: list[Any] = []

    if not execution:
        return {
            "charts": charts,
            "chart_files": chart_files,
            "datasets": datasets,
            "logs": logs,
            "dashboards": dashboards,
            "reports": reports,
        }

    for job in execution.get("jobs", []):
        artifacts = job.get("artifacts") or {}
        charts.extend(artifacts.get("charts", []))
        chart_files.extend(artifacts.get("chart_files", []))
        datasets.extend(artifacts.get("datasets", []))
        dashboards.extend(artifacts.get("dashboards", []))
        reports.extend(artifacts.get("reports", []))
        if stdout := job.get("stdout"):
            logs.append({"job_id": job.get("job_id"), "stdout": stdout})
        if stderr := job.get("stderr"):
            logs.append({"job_id": job.get("job_id"), "stderr": stderr})

    return {
        "charts": charts,
        "chart_files": chart_files,
        "datasets": datasets,
        "logs": logs,
        "dashboards": dashboards,
        "reports": reports,
    }


def _is_backtest_job(job: Dict[str, Any]) -> bool:
    return job.get("runner") == "java-ta4j" and job.get("type") == "Backtest"


def _should_fetch_dashboard(plan: Plan, execution: Dict[str, Any] | None) -> bool:
    for job in plan.jobs:
        if _is_backtest_job(job):
            return True
    if execution:
        for job in execution.get("jobs", []):
            if isinstance(job, dict) and _is_backtest_job(job):
                return True
    return False


def _fetch_dashboard_artifacts(plan: Plan, execution: Dict[str, Any] | None) -> list[Dict[str, Any]]:
    if not _should_fetch_dashboard(plan, execution):
        return []

    base_url = get_facade_base_url()
    if not base_url:
        return []

    dataset = fetch_latest_dataset(base_url)
    if not dataset:
        return []

    artifact = dataset.as_artifact()
    analytics: dict[str, Any] = {}

    summary = fetch_dataset_summary(base_url, dataset.dataset_id)
    if summary:
        analytics["summary"] = summary

    indicator_leaderboard = fetch_indicator_leaderboard(base_url, dataset.dataset_id)
    if indicator_leaderboard and indicator_leaderboard.get("indicators"):
        analytics["indicator_leaderboard"] = indicator_leaderboard

    if analytics:
        artifact["analytics"] = analytics

    return [artifact]


def _collect_errors(execution: Dict[str, Any] | None) -> list[Dict[str, Any]]:
    errors: list[Dict[str, Any]] = []
    if not execution:
        return errors

    for job in execution.get("jobs", []):
        status = job.get("status", "").upper()
        if status in {"FAILED", "UNSUPPORTED"}:
            errors.append({
                "job_id": job.get("job_id"),
                "runner": job.get("runner"),
                "status": status,
                "message": job.get("error") or job.get("message"),
            })
    for err in execution.get("errors", []):
        if isinstance(err, dict):
            errors.append(err)
        else:
            errors.append({"message": str(err)})
    if execution.get("status") == "FAILED" and not errors:
        errors.append({"message": "Execution failed"})
    return errors


def _collect_warnings(execution: Dict[str, Any] | None) -> list[Dict[str, Any]]:
    warnings: list[Dict[str, Any]] = []
    if not execution:
        return warnings
    for job in execution.get("jobs", []):
        status = job.get("status", "").upper()
        if status in {"SKIPPED", "PARTIAL"}:
            warnings.append({
                "job_id": job.get("job_id"),
                "status": status,
                "message": job.get("message"),
            })
    return warnings


def _collect_plan_insights(plan: Plan) -> Dict[str, Any]:
    combinations: list[Dict[str, Any]] = []
    meta_evaluation: Optional[Dict[str, Any]] = None
    explanations: Optional[Dict[str, Any]] = None

    for job in plan.jobs:
        if not isinstance(job, dict):
            continue
        payload = job.get("payload")
        if not isinstance(payload, dict):
            continue
        strategy = payload.get("strategy")
        if not isinstance(strategy, dict):
            continue
        metadata = strategy.get("metadata")
        if not isinstance(metadata, dict):
            continue

        combos = metadata.get("indicator_combinations")
        if not combinations and isinstance(combos, list):
            combinations = [
                combo for combo in combos
                if isinstance(combo, dict) and combo.get("features")
            ]

        if meta_evaluation is None:
            candidate_meta = metadata.get("meta_evaluation")
            if isinstance(candidate_meta, dict):
                meta_evaluation = deepcopy(candidate_meta)

        if explanations is None:
            candidate_expl = metadata.get("explanations")
            if isinstance(candidate_expl, dict):
                explanations = deepcopy(candidate_expl)

    insights: Dict[str, Any] = {}
    if combinations:
        insights["indicator_combinations"] = combinations
    if meta_evaluation:
        insights["meta_evaluation"] = meta_evaluation
    if explanations:
        insights["explanations"] = explanations
    return insights


def _collect_performance_insights(execution: Dict[str, Any] | None) -> Dict[str, Any]:
    if not execution:
        return {}

    summaries: list[Dict[str, Any]] = []
    for job in execution.get("jobs", []):
        if not isinstance(job, dict):
            continue
        artifacts = job.get("artifacts") or {}
        reports = artifacts.get("reports") or []
        for report in reports:
            if not isinstance(report, dict):
                continue
            payload = report.get("payload")
            if not isinstance(payload, dict):
                continue
            metrics = payload.get("metrics")
            if not isinstance(metrics, dict):
                continue
            positions = payload.get("positions") if isinstance(payload.get("positions"), dict) else {}
            dataset = payload.get("dataset") if isinstance(payload.get("dataset"), dict) else {}

            summary: Dict[str, Any] = {
                "symbol": payload.get("symbol"),
                "timeframe": payload.get("timeframe") or dataset.get("timeframe"),
                "run_label": payload.get("runLabel"),
                "net_profit_pct": metrics.get("netProfitPct"),
                "cagr": metrics.get("cagr"),
                "max_drawdown": metrics.get("maxDrawdown"),
                "sharpe": metrics.get("sharpeRatio"),
                "win_rate": positions.get("winRate") if isinstance(positions, dict) else None,
                "sample_size": metrics.get("sampleSize"),
                "source": report.get("filename"),
            }
            if summary["sample_size"] is None and isinstance(positions, dict):
                summary["sample_size"] = positions.get("total")
            if summary["max_drawdown"] is not None:
                summary["maxDrawdown"] = summary["max_drawdown"]
            if summary["sample_size"] is not None:
                summary["sampleSize"] = summary["sample_size"]
            summaries.append(summary)

    if not summaries:
        return {}
    return {"strategy_performance": summaries}


def build_response_envelope(
    *,
    prompt: str,
    user_id: str,
    intent: IntentResult,
    plan: Plan,
    execution: Dict[str, Any] | None,
    request_id: str | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    data_fetch: Optional[list[Dict[str, Any]]] = None,
    flags: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compose a unified response envelope for CLI/API consumers."""
    request_id = request_id or str(uuid4())
    started_at = started_at or datetime.now(tz=UTC)
    finished_at = finished_at or datetime.now(tz=UTC)
    duration_ms = max(int((finished_at - started_at).total_seconds() * 1000), 0)

    execution_payload = deepcopy(execution) if execution else None
    if not execution_payload:
        execution_payload = {
            "status": "NOT_EXECUTED",
            "jobs": [],
            "metrics": {"jobs_total": 0, "jobs_succeeded": 0, "jobs_failed": 0},
            "post_processors": plan.post_processors,
        }

    artifacts = _aggregate_artifacts(execution_payload)
    dashboard_artifacts = _fetch_dashboard_artifacts(plan, execution_payload)
    if dashboard_artifacts:
        existing_ids = {
            artifact.get("dataset_id")
            for artifact in artifacts.get("dashboards", [])
            if isinstance(artifact, dict)
        }
        for dashboard in dashboard_artifacts:
            if dashboard.get("dataset_id") not in existing_ids:
                artifacts.setdefault("dashboards", []).append(dashboard)
    else:
        artifacts.setdefault("dashboards", [])
    artifacts.setdefault("reports", [])
    errors = _collect_errors(execution_payload)
    warnings = _collect_warnings(execution_payload)

    intent_block = {
        "name": intent.intent,
        "confidence": intent.confidence,
        "entities": intent.entities,
        "clarifications": intent.clarifications,
    }

    plan_block = {
        "plan_id": plan.plan_id,
        "jobs": plan.jobs,
        "post_processors": plan.post_processors,
    }

    insights = _collect_plan_insights(plan)
    performance_insights = _collect_performance_insights(execution_payload)
    if performance_insights:
        if insights:
            insights.update(performance_insights)
        else:
            insights = performance_insights

    data_fetch_items = data_fetch or []
    metadata = {
        "request_id": request_id,
        "prompt": prompt,
        "user_id": user_id,
        "submitted_at": _to_iso(started_at),
        "completed_at": _to_iso(finished_at),
        "duration_ms": duration_ms,
        "flags": flags or {},
    }

    if data_fetch_items:
        total_duration = sum(item.get("duration_ms", 0) for item in data_fetch_items if isinstance(item, dict))
        metadata["data_fetch"] = {
            "count": len(data_fetch_items),
            "total_duration_ms": total_duration,
            "items": data_fetch_items,
        }

    envelope: Dict[str, Any] = {
        "metadata": metadata,
        "intent": intent_block,
        "plan": plan_block,
        "execution": execution_payload,
        "artifacts": artifacts,
        "warnings": [w for w in warnings if w.get("message")],
        "errors": [e for e in errors if e.get("message")],
    }

    if insights:
        envelope["insights"] = insights

    return envelope