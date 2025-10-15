"""Train a sequence-aware LightGBM classifier for trade filtering."""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    classification_report,
    confusion_matrix,
    precision_recall_curve,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
import lightgbm as lgb


@dataclass
class DatasetBundle:
    frame: pd.DataFrame
    feature_cols: List[str]
    target_col: str
    timestamp_col: str
    group_col: str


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

DEFAULT_LAG_BASE_COLUMNS: List[str] = [
    "side",
    "close",
    "ema_fast",
    "ema_slow",
    "rsi",
    "vwap",
    "volume",
    "volume_sma",
    "atr_percent",
    "trend_fast_mtf",
    "trend_slow_mtf",
    "impulse_fast_mtf",
    "impulse_slow_mtf",
    "ha_close_mtf",
    "ha_open_mtf",
]


def parse_lags(raw: str) -> List[int]:
    lags: List[int] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        value = int(chunk)
        if value <= 0:
            raise ValueError("Lag values must be positive integers.")
        lags.append(value)
    if not lags:
        raise ValueError("At least one lag value must be provided.")
    return sorted(set(lags))


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train a LightGBM classifier with lagged trade features."
    )
    parser.add_argument(
        "--input",
        nargs="+",
        required=True,
        help="One or more CSV files or glob patterns produced by SolanaFeatureLogger.",
    )
    parser.add_argument(
        "--output-model",
        default="models/solana_scalper_lgbm.txt",
        help="Path to store the trained LightGBM model (text format).",
    )
    parser.add_argument(
        "--output-report",
        default="models/solana_scalper_lgbm_report.json",
        help="Where to write the JSON metrics report.",
    )
    parser.add_argument(
        "--lags",
        default="1,2,3",
        help="Comma-separated list of lag steps to include (e.g. 1,2,3).",
    )
    parser.add_argument(
        "--group-by",
        default="source_file",
        help="Column used to reset lag windows (default: source_file).",
    )
    parser.add_argument(
        "--lag-columns",
        default=",".join(DEFAULT_LAG_BASE_COLUMNS),
        help="Comma-separated columns to generate lagged features from.",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.3,
        help="Validation split fraction (0 < value < 0.5 recommended).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=2025,
        help="Random seed for reproducibility.",
    )
    parser.add_argument(
        "--learning-rate",
        type=float,
        default=0.05,
        help="LightGBM learning rate.",
    )
    parser.add_argument(
        "--num-leaves",
        type=int,
        default=63,
        help="Maximum number of leaves per tree.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=-1,
        help="Maximum tree depth (-1 lets LightGBM choose).",
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=400,
        help="Number of boosting iterations.",
    )
    parser.add_argument(
        "--subsample",
        type=float,
        default=0.85,
        help="Row subsampling ratio per tree.",
    )
    parser.add_argument(
        "--colsample-bytree",
        type=float,
        default=0.85,
        help="Feature subsampling ratio per tree.",
    )
    parser.add_argument(
        "--reg-alpha",
        type=float,
        default=0.0,
        help="L1 regularization term.",
    )
    parser.add_argument(
        "--reg-lambda",
        type=float,
        default=0.0,
        help="L2 regularization term.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load data, show summary, and exit without training.",
    )
    args = parser.parse_args(argv)
    args.lags = parse_lags(args.lags)
    args.lag_columns = [col.strip() for col in args.lag_columns.split(",") if col.strip()]
    if not args.lag_columns:
        raise ValueError("At least one lag column must be specified.")
    return args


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


def load_dataset(paths: Sequence[Path], group_by: str) -> DatasetBundle:
    frames = []
    for path in paths:
        frame = pd.read_csv(path)
        frame["source_file"] = str(path)
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)

    required_columns = {
        "side",
        "entry_time_iso",
        "is_profitable",
    }
    missing = required_columns - set(data.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    data["side"] = data["side"].str.upper().map({"BUY": 1, "SELL": 0})
    if data["side"].isnull().any():
        raise ValueError("Encountered unknown trade side values; expected BUY/SELL.")

    for col in data.columns:
        if data[col].dtype == bool:
            data[col] = data[col].astype(int)

    timestamp_col = "entry_time_iso"
    data[timestamp_col] = pd.to_datetime(data[timestamp_col], errors="coerce")
    if data[timestamp_col].isnull().any():
        raise ValueError("entry_time_iso column contains invalid timestamps.")

    target_col = "is_profitable"
    feature_cols = [col for col in FEATURE_COLUMNS if col in data.columns]
    missing_features = [col for col in FEATURE_COLUMNS if col not in feature_cols]
    if missing_features:
        raise ValueError(f"Dataset is missing expected feature columns: {missing_features}")

    data[feature_cols] = data[feature_cols].apply(pd.to_numeric, errors="raise")
    data[target_col] = pd.to_numeric(data[target_col], errors="raise")

    if group_by not in data.columns:
        raise ValueError(f"Group-by column '{group_by}' not present in dataset.")

    return DatasetBundle(
        frame=data,
        feature_cols=feature_cols,
        target_col=target_col,
        timestamp_col=timestamp_col,
        group_col=group_by,
    )


def augment_with_lags(
    bundle: DatasetBundle,
    lag_columns: Sequence[str],
    lags: Sequence[int],
) -> DatasetBundle:
    data = bundle.frame.copy()
    data = data.sort_values([bundle.group_col, bundle.timestamp_col]).reset_index(drop=True)

    missing_lag_cols = [col for col in lag_columns if col not in data.columns]
    if missing_lag_cols:
        raise ValueError(f"Requested lag columns not found: {missing_lag_cols}")

    derived_cols: List[str] = []
    for lag in lags:
        shifted = data.groupby(bundle.group_col)[lag_columns].shift(lag)
        renamed = shifted.rename(columns={col: f"{col}_lag{lag}" for col in lag_columns})
        data = pd.concat([data, renamed], axis=1)
        derived_cols.extend(f"{col}_lag{lag}" for col in lag_columns)

    # Drop rows that do not have a full lag window available.
    if derived_cols:
        data = data.dropna(subset=derived_cols)

    feature_cols = list(dict.fromkeys(bundle.feature_cols + derived_cols))
    data[feature_cols] = data[feature_cols].apply(pd.to_numeric, errors="coerce")
    if data[feature_cols].isnull().any().any():
        fill_values = data[feature_cols].median(numeric_only=True)
        data[feature_cols] = data[feature_cols].fillna(fill_values)

    return DatasetBundle(
        frame=data,
        feature_cols=feature_cols,
        target_col=bundle.target_col,
        timestamp_col=bundle.timestamp_col,
        group_col=bundle.group_col,
    )


def compute_class_weight(series: pd.Series) -> dict[int, float]:
    positives = float(series.sum())
    negatives = float(series.count() - series.sum())
    if positives == 0:
        return {0: 1.0, 1: 1.0}
    weight = negatives / positives if negatives > 0 else 1.0
    return {0: 1.0, 1: weight}


def fit_model(bundle: DatasetBundle, args: argparse.Namespace) -> tuple[lgb.LGBMClassifier, dict]:
    df = bundle.frame
    features = bundle.feature_cols
    target = bundle.target_col

    if df.empty:
        raise ValueError("Dataset is empty after lag filtering; adjust lag values or input files.")

    x = df[features]
    y = df[target]

    stratify_target = y if y.nunique() > 1 else None

    try:
        x_train, x_test, y_train, y_test = train_test_split(
            x,
            y,
            test_size=args.test_size,
            random_state=args.seed,
            stratify=stratify_target,
        )
    except ValueError as exc:
        if "least populated class" not in str(exc):
            raise
        x_train, x_test, y_train, y_test = train_test_split(
            x,
            y,
            test_size=args.test_size,
            random_state=args.seed,
            stratify=None,
        )

    class_weight = compute_class_weight(y_train)

    clf = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=args.n_estimators,
        learning_rate=args.learning_rate,
        num_leaves=args.num_leaves,
        max_depth=args.max_depth,
        subsample=args.subsample,
        colsample_bytree=args.colsample_bytree,
        reg_alpha=args.reg_alpha,
        reg_lambda=args.reg_lambda,
        random_state=args.seed,
        n_jobs=-1,
        class_weight=class_weight,
    )

    clf.fit(x_train, y_train)
    y_proba = clf.predict_proba(x_test)[:, 1]
    y_pred = (y_proba >= 0.5).astype(int)

    report = build_report(
        clf=clf,
        x_train=x_train,
        x_test=x_test,
        y_train=y_train,
        y_test=y_test,
        y_pred=y_pred,
        y_proba=y_proba,
        feature_names=features,
        args=args,
        class_weight=class_weight,
    )

    return clf, report


def build_report(
    clf: lgb.LGBMClassifier,
    x_train: pd.DataFrame,
    x_test: pd.DataFrame,
    y_train: pd.Series,
    y_test: pd.Series,
    y_pred: np.ndarray,
    y_proba: np.ndarray,
    feature_names: Sequence[str],
    args: argparse.Namespace,
    class_weight: dict[int, float],
) -> dict:
    precision_curve, recall_curve, thresholds = precision_recall_curve(y_test, y_proba)
    auc_pr = safe_average_precision(y_test, y_proba)
    auc_roc = safe_roc_auc(y_test, y_proba)

    booster = clf.booster_
    gain_importance = booster.feature_importance(importance_type="gain")
    split_importance = booster.feature_importance(importance_type="split")

    feature_importance = [
        {
            "feature": feature_names[idx],
            "gain": float(gain_importance[idx]),
            "split": float(split_importance[idx]),
        }
        for idx in range(len(feature_names))
    ]
    feature_importance.sort(key=lambda item: item["gain"], reverse=True)

    return {
        "dataset": {
            "rows_total": int(x_train.shape[0] + x_test.shape[0]),
            "rows_train": int(x_train.shape[0]),
            "rows_test": int(x_test.shape[0]),
            "class_distribution": {
                "train_positive": int(y_train.sum()),
                "train_negative": int(y_train.count() - y_train.sum()),
                "test_positive": int(y_test.sum()),
                "test_negative": int(y_test.count() - y_test.sum()),
            },
            "feature_columns": list(feature_names),
        },
        "model": {
            "type": "lightgbm.LGBMClassifier",
            "params": {
                "learning_rate": args.learning_rate,
                "num_leaves": args.num_leaves,
                "max_depth": args.max_depth,
                "n_estimators": args.n_estimators,
                "subsample": args.subsample,
                "colsample_bytree": args.colsample_bytree,
                "reg_alpha": args.reg_alpha,
                "reg_lambda": args.reg_lambda,
                "seed": args.seed,
                "class_weight": class_weight,
            },
        },
        "metrics": {
            "classification_report": classification_report(y_test, y_pred, output_dict=True),
            "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
            "auc_pr": auc_pr,
            "auc_roc": auc_roc,
            "precision_curve": precision_curve.tolist(),
            "recall_curve": recall_curve.tolist(),
            "thresholds": thresholds.tolist(),
        },
        "feature_importance_gain": feature_importance,
    }


def safe_average_precision(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    try:
        return float(average_precision_score(y_true, y_score))
    except ValueError:
        return float("nan")


def safe_roc_auc(y_true: Sequence[int], y_score: Sequence[float]) -> float:
    try:
        return float(roc_auc_score(y_true, y_score))
    except ValueError:
        return float("nan")


def ensure_parent_dir(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    input_paths = resolve_input_paths(args.input)
    print(f"Discovered {len(input_paths)} dataset file(s):")
    for path in input_paths:
        print(f"  - {path}")

    bundle = load_dataset(input_paths, group_by=args.group_by)
    print(f"Combined dataset shape before lags: {bundle.frame.shape}")

    bundle = augment_with_lags(bundle, args.lag_columns, args.lags)
    print(f"Dataset shape after lag augmentation: {bundle.frame.shape}")

    if args.dry_run:
        print("Dry run requested; exiting before model training.")
        return 0

    clf, report = fit_model(bundle, args)

    model_path = Path(args.output_model)
    report_path = Path(args.output_report)
    ensure_parent_dir(model_path)
    ensure_parent_dir(report_path)

    clf.booster_.save_model(str(model_path))
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)

    print(f"Saved model to {model_path.resolve()}")
    print(f"Saved report to {report_path.resolve()}")
    print("Top features by gain:")
    for item in report["feature_importance_gain"][:20]:
        print(f"  {item['feature']:35s} gain={item['gain']:.6f} split={item['split']:.0f}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
