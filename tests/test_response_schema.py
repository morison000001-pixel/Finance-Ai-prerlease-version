import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from orchestrator.intent_router import IntentResult
from orchestrator.plan_builder import Plan
from orchestrator.response_schema import build_response_envelope


def test_build_response_envelope_includes_performance_reports():
    intent = IntentResult(intent="Backtest", confidence=0.9, prompt="run a backtest")
    plan = Plan(plan_id="plan-123", jobs=[], post_processors=[])
    report_payload = {
        "symbol": "SOLUSDT",
        "timeframe": "1m",
        "runLabel": "1m",
        "metrics": {
            "netProfitPct": 12.5,
            "cagr": 0.18,
            "maxDrawdown": 0.32,
            "sharpeRatio": 1.4,
            "sampleSize": 42,
        },
        "positions": {
            "winRate": 0.58,
            "total": 42,
        },
        "dataset": {
            "timeframe": "1m",
        },
    }
    execution = {
        "status": "SUCCEEDED",
        "jobs": [
            {
                "job_id": "job-1",
                "status": "SUCCEEDED",
                "artifacts": {
                    "charts": [],
                    "chart_files": [],
                    "datasets": [],
                    "dashboards": [],
                    "reports": [
                        {
                            "filename": "solusdt_performance.json",
                            "payload": report_payload,
                        }
                    ],
                },
            }
        ],
        "metrics": {"jobs_total": 1, "jobs_succeeded": 1, "jobs_failed": 0},
        "post_processors": [],
    }

    envelope = build_response_envelope(
        prompt="run a backtest",
        user_id="user-1",
        intent=intent,
        plan=plan,
        execution=execution,
    )

    reports = envelope["artifacts"]["reports"]
    assert len(reports) == 1
    assert reports[0]["filename"] == "solusdt_performance.json"

    performance = envelope["insights"]["strategy_performance"][0]
    assert performance["symbol"] == "SOLUSDT"
    assert performance["net_profit_pct"] == 12.5
    assert performance["max_drawdown"] == 0.32
    assert performance["sample_size"] == 42
    assert performance["maxDrawdown"] == 0.32
    assert performance["sampleSize"] == 42
