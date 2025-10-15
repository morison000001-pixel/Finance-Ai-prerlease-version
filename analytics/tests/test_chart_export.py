from pathlib import Path
from unittest import mock

import pandas as pd
import pytest

from analytics.chart_export import generate_overlays


@pytest.fixture
def sample_chart_dir(tmp_path: Path) -> Path:
    chart_dir = tmp_path / "datasets"
    chart_dir.mkdir()
    chart_path = chart_dir / "demo_scalper_chart_2025.csv"
    trade_path = chart_dir / "demo_scalper_trades_2025.csv"

    chart_df = pd.DataFrame(
        {
            "timestamp_iso": pd.date_range("2025-01-01", periods=3, freq="1min", tz="UTC"),
            "open": [10, 11, 12],
            "high": [11, 12, 13],
            "low": [9, 10, 11],
            "close": [10.5, 11.5, 12.5],
            "volume": [100, 200, 150],
            "entry_signals": [1, 0, 0],
            "exit_signals": [0, 0, 1],
            "equity_curve": [1.0, 1.1, 1.2],
        }
    )
    chart_df.to_csv(chart_path, index=False)

    trade_df = pd.DataFrame(
        {
            "entry_time_iso": pd.date_range("2025-01-01", periods=1, freq="1min", tz="UTC"),
            "exit_time_iso": pd.date_range("2025-01-01 00:02", periods=1, freq="1min", tz="UTC"),
            "side": ["long"],
            "entry_index": [0],
            "exit_index": [2],
            "bars_held": [2],
            "close": [12.5],
            "ema_fast": [0],
            "ema_slow": [0],
            "rsi": [55],
            "vwap": [11],
            "upper_band": [12],
            "lower_band": [9],
            "volume": [100],
            "volume_sma": [90],
            "volume_threshold": [80],
            "atr": [0.5],
            "atr_percent": [0.5],
            "atr_threshold": [0.7],
            "trend_fast_mtf": [1],
            "trend_slow_mtf": [1],
            "impulse_fast_mtf": [1],
            "impulse_slow_mtf": [1],
            "ha_close_mtf": [0],
            "ha_open_mtf": [0],
            "volume_ok": [1],
            "volatility_ok": [1],
            "trend_long": [1],
            "impulse_long": [1],
            "bias_long": [1],
            "price_above_vwap_band": [1],
            "price_below_vwap_band": [0],
            "rsi_buy_threshold": [30],
            "rsi_sell_threshold": [70],
            "rsi_above_buy": [1],
            "rsi_below_sell": [0],
            "gross_return_pct": [2.5],
            "is_profitable": [1],
        }
    )
    trade_df.to_csv(trade_path, index=False)

    return chart_dir


def test_generate_overlays_creates_files(sample_chart_dir: Path, tmp_path: Path):
    output_dir = tmp_path / "output"
    with mock.patch("plotly.io.write_image") as write_image:
        written = generate_overlays(
            data_dir=sample_chart_dir,
            output_dir=output_dir,
            formats=("png",),
            overwrite=True,
        )

    expected_file = output_dir / "demo_scalper_chart_2025.png"
    assert written == [expected_file]
    write_image.assert_called_once()
