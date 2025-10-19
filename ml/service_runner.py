"""Lightweight ML service runner for orchestrator integration.

This script acts as a shim between the orchestrator's Python executor and
ML-powered workflows. It reads a JSON payload from stdin, performs minimal
scoring logic (placeholder for real models), and writes a JSON response to
stdout so the orchestrator can capture structured artifacts.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

try:  # Local execution (python ml/service_runner.py) vs. package import
    from .insights import (
        get_explainability_engine,
        get_indicator_combination_recommender,
    )
except ImportError:  # pragma: no cover - fallback when run as script
    from insights import (  # type: ignore
        get_explainability_engine,
        get_indicator_combination_recommender,
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Finance-AI ML service runner")
    parser.add_argument("--job-type", required=True, choices={"Signal", "Scan", "HoldAdvice"})
    return parser.parse_args()


def _read_payload() -> Dict[str, Any]:
    raw = sys.stdin.read() or "{}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(json.dumps({
            "status": "FAILED",
            "error": f"Invalid JSON payload: {exc}",
        }))
    if not isinstance(payload, dict):
        raise SystemExit(json.dumps({
            "status": "FAILED",
            "error": "Payload must be a JSON object",
        }))
    return payload


def _infer_price_levels(base_price: float) -> Dict[str, float]:
    return {
        "entry": round(base_price * 0.998, 4),
        "take_profit": round(base_price * 1.015, 4),
        "stop_loss": round(base_price * 0.985, 4),
    }


def _build_signal(payload: Dict[str, Any]) -> Dict[str, Any]:
    symbol = payload.get("symbol", "SOLUSDT")
    timeframe = payload.get("timeframe", "1h")
    ml_filter = payload.get("ml_filter", {})
    threshold = float(ml_filter.get("threshold", 0.6))
    confidence = min(max(threshold + 0.05, 0.0), 0.99)
    base_price = float(payload.get("price_hint", 132.5))
    levels = _infer_price_levels(base_price)

    explain_engine = get_explainability_engine()
    signal_explanations = explain_engine.signal_explanations()
    combinations = get_indicator_combination_recommender().recommend(
        symbol=symbol,
        timeframe=timeframe,
        top_n=3,
    )

    return {
        "symbol": symbol,
        "action": "BUY",
        "confidence": round(confidence, 4),
        "timeframe": timeframe,
        "levels": levels,
        "explanations": signal_explanations,
        "indicator_combinations": [combo.as_dict() for combo in combinations],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _build_scan(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    symbol = payload.get("symbol", "SOLUSDT")
    seed_conf = float(payload.get("scan_seed_confidence", 0.62))
    return [
        {
            "symbol": symbol,
            "score": round(seed_conf, 4),
            "rationale": "Momentum + volume uptick detected",
            "timeframe": payload.get("timeframe", "1h"),
        },
        {
            "symbol": f"{symbol[:-4]}BTC" if symbol.endswith("USDT") else f"{symbol}USDT",
            "score": round(seed_conf * 0.92, 4),
            "rationale": "Correlated pair momentum lagging slightly",
            "timeframe": payload.get("timeframe", "1h"),
        },
    ]


def _build_hold_advice(payload: Dict[str, Any]) -> Dict[str, Any]:
    symbol = payload.get("symbol", "SOLUSDT")
    horizon = payload.get("horizon", "7d")
    return {
        "symbol": symbol,
        "guidance": "Remain in hold posture; momentum is neutral but improving.",
        "confidence": 0.58,
        "horizon": horizon,
    }


def _main() -> None:
    args = _parse_args()
    envelope = _read_payload()
    job_id = envelope.get("job_id")
    payload = envelope.get("payload", {})
    result: Dict[str, Any]

    if args.job_type == "Signal":
        signal = _build_signal(payload)
        result = {
            "status": "SUCCEEDED",
            "message": "Generated ML-backed trade signal",
            "artifacts": {
                "signals": [signal],
                "explanations": signal.get("explanations", {}),
            },
            "metrics": {
                "confidence": signal["confidence"],
                "threshold": payload.get("ml_filter", {}).get("threshold", 0.6),
            },
        }
    elif args.job_type == "Scan":
        opportunities = _build_scan(payload)
        result = {
            "status": "SUCCEEDED",
            "message": "Aggregated opportunity scan",
            "artifacts": {
                "opportunities": opportunities,
            },
            "metrics": {
                "count": len(opportunities),
            },
        }
    else:  # HoldAdvice
        guidance = _build_hold_advice(payload)
        result = {
            "status": "SUCCEEDED",
            "message": "Generated hold posture guidance",
            "artifacts": {
                "hold_advice": guidance,
            },
            "metrics": {
                "confidence": guidance["confidence"],
            },
        }

    if job_id:
        result.setdefault("job_id", job_id)

    json.dump(result, sys.stdout)


if __name__ == "__main__":
    _main()
