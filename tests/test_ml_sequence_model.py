import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from ml import train_sequence_model as seq


FIXTURE_DIR = Path(__file__).resolve().parents[1] / "ml"
SAMPLE_DATASET = FIXTURE_DIR / "sample_dataset.csv"


def build_namespace(**overrides):
    defaults = dict(
        test_size=0.3,
        seed=1337,
        learning_rate=0.05,
        num_leaves=31,
        max_depth=-1,
        n_estimators=120,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_alpha=0.0,
        reg_lambda=0.0,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def test_lag_augmentation_adds_expected_columns():
    bundle = seq.load_dataset([SAMPLE_DATASET], group_by="source_file")
    lagged = seq.augment_with_lags(bundle, ["close", "rsi"], [1, 2])

    expected = {"close_lag1", "close_lag2", "rsi_lag1", "rsi_lag2"}
    assert expected.issubset(set(lagged.feature_cols))
    expected_cols = sorted(expected)
    assert not lagged.frame[expected_cols].isnull().any().any()


def test_fit_model_smoke(tmp_path):
    df = pd.read_csv(SAMPLE_DATASET)
    repeats = 40
    base_time = pd.to_datetime(df["entry_time_iso"]).iloc[0]
    df_expanded = pd.concat([df] * repeats, ignore_index=True)
    df_expanded["entry_time_iso"] = base_time + pd.to_timedelta(df_expanded.index, unit="m")
    df_expanded["exit_time_iso"] = df_expanded["entry_time_iso"] + pd.to_timedelta(
        df_expanded["bars_held"], unit="m"
    )
    returns = np.linspace(-0.8, 1.2, num=df_expanded.shape[0])
    df_expanded["gross_return_pct"] = returns
    df_expanded["is_profitable"] = (returns > 0).astype(int)

    synthetic_path = tmp_path / "synthetic.csv"
    df_expanded.to_csv(synthetic_path, index=False)

    bundle = seq.load_dataset([synthetic_path], group_by="source_file")
    lagged = seq.augment_with_lags(bundle, seq.DEFAULT_LAG_BASE_COLUMNS, [1, 2, 3])

    args = build_namespace()
    model, report = seq.fit_model(lagged, args)

    assert model.booster_.num_trees() > 0
    assert np.isfinite(report["metrics"]["auc_pr"])
    assert len(report["feature_importance_gain"]) == len(lagged.feature_cols)