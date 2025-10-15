from pathlib import Path

from orchestrator.executor import execute_job


def _base_dir() -> Path:
    return Path(__file__).resolve().parents[2]


def test_python_ml_signal_job_succeeds():
    base_dir = _base_dir()
    job = {
        "job_id": "job-ml-1",
        "type": "Signal",
        "runner": "python-ml",
        "payload": {
            "symbol": "SOLUSDT",
            "timeframe": "1h",
            "ml_filter": {"threshold": 0.63},
        },
    }

    result = execute_job(job, base_dir=base_dir, dry_run=False)

    assert result["status"] == "SUCCEEDED"
    artifacts = result.get("artifacts", {})
    assert "signals" in artifacts
    signal = artifacts["signals"][0]
    assert signal["symbol"] == "SOLUSDT"
    assert 0.6 <= signal["confidence"] <= 0.99


def test_python_ml_scan_job_returns_opportunities():
    base_dir = _base_dir()
    job = {
        "job_id": "job-ml-2",
        "type": "Scan",
        "runner": "python-ml",
        "payload": {
            "symbol": "SOLUSDT",
            "timeframe": "4h",
            "scan_seed_confidence": 0.7,
        },
    }

    result = execute_job(job, base_dir=base_dir, dry_run=False)

    assert result["status"] == "SUCCEEDED"
    artifacts = result.get("artifacts", {})
    opportunities = artifacts.get("opportunities", [])
    assert len(opportunities) >= 1
    assert opportunities[0]["symbol"].startswith("SOL")