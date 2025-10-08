"""Feature attribution and indicator subset exploration for the Solana scalper dataset.

This script loads one or more CSV exports produced by ``SolanaFeatureLogger`` and
performs a few complementary analyses:

1. Reuses the XGBoost classifier from ``train_xgboost.py`` to obtain gain-based
   importance scores and approximate SHAP (per-feature contribution) summaries.
2. Fits a logistic-regression baseline to provide an interpretable linear view of
   the feature space, including coefficient magnitudes.
3. Enumerates combinations drawn from the top-N ranked indicators and evaluates
   each subset with a simple logistic model, recording precision/recall metrics.

The resulting report is written to JSON so it can feed back into strategy design.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import train_xgboost


@dataclass
class AnalysisResult:
    summary: Dict
    subset_metrics: List[Dict]
    logistic_coefficients: Dict[str, float]
    classification_report: Dict
    logistic_intercept: float
    logistic_scaler: Dict[str, Dict[str, float]]
    best_subset_model: Dict


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyse indicator importance across exported datasets.")
    parser.add_argument(
        "--input",
        nargs="+",
        required=True,
        help="One or more CSV files or glob patterns produced by SolanaFeatureLogger.",
    )
    parser.add_argument(
        "--subset-top-k",
        type=int,
        default=6,
        help="Number of top-ranked indicators to evaluate via subset enumeration (default: 6).",
    )
    parser.add_argument(
        "--max-subset-size",
        type=int,
        default=3,
        help="Maximum subset size (inclusive) when enumerating feature combinations (default: 3).",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.3,
        help="Test split used for the logistic baseline (default: 0.3).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=1337,
        help="Random seed for reproducibility.",
    )
    parser.add_argument(
        "--output",
        default="models/solana_feature_analysis.json",
        help="Path to store the feature analysis report (JSON).",
    )
    return parser.parse_args(argv)


def select_top_features(report: Dict, fallback_order: List[str]) -> Dict[str, float]:
    shap_summary = report.get("feature_shap_mean_abs", {})
    if isinstance(shap_summary, dict) and shap_summary and "error" not in shap_summary:
        return dict(sorted(shap_summary.items(), key=lambda item: item[1], reverse=True))

    gain_entries = report.get("feature_importance_gain_top20", [])
    ordered = {feat: score for feat, score in gain_entries}
    if ordered:
        return ordered
    return {name: 0.0 for name in fallback_order}


def fit_logistic_baseline(
    frame: pd.DataFrame,
    feature_cols: Sequence[str],
    target_col: str,
    test_size: float,
    seed: int,
) -> tuple[Pipeline, Dict[str, float], float, Dict[str, Dict[str, float]], Dict, float]:
    x_train, x_test, y_train, y_test = train_test_split(
        frame[feature_cols],
        frame[target_col],
        test_size=test_size,
        random_state=seed,
        stratify=frame[target_col] if frame[target_col].nunique() > 1 else None,
    )

    pipeline = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=5000, solver="lbfgs")),
        ]
    )
    pipeline.fit(x_train, y_train)
    y_pred = pipeline.predict(x_test)
    y_scores = pipeline.predict_proba(x_test)[:, 1]
    # Compute per-class precision/recall so we can compare with XGBoost results.
    precision, recall, fscore, support = precision_recall_fscore_support(
        y_test,
        y_pred,
        zero_division=0,
    )
    class_report = classification_report(y_test, y_pred, output_dict=True)

    coefficients = pipeline.named_steps["clf"].coef_[0]
    coef_map = {
        feature: float(weight)
        for feature, weight in zip(feature_cols, coefficients)
    }

    scaler = pipeline.named_steps["scaler"]
    scaler_stats = {
        feature: {
            "mean": float(mean),
            "scale": float(scale) if scale != 0 else 1.0,
        }
        for feature, mean, scale in zip(feature_cols, scaler.mean_, scaler.scale_)
    }

    best_threshold = 0.5
    best_threshold_f1 = -1.0
    for threshold in np.linspace(0.3, 0.7, 81):
        preds = (y_scores >= threshold).astype(int)
        _, _, f1_scores, _ = precision_recall_fscore_support(
            y_test,
            preds,
            zero_division=0,
        )
        positive_f1 = f1_scores[1] if len(f1_scores) > 1 else 0.0
        if positive_f1 > best_threshold_f1:
            best_threshold_f1 = positive_f1
            best_threshold = float(threshold)

    quick_metrics = {
        "precision": precision.tolist(),
        "recall": recall.tolist(),
        "fscore": fscore.tolist(),
        "support": support.tolist(),
    }
    quick_metrics.update({"accuracy": class_report.get("accuracy")})

    intercept = float(pipeline.named_steps["clf"].intercept_[0])

    return pipeline, coef_map, intercept, scaler_stats, quick_metrics, best_threshold


def evaluate_feature_subsets(
    frame: pd.DataFrame,
    target_col: str,
    candidate_features: Iterable[str],
    max_subset_size: int,
    seed: int,
) -> List[Dict]:
    candidate_list = list(candidate_features)
    results: List[Dict] = []
    for r in range(1, max_subset_size + 1):
        for columns in combinations(candidate_list, r):
            if len(columns) == 0:
                continue
            x_train, x_test, y_train, y_test = train_test_split(
                frame[list(columns)],
                frame[target_col],
                test_size=0.3,
                random_state=seed,
                stratify=frame[target_col] if frame[target_col].nunique() > 1 else None,
            )
            pipeline = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    ("clf", LogisticRegression(max_iter=5000, solver="lbfgs")),
                ]
            )
            pipeline.fit(x_train, y_train)
            y_pred = pipeline.predict(x_test)
            report = classification_report(y_test, y_pred, output_dict=True)
            results.append(
                {
                    "features": list(columns),
                    "accuracy": report.get("accuracy"),
                    "precision_positive": report.get("1", {}).get("precision"),
                    "recall_positive": report.get("1", {}).get("recall"),
                    "f1_positive": report.get("1", {}).get("f1-score"),
                    "support_positive": report.get("1", {}).get("support"),
                    "precision_negative": report.get("0", {}).get("precision"),
                    "recall_negative": report.get("0", {}).get("recall"),
                }
            )
    results.sort(key=lambda item: (item["f1_positive"] or 0.0, item["accuracy"] or 0.0), reverse=True)
    return results


def run_analysis(args: argparse.Namespace) -> AnalysisResult:
    input_paths = train_xgboost.resolve_input_paths(args.input)
    bundle = train_xgboost.load_dataset(input_paths)

    # Reuse XGBoost helper so we emit the same metrics as our production model.
    xgb_args = argparse.Namespace(
        test_size=args.test_size,
        seed=args.seed,
        scale_pos_weight=None,
        learning_rate=0.08,
        max_depth=5,
        n_estimators=600,
    )
    classifier, xgb_report = train_xgboost.fit_model(bundle, xgb_args)

    ranked = select_top_features(xgb_report, bundle.feature_cols)
    ordered_features = list(ranked.keys())

    _, coef_map, intercept, scaler_stats, logistic_metrics, logistic_threshold = fit_logistic_baseline(
        bundle.frame,
        bundle.feature_cols,
        bundle.target_col,
        test_size=args.test_size,
        seed=args.seed,
    )

    top_k = ordered_features[: args.subset_top_k]
    subset_metrics = evaluate_feature_subsets(
        bundle.frame,
        bundle.target_col,
        top_k,
        args.max_subset_size,
        args.seed,
    )

    if subset_metrics:
        best_features = subset_metrics[0]["features"]
    else:
        best_features = ordered_features[:3]

    (
        _,
        best_subset_coefficients,
        best_subset_intercept,
        best_subset_scaler,
        _,
        best_subset_threshold,
    ) = fit_logistic_baseline(
        bundle.frame,
        best_features,
        bundle.target_col,
        test_size=args.test_size,
        seed=args.seed,
    )

    summary = {
        "xgboost_metrics": xgb_report["metrics"],
        "xgboost_ranked_features": ranked,
        "logistic_metrics": logistic_metrics,
        "top_feature_candidates": top_k,
        "logistic_default_threshold": logistic_threshold,
        "best_subset_threshold": best_subset_threshold,
    }

    return AnalysisResult(
        summary=summary,
        subset_metrics=subset_metrics,
        logistic_coefficients=coef_map,
        classification_report=xgb_report["metrics"]["classification_report"],
        logistic_intercept=intercept,
        logistic_scaler=scaler_stats,
        best_subset_model={
            "features": best_features,
            "coefficients": best_subset_coefficients,
            "intercept": best_subset_intercept,
            "scaler": best_subset_scaler,
            "threshold": best_subset_threshold,
        },
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    result = run_analysis(args)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "summary": result.summary,
                "logistic_coefficients": result.logistic_coefficients,
                "subset_metrics": result.subset_metrics,
                "xgb_classification_report": result.classification_report,
                "logistic_intercept": result.logistic_intercept,
                "logistic_scaler": result.logistic_scaler,
                "best_subset_model": result.best_subset_model,
            },
            fh,
            indent=2,
        )

    print(f"Saved feature analysis to {output_path.resolve()}")
    print("Top subsets (by F1-positive then accuracy):")
    for entry in result.subset_metrics[:10]:
        features = ", ".join(entry["features"])
        f1p = entry["f1_positive"]
        prec = entry["precision_positive"]
        rec = entry["recall_positive"]
        acc = entry["accuracy"]
        def _fmt(value: float | None) -> str:
            if value is None or (isinstance(value, float) and np.isnan(value)):
                return "nan"
            return f"{value:.3f}"
        print(
            f"  {features:<80s} | F1+={_fmt(f1p)} "
            f"Precision+={_fmt(prec)} "
            f"Recall+={_fmt(rec)} "
            f"Acc={_fmt(acc)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
