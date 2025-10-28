"""Execute orchestration plans by dispatching jobs to local runners."""
from __future__ import annotations

import subprocess
from datetime import UTC, datetime
import json
import sys
from time import monotonic
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .plan_builder import Plan
from .market_data import BinanceDataService, BinanceDataError, DatasetInfo


class ExecutionError(RuntimeError):
    """Raised when a job fails to execute."""


def execute_plan(plan: Plan, *, base_dir: Path | None = None, dry_run: bool = False) -> Dict[str, Any]:
    """Execute the supplied plan and return a structured result."""
    if base_dir is None:
        base_dir = Path(__file__).resolve().parents[1]
    results: List[Dict[str, Any]] = []
    started_at = datetime.now(tz=UTC)
    timer = monotonic()

    data_fetch_reports: List[Dict[str, Any]] = []
    if not dry_run:
        data_fetch_reports = _prepare_datasets(plan)

    for job in plan.jobs:
        job_result = execute_job(job, base_dir=base_dir, dry_run=dry_run)
        results.append(job_result)

    finished_at = datetime.now(tz=UTC)
    duration_ms = max(int((monotonic() - timer) * 1000), 0)

    status = _summarize_status(results)
    metrics = _collect_metrics(results)
    errors = [job for job in results if job.get("status") == "FAILED"]

    return {
        "plan_id": plan.plan_id,
        "status": status,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_ms": duration_ms,
        "jobs": results,
        "metrics": metrics,
        "errors": [
            {
                "job_id": err.get("job_id"),
                "message": err.get("error") or err.get("message"),
                "runner": err.get("runner"),
            }
            for err in errors
        ],
        "post_processors": plan.post_processors,
        "data_fetch": data_fetch_reports,
    }


def execute_job(job: Dict[str, Any], *, base_dir: Path, dry_run: bool) -> Dict[str, Any]:
    job_type = job.get("type")
    runner = job.get("runner")
    payload = job.get("payload", {})
    job_id = job.get("job_id")
    job_started = datetime.now(tz=UTC)
    timer = monotonic()

    if dry_run:
        result = {
            "job_id": job_id,
            "type": job_type,
            "runner": runner,
            "status": "SKIPPED",
            "message": "Dry-run: command not executed",
            "payload": payload,
        }
        result["started_at"] = job_started.isoformat()
        result["finished_at"] = datetime.now(tz=UTC).isoformat()
        result["duration_ms"] = max(int((monotonic() - timer) * 1000), 0)
        return result

    if runner == "java-ta4j" and job_type == "Backtest":
        result = _run_backtest(job_id, job_type, payload, base_dir)
    elif runner == "python-ml" and job_type in {"Signal", "Scan", "HoldAdvice"}:
        result = _run_python_ml(job_id, job_type, payload, base_dir)
    else:
        result = {
            "job_id": job_id,
            "type": job_type,
            "runner": runner,
            "status": "UNSUPPORTED",
            "message": "No executor implemented for this job.",
        }

    finished_at = datetime.now(tz=UTC)
    if isinstance(result, dict):
        result.setdefault("job_id", job_id)
        result.setdefault("type", job_type)
        result.setdefault("runner", runner)
        result.setdefault("status", "FAILED")
        result["started_at"] = job_started.isoformat()
        result["finished_at"] = finished_at.isoformat()
        result["duration_ms"] = max(int((monotonic() - timer) * 1000), 0)
    return result


def _run_python_ml(job_id: str, job_type: str, payload: Dict[str, Any], base_dir: Path) -> Dict[str, Any]:
    runner_script = base_dir / "ml" / "service_runner.py"
    if not runner_script.exists():
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "python-ml",
            "status": "FAILED",
            "error": "ML service runner script not found",
        }

    command = [sys.executable, str(runner_script), "--job-type", job_type]
    envelope = {
        "job_id": job_id,
        "job_type": job_type,
        "payload": payload,
    }

    try:
        process = subprocess.run(
            command,
            cwd=base_dir / "ml",
            input=json.dumps(envelope),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "python-ml",
            "status": "FAILED",
            "error": f"Failed to invoke ML runner: {exc}",
        }

    stdout = process.stdout or ""
    stderr = process.stderr or ""

    if process.returncode != 0:
        message = stderr.strip() or stdout.strip() or "ML job failed"
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "python-ml",
            "status": "FAILED",
            "error": message,
            "stdout": stdout,
            "stderr": stderr,
        }

    try:
        payload_out = json.loads(stdout or "{}")
    except json.JSONDecodeError as exc:
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "python-ml",
            "status": "FAILED",
            "error": f"Invalid ML runner output: {exc}",
            "stdout": stdout,
            "stderr": stderr,
        }

    if not isinstance(payload_out, dict):
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "python-ml",
            "status": "FAILED",
            "error": "ML runner output must be a JSON object",
            "stdout": stdout,
            "stderr": stderr,
        }

    payload_out.setdefault("job_id", job_id)
    payload_out.setdefault("type", job_type)
    payload_out.setdefault("runner", "python-ml")
    if stdout:
        payload_out.setdefault("stdout", stdout)
    if stderr:
        payload_out.setdefault("stderr", stderr)
    return payload_out


def _run_backtest(job_id: str, job_type: str, payload: Dict[str, Any], base_dir: Path) -> Dict[str, Any]:
    mvn_path = base_dir / "apache-maven-3.9.6" / "apache-maven-3.9.6" / "bin" / "mvn"
    data_dir = base_dir / "solana-datasets"
    data_dir.mkdir(exist_ok=True)

    before_files = _snapshot_files(data_dir)

    exec_args = _build_backtest_args(payload)
    command = [
        str(mvn_path),
        "-pl",
        "ta4j-examples",
        "exec:java",
        f"-Dexec.args={exec_args}",
    ]

    process = subprocess.run(command, cwd=base_dir, capture_output=True, text=True)
    stdout = process.stdout
    stderr = process.stderr

    if process.returncode != 0:
        message = stderr.strip() or stdout.strip() or "Backtest job failed"
        return {
            "job_id": job_id,
            "type": job_type,
            "runner": "java-ta4j",
            "status": "FAILED",
            "error": message,
            "stdout": stdout,
            "stderr": stderr,
        }

    after_files = _snapshot_files(data_dir)
    new_files = sorted(after_files - before_files)

    chart_html: List[str] = []
    chart_files: List[str] = []
    dataset_files: List[str] = []
    performance_reports: List[Dict[str, Any]] = []

    for path in new_files:
        if path.name.endswith("_scalper_chart.csv") or "_scalper_chart_" in path.name:
            html = _render_chart(path, base_dir)
            chart_html.append(html)
            chart_files.append(path.name)
            path.unlink(missing_ok=True)
        elif "_scalper_trades" in path.stem and path.suffix == ".csv":
            dataset_files.append(path.name)
        elif path.name.endswith("_performance.json"):
            try:
                contents = path.read_text(encoding="utf-8")
                payload = json.loads(contents) if contents.strip() else {}
            except (OSError, json.JSONDecodeError) as exc:
                performance_reports.append({
                    "filename": path.name,
                    "error": str(exc),
                })
            else:
                performance_reports.append({
                    "filename": path.name,
                    "payload": payload if isinstance(payload, dict) else {},
                })

    result: Dict[str, Any] = {
        "job_id": job_id,
        "type": job_type,
        "runner": "java-ta4j",
        "status": "SUCCEEDED",
        "stdout": stdout,
        "stderr": stderr,
        "artifacts": {
            "charts": chart_html,
            "chart_files": chart_files,
            "datasets": dataset_files,
            "reports": performance_reports,
        },
    }
    summaries = [report.get("payload") for report in performance_reports if isinstance(report.get("payload"), dict)]
    if summaries:
        result["performance"] = summaries
    return result
def _prepare_datasets(plan: Plan) -> List[Dict[str, Any]]:
    service = BinanceDataService()
    reports: List[Dict[str, Any]] = []
    cache: Dict[Tuple[str, str, str, str], DatasetInfo] = {}

    for job in plan.jobs:
        payload = job.get("payload", {})
        dataset = payload.setdefault("dataset", {})
        source = str(dataset.get("source", "binance")).lower()
        if source != "binance":
            continue

        if dataset.get("cache_path"):
            continue

        symbol = str(payload.get("symbol") or dataset.get("symbol") or "SOLUSDT").upper()
        interval = str(dataset.get("interval") or payload.get("timeframe", "1m")).lower()
        lookback = str(dataset.get("lookback", "1y"))
        end_value = dataset.get("end_time")
        end_dt: Optional[datetime] = None
        if isinstance(end_value, str) and end_value:
            try:
                end_dt = datetime.fromisoformat(end_value)
            except ValueError:
                end_dt = None
        elif isinstance(end_value, datetime):
            end_dt = end_value

        if end_dt and end_dt.tzinfo is None:
            end_dt = end_dt.replace(tzinfo=UTC)

        cache_key = (symbol, interval, lookback, end_dt.isoformat() if end_dt else "")
        info = cache.get(cache_key)
        if info is None:
            try:
                info = service.ensure_dataset(
                    symbol=symbol,
                    interval=interval,
                    lookback=lookback,
                    end_time=end_dt,
                )
            except BinanceDataError as exc:
                raise ExecutionError(f"Failed to fetch Binance klines for {symbol}: {exc}") from exc
            cache[cache_key] = info
            reports.append(info.to_dict())

        dataset["cache_path"] = str(info.path)
        dataset["cache_source"] = info.source
        dataset["cache_rows"] = info.rows
        dataset["cache_duration_ms"] = info.duration_ms
        dataset["cache_window"] = {
            "start": info.start_time.astimezone(UTC).isoformat(),
            "end": info.end_time.astimezone(UTC).isoformat(),
        }
        metadata = dataset.setdefault("metadata", {})
        metadata["symbol"] = symbol
        metadata["interval"] = interval
        metadata["lookback"] = lookback
        metadata["end_time"] = dataset.get("end_time")

    return reports


def _summarize_status(results: List[Dict[str, Any]]) -> str:
    statuses = {result.get("status", "").upper() for result in results}
    if not statuses:
        return "NOT_EXECUTED"
    if "FAILED" in statuses:
        return "FAILED"
    if statuses.issubset({"SKIPPED"}):
        return "SKIPPED"
    if "UNSUPPORTED" in statuses or "PARTIAL" in statuses:
        return "PARTIAL"
    if statuses.issubset({"SUCCEEDED"}):
        return "SUCCEEDED"
    return "PARTIAL"


def _collect_metrics(results: List[Dict[str, Any]]) -> Dict[str, int]:
    total = len(results)
    succeeded = sum(1 for result in results if result.get("status") == "SUCCEEDED")
    failed = sum(1 for result in results if result.get("status") == "FAILED")
    skipped = sum(1 for result in results if result.get("status") == "SKIPPED")
    unsupported = sum(1 for result in results if result.get("status") == "UNSUPPORTED")
    return {
        "jobs_total": total,
        "jobs_succeeded": succeeded,
        "jobs_failed": failed,
        "jobs_skipped": skipped,
        "jobs_unsupported": unsupported,
    }


def _build_backtest_args(payload: Dict[str, Any]) -> str:
    symbol = payload.get("symbol", "SOLUSDT")
    dataset = payload.get("dataset", {})
    lookback = dataset.get("lookback", "1y")
    source = dataset.get("source", "synthetic").lower()
    timeframe = payload.get("timeframe", "1m")
    ml_filter = payload.get("ml_filter", {})

    args = [f"--symbol={symbol}"]

    if source == "synthetic":
        args.append("--synthetic")
    elif source == "binance":
        args.append("--exchange=BINANCE")

    args.append(f"--range={lookback}")
    args.append(f"--timeframe={timeframe}")

    if ml_filter.get("enabled", True):
        model_path = ml_filter.get("model_path", "ml/models/solana_scalper_xgb.json")
        threshold = ml_filter.get("threshold", 0.6)
        args.append(f"--ml-model={model_path}")
        args.append(f"--ml-threshold={threshold}")

    cache_path = dataset.get("cache_path")
    if cache_path:
        args.append(f"--dataset={cache_path}")

    strategy = payload.get("strategy", {})
    if strategy_name := strategy.get("name"):
        args.append(f"--strategy={strategy_name}")

    if run_label := payload.get("run_label"):
        args.append(f"--run-label={run_label}")

    return " ".join(args)


def _snapshot_files(directory: Path) -> set[Path]:
    if not directory.exists():
        return set()
    return {p for p in directory.iterdir() if p.is_file()}


def _render_chart(csv_path: Path, base_dir: Path) -> str:
    script = base_dir / "ml" / "visualize_chart.py"
    command = [
        str(Path("/root/gdrive_venv/bin/python")),
        str(script),
        "--chart-csv",
        str(csv_path),
        "--limit",
        "5000",
    ]
    process = subprocess.run(command, cwd=base_dir / "ml", capture_output=True, text=True)
    if process.returncode != 0:
        return f"<!-- Failed to render chart: {process.stderr.strip()} -->"
    return process.stdout