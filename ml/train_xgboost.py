"""Train an XGBoost classifier to filter Solana scalper trades."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import (classification_report, confusion_matrix,
                             precision_recall_curve, roc_auc_score,
                             average_precision_score)
from sklearn.model_selection import train_test_split
import xgboost as xgb
@dataclass
class DatasetBundle:
    frame: pd.DataFrame
    feature_cols: List[str]
    target_col: str


FEATURE_COLUMNS: List[str] = [
    "side",
    "close",
    "ema_fast",
    "ema_slow",
    "rsi",
    "vwap",
    "upper_band",
    "lower_band",
    "volume",
    "volume_sma",
    "volume_threshold",
    "atr",
    "atr_percent",
    "atr_threshold",
    "trend_fast_mtf",
    "trend_slow_mtf",
    "impulse_fast_mtf",
    "impulse_slow_mtf",
    "ha_close_mtf",
    "ha_open_mtf",
    "volume_ok",
    "volatility_ok",
    "trend_long",
    "impulse_long",
    "bias_long",
    "price_above_vwap_band",
    "price_below_vwap_band",
    "rsi_buy_threshold",
    "rsi_sell_threshold",
    "rsi_above_buy",
    "rsi_below_sell",
]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train an XGBoost classifier on exported TA4J trade datasets."
    )
    parser.add_argument(
        "--input",
        nargs="+",
        required=True,
        help="One or more CSV files or glob patterns produced by SolanaFeatureLogger."
    )
    parser.add_argument(
        "--output-model",
        default="models/solana_scalper_xgb.json",
        help="Path to store the trained XGBoost booster (JSON format)."
    )
    parser.add_argument(
        "--output-report",
        default="models/solana_scalper_training_report.json",
        help="Path to store the training metrics report (JSON)."
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.25,
        help="Validation split size (fraction between 0 and 0.5)."
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=1337,
        help="Random seed for reproducibility."
    )
    parser.add_argument(
        "--scale-pos-weight",
        type=float,
        default=None,
        help="Override XGBoost's scale_pos_weight (useful for class imbalance)."
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=0.08,
        help="XGBoost learning rate (eta)."
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=5,
        help="Maximum tree depth."
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=600,
        help="Number of boosting rounds."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load data and show summary without fitting a model."
    )
    return parser.parse_args(argv)


def resolve_input_paths(patterns: Iterable[str]) -> List[Path]:
    paths: List[Path] = []
    for pattern in patterns:
        expanded = list(Path().glob(pattern))
        if expanded:
            paths.extend(expanded)
        else:
            candidate = Path(pattern)
            if candidate.exists():
                paths.append(candidate)
    unique_paths = sorted({p.resolve() for p in paths})
    if not unique_paths:
        raise FileNotFoundError("No input CSV files matched the provided patterns.")
    return unique_paths


def load_dataset(paths: Sequence[Path]) -> DatasetBundle:
    frames = []
    for path in paths:
        frame = pd.read_csv(path)
        frame["source_file"] = str(path)
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)

    required_columns = {
        "side",
        "bars_held",
        "gross_return_pct",
        "is_profitable",
    }
    missing = required_columns - set(data.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    # Convert categorical columns to numeric encodings.
    data["side"] = data["side"].str.upper().map({"BUY": 1, "SELL": 0})
    if data["side"].isnull().any():
        raise ValueError("Encountered unknown trade side values; expected BUY/SELL.")

    # Drop timestamps but keep them available for future analysis if desired.
    drop_columns = [
        col
        for col in (
            "entry_time_iso",
            "exit_time_iso",
            "gross_return_pct",
            "bars_held",
            "entry_index",
            "exit_index",
        )
        if col in data.columns
    ]
    if drop_columns:
        data = data.drop(columns=drop_columns)

    # Ensure boolean flags are numeric ints.
    for col in data.columns:
        if data[col].dtype == bool:
            data[col] = data[col].astype(int)

    target_col = "is_profitable"
    feature_cols = [col for col in FEATURE_COLUMNS if col in data.columns]
    missing_features = [col for col in FEATURE_COLUMNS if col not in feature_cols]
    if missing_features:
        raise ValueError(f"Dataset is missing expected feature columns: {missing_features}")

    # Ensure feature and target columns are strictly numeric to satisfy XGBoost.
    data[feature_cols] = data[feature_cols].apply(pd.to_numeric, errors="raise")
    data[target_col] = pd.to_numeric(data[target_col], errors="raise")

    return DatasetBundle(frame=data, feature_cols=feature_cols, target_col=target_col)


def compute_scale_pos_weight(series: pd.Series) -> float:
    positives = float(series.sum())
    negatives = float(series.count() - series.sum())
    if positives == 0 or negatives == 0:
        return 1.0
    return negatives / positives


def fit_model(bundle: DatasetBundle, args: argparse.Namespace) -> tuple[xgb.XGBClassifier, dict]:
    stratify_target = bundle.frame[bundle.target_col]
    stratify_arg = stratify_target if stratify_target.nunique() > 1 else None

    try:
        train_df, test_df = train_test_split(
            bundle.frame,
            test_size=args.test_size,
            random_state=args.seed,
            stratify=stratify_arg,
        )
    except ValueError as exc:
        if "least populated class" not in str(exc):
            raise
        train_df, test_df = train_test_split(
            bundle.frame,
            test_size=args.test_size,
            random_state=args.seed,
            stratify=None,
        )

    x_train = train_df[bundle.feature_cols]
    y_train = train_df[bundle.target_col]
    x_test = test_df[bundle.feature_cols]
    y_test = test_df[bundle.target_col]

    scale_pos_weight = args.scale_pos_weight
    if scale_pos_weight is None:
        scale_pos_weight = compute_scale_pos_weight(y_train)

    clf = xgb.XGBClassifier(
        objective="binary:logistic",
        tree_method="hist",
        eval_metric="aucpr",
        random_state=args.seed,
        learning_rate=args.learning_rate,
        max_depth=args.max_depth,
        n_estimators=args.n_estimators,
        subsample=0.85,
        colsample_bytree=0.85,
        scale_pos_weight=scale_pos_weight,
        n_jobs=0,
    )

    clf.fit(x_train, y_train)
    y_proba = clf.predict_proba(x_test)[:, 1]
    y_pred = (y_proba >= 0.5).astype(int)

    metrics = classification_report(y_test, y_pred, output_dict=True)
    conf = confusion_matrix(y_test, y_pred).tolist()
    auc_pr = average_precision(y_test.to_numpy(), y_proba)
    auc_roc = safe_roc_auc(y_test.to_numpy(), y_proba)

    precision_curve, recall_curve, thresholds = precision_recall_curve(y_test, y_proba)

    feature_importance_gain = clf.get_booster().get_score(importance_type="gain")
    top_features = sorted(
        ((feat, float(score)) for feat, score in feature_importance_gain.items()),
        key=lambda item: item[1],
        reverse=True,
    )[:20]

    try:
        dmatrix_all = xgb.DMatrix(bundle.frame[bundle.feature_cols], enable_categorical=False)
        shap_contribs = clf.get_booster().predict(dmatrix_all, pred_contribs=True)
        shap_abs_mean = shap_contribs[:, :-1]
        mean_abs_contrib = shap_abs_mean
        shap_summary = (
            pd.DataFrame(mean_abs_contrib, columns=bundle.feature_cols)
            .abs()
            .mean()
            .sort_values(ascending=False)
            .to_dict()
        )
    except Exception as exc:
        shap_summary = {"error": str(exc)}

    report = {
        "dataset": {
            "rows_total": int(bundle.frame.shape[0]),
            "rows_train": int(x_train.shape[0]),
            "rows_test": int(x_test.shape[0]),
            "class_distribution": {
                "train_positive": int(y_train.sum()),
                "train_negative": int(y_train.count() - y_train.sum()),
                "test_positive": int(y_test.sum()),
                "test_negative": int(y_test.count() - y_test.sum()),
            },
            "feature_columns": bundle.feature_cols,
        },
        "model": {
            "type": "xgboost.XGBClassifier",
            "params": {
                "learning_rate": args.learning_rate,
                "max_depth": args.max_depth,
                "n_estimators": args.n_estimators,
                "scale_pos_weight": scale_pos_weight,
                "seed": args.seed,
            },
        },
        "metrics": {
            "classification_report": metrics,
            "confusion_matrix": conf,
            "auc_pr": auc_pr,
            "auc_roc": auc_roc,
            "precision_curve": precision_curve.tolist(),
            "recall_curve": recall_curve.tolist(),
            "thresholds": thresholds.tolist(),
        },
        "feature_importance_gain_top20": top_features,
        "feature_shap_mean_abs": shap_summary,
    }

    return clf, report


def average_precision(y_true: np.ndarray, y_score: np.ndarray) -> float:
    if y_true.size == 0 or y_score.size == 0:
        return float("nan")
    try:
        return float(average_precision_score(y_true, y_score))
    except ValueError:
        return float("nan")


def safe_roc_auc(y_true: np.ndarray, y_score: np.ndarray) -> float:
    try:
        return float(roc_auc_score(y_true, y_score))
    except ValueError:
        return float("nan")


def ensure_parent_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.output_model.lower().endswith(".json"):
        print("[warn] output model path does not end with .json; the Java predictor expects JSON models.", file=sys.stderr)

    input_paths = resolve_input_paths(args.input)
    print(f"Discovered {len(input_paths)} dataset file(s):")
    for path in input_paths:
        print(f"  - {path}")

    bundle = load_dataset(input_paths)
    print(f"Combined dataset shape: {bundle.frame.shape}")

    if args.dry_run:
        print("Dry run requested; exiting before model training.")
        return 0

    clf, report = fit_model(bundle, args)

    model_path = Path(args.output_model)
    report_path = Path(args.output_report)
    ensure_parent_dir(model_path)
    ensure_parent_dir(report_path)

    clf.get_booster().save_model(model_path)
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(f"Saved model to {model_path.resolve()}")
    print(f"Saved report to {report_path.resolve()}")
    print("Top features by gain:")
    for feature, score in report["feature_importance_gain_top20"]:
        print(f"  {feature:35s} {score:.6f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
