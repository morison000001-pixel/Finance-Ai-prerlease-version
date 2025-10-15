"""Interactive Plotly Dash dashboard for Solana scalper backtest artifacts.

Run this app after exporting chart and trade CSVs via
`ta4jexamples.solana.SolanaScalperBacktest`. It will automatically discover the
latest chart files inside `solana-datasets/` and render an interactive
candlestick chart with entry/exit markers, plus basic trade statistics.
"""

from __future__ import annotations

import math
import os
from io import BytesIO
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
from dash import Dash, Input, Output, State, dcc, html
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from analytics import (
    IndicatorLeaderboardRecord,
    PortfolioHeatmapRecord,
    SymbolTimeframeSummaryRecord,
)
from analytics.feature_store import (
    FeatureStoreUnavailable,
    list_indicator_leaderboard,
    list_portfolio_heatmap,
    list_symbol_timeframe_summary,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "solana-datasets"
DATA_DIR.mkdir(parents=True, exist_ok=True)

CHART_COLUMNS = [
    "timestamp_iso",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "entry_signals",
    "exit_signals",
    "equity_curve",
]

TRADE_COLUMNS = [
    "entry_time_iso",
    "exit_time_iso",
    "side",
    "entry_index",
    "exit_index",
    "bars_held",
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
    "gross_return_pct",
    "is_profitable",
]

INDICATOR_FLAG_LABELS = {
    "volume_ok": "حجم مطلوب",
    "volatility_ok": "نوسان قابل قبول",
    "trend_long": "روند همسو",
    "impulse_long": "شتاب حرکتی",
    "bias_long": "سوگیری تایید شده",
    "price_above_vwap_band": "قیمت بالای باند VWAP",
    "price_below_vwap_band": "قیمت پایین باند VWAP",
    "rsi_above_buy": "RSI بالای آستانه خرید",
    "rsi_below_sell": "RSI پایین آستانه فروش",
}


def find_chart_files(data_dir: Path) -> List[Path]:
    if not data_dir.exists():
        return []
    return sorted(data_dir.glob("*_scalper_chart_*.csv"))


def find_trade_file(chart_file: Path) -> Optional[Path]:
    candidate = chart_file.name.replace("chart", "trades")
    trade_path = chart_file.with_name(candidate)
    return trade_path if trade_path.exists() else None


def load_chart_df(chart_path: Path) -> pd.DataFrame:
    df = pd.read_csv(chart_path)
    missing_cols = [col for col in CHART_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Chart file {chart_path} is missing columns: {missing_cols}")
    df["timestamp_iso"] = pd.to_datetime(df["timestamp_iso"], utc=True)
    return df


def load_trade_df(trade_path: Path) -> pd.DataFrame:
    df = pd.read_csv(trade_path)
    missing_cols = [col for col in TRADE_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Trade file {trade_path} is missing columns: {missing_cols}")
    df["entry_time_iso"] = pd.to_datetime(df["entry_time_iso"], utc=True)
    df["exit_time_iso"] = pd.to_datetime(df["exit_time_iso"], utc=True)
    return df


def build_figure(df_chart: pd.DataFrame, df_trades: Optional[pd.DataFrame]) -> go.Figure:
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, specs=[[{"secondary_y": True}], [{"secondary_y": False}]])

    fig.add_trace(
        go.Candlestick(
            x=df_chart["timestamp_iso"],
            open=df_chart["open"],
            high=df_chart["high"],
            low=df_chart["low"],
            close=df_chart["close"],
            name="SOL/USDT"
        ),
        row=1,
        col=1,
        secondary_y=False,
    )

    fig.add_trace(
        go.Scatter(
            x=df_chart["timestamp_iso"],
            y=df_chart["equity_curve"],
            mode="lines",
            line=dict(color="#9467bd", width=2),
            name="Equity curve",
        ),
        row=1,
        col=1,
        secondary_y=True,
    )

    for signal_type, marker, color in (
        ("entry_signals", "triangle-up", "#2ca02c"),
        ("exit_signals", "triangle-down", "#d62728"),
    ):
        signals = df_chart[df_chart[signal_type] > 0].copy()
        if signals.empty:
            continue
        repeated = signals.loc[signals.index.repeat(signals[signal_type])]
        repeated["y"] = repeated.apply(lambda row: _marker_price(row, signal_type), axis=1)
        fig.add_trace(
            go.Scatter(
                x=repeated["timestamp_iso"],
                y=repeated["y"],
                mode="markers",
                marker=dict(symbol=marker, color=color, size=10),
                name="Entries" if signal_type == "entry_signals" else "Exits",
                hovertemplate="%{x|%Y-%m-%d %H:%M}<br>Price: %{y:.4f}<extra></extra>",
            ),
            row=1,
            col=1,
            secondary_y=False,
        )

    volume_bar = go.Bar(
        x=df_chart["timestamp_iso"],
        y=df_chart["volume"],
        marker_color="#1f77b4",
        opacity=0.6,
        name="Volume",
    )
    fig.add_trace(volume_bar, row=2, col=1)

    fig.update_layout(
        title="Solana Scalper Backtest",
        xaxis=dict(type="date", rangeslider=dict(visible=True)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
        template="plotly_white",
        margin=dict(l=40, r=40, t=50, b=40),
    )
    fig.update_yaxes(title_text="Price (USDT)", row=1, col=1, secondary_y=False)
    fig.update_yaxes(title_text="Equity", row=1, col=1, secondary_y=True)
    fig.update_yaxes(title_text="Volume", row=2, col=1)

    if df_trades is not None and not df_trades.empty:
        for _, trade in df_trades.iterrows():
            fig.add_vrect(
                x0=trade["entry_time_iso"],
                x1=trade["exit_time_iso"],
                fillcolor="#2ca02c" if trade["is_profitable"] == 1 else "#d62728",
                opacity=0.07,
                layer="below",
                line_width=0,
            )

    return fig


def summarize_stats(df_chart: pd.DataFrame, df_trades: Optional[pd.DataFrame]) -> Dict[str, Optional[float]]:
    last_time = df_chart["timestamp_iso"].iloc[-1]
    bar_count = len(df_chart)
    entries = int(df_chart["entry_signals"].sum())
    exits = int(df_chart["exit_signals"].sum())
    equity_end = df_chart["equity_curve"].dropna().iloc[-1] if "equity_curve" in df_chart else math.nan
    stats = {
        "bars": bar_count,
        "last_bar": last_time,
        "entries": entries,
        "exits": exits,
        "equity_multiple": None if math.isnan(equity_end) else equity_end,
        "trade_count": None,
        "win_rate": None,
        "avg_hold": None,
        "avg_return": None,
    }

    if df_trades is None or df_trades.empty:
        return stats

    trade_count = len(df_trades)
    win_rate = df_trades["is_profitable"].mean() if trade_count else float("nan")
    avg_hold = df_trades["bars_held"].mean() if trade_count else float("nan")
    avg_return = df_trades["gross_return_pct"].mean() if trade_count else float("nan")

    stats.update(
        {
            "trade_count": trade_count,
            "win_rate": None if math.isnan(win_rate) else win_rate,
            "avg_hold": None if math.isnan(avg_hold) else avg_hold,
            "avg_return": None if math.isnan(avg_return) else avg_return,
        }
    )

    return stats


def render_stats_cards(stats: Dict[str, Optional[float]], has_trades: bool) -> List[html.Div]:
    cards = [
        _stat_card("Bars", f"{stats['bars']:,}"),
        _stat_card("Last bar", stats['last_bar'].strftime("%Y-%m-%d %H:%M UTC")),
        _stat_card("Entry signals", f"{stats['entries']:,}"),
        _stat_card("Exit signals", f"{stats['exits']:,}"),
        _stat_card("Equity multiple", _format_optional(stats['equity_multiple'], suffix="×", precision=2)),
    ]

    if has_trades:
        cards.extend(
            [
                _stat_card("Closed trades", f"{stats['trade_count']:,}"),
                _stat_card("Win rate", _format_optional(stats['win_rate'], suffix="%", precision=1, scale=100)),
                _stat_card("Avg hold", _format_optional(stats['avg_hold'], suffix=" bars", precision=1)),
                _stat_card("Avg return", _format_optional(stats['avg_return'], suffix="%", precision=2)),
            ]
        )
    else:
        cards.append(
            html.Div(
                "No trade dataset available for this export.",
                className="stats-card muted",
                style=_card_style(background="#f8f9fa", color="#6c757d"),
            )
        )

    return cards


def summarize_signal_context(df_chart: pd.DataFrame, df_trades: Optional[pd.DataFrame]) -> Dict[str, object]:
    cards: List[Dict[str, object]] = []

    if df_chart is None or df_chart.empty:
        cards.append(
            {
                "title": "Signal overview",
                "headline": "Waiting for chart",
                "details": ["Load a dataset to surface the most recent signal context."],
                "muted": True,
            }
        )
        return {"status": "no_chart", "cards": cards, "latest_trade": None, "confidence": None, "rationale": []}

    if df_trades is None or df_trades.empty:
        last_price = df_chart["close"].iloc[-1]
        last_time = df_chart["timestamp_iso"].iloc[-1]
        cards.append(
            {
                "title": "Signal overview",
                "headline": "No trades exported",
                "details": [
                    f"Latest bar {last_time.strftime('%Y-%m-%d %H:%M UTC')} at {last_price:.4f} USDT.",
                    "Run the strategy with trade export enabled to see entry/exit guidance.",
                ],
                "muted": True,
            }
        )
        return {"status": "no_trades", "cards": cards, "latest_trade": None, "confidence": None, "rationale": []}

    latest_trade = df_trades.iloc[-1]
    entry_idx = _safe_index(latest_trade, "entry_index")
    exit_idx = _safe_index(latest_trade, "exit_index")
    entry_price = _price_at(df_chart, entry_idx)
    exit_price = _price_at(df_chart, exit_idx)
    entry_time = _format_timestamp(latest_trade.get("entry_time_iso"))
    exit_time = _format_timestamp(latest_trade.get("exit_time_iso"))
    holding = latest_trade.get("bars_held")
    gross_return = latest_trade.get("gross_return_pct")
    side = str(latest_trade.get("side", "n/a")).upper()

    confidence_window = df_trades.tail(12)
    hit_rate = float("nan")
    expectancy = float("nan")
    if "is_profitable" in confidence_window.columns:
        hit_rate = confidence_window["is_profitable"].mean()
    if "gross_return_pct" in confidence_window.columns:
        expectancy = confidence_window["gross_return_pct"].mean()
    confidence_label = _confidence_label(hit_rate)

    rationale_items = list(_rationale_messages(latest_trade))
    if not rationale_items:
        rationale_items.append("No qualitative signals exported for this trade.")

    clean_hit_rate = _coerce_optional_float(hit_rate)
    clean_expectancy = _coerce_optional_float(expectancy)
    clean_gross = _coerce_optional_float(gross_return)
    clean_holding = _coerce_optional_int(holding)

    latest_summary = {
        "side": side,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "entry_time": entry_time,
        "exit_time": exit_time,
        "bars_held": clean_holding,
        "gross_return_pct": clean_gross,
    }

    confidence_summary = {
        "label": confidence_label,
        "window": len(confidence_window),
        "hit_rate": clean_hit_rate,
        "avg_return_pct": clean_expectancy,
    }

    cards.extend(
        [
            {
                "title": "Latest signal",
                "headline": f"{side} @ {_format_optional(entry_price, precision=2)} USDT",
                "details": [
                    f"Entry: {entry_time}" if entry_time else "Entry time unavailable",
                    f"Exit target: {_format_optional(exit_price, precision=2)} USDT" if exit_price is not None else "Exit target unavailable",
                    f"Holding window: {clean_holding} bars" if clean_holding is not None else "Holding window unavailable",
                ],
                "muted": False,
            },
            {
                "title": "Confidence",
                "headline": confidence_label,
                "details": [
                    f"Hit rate (last {len(confidence_window)} trades): {_format_optional(clean_hit_rate, suffix='%', precision=0, scale=100)}",
                    f"Avg return: {_format_optional(clean_expectancy, suffix='%', precision=2)}",
                    f"Latest trade PnL: {_format_optional(clean_gross, suffix='%', precision=2)}",
                ],
                "muted": False,
            },
            {
                "title": "Rationale",
                "headline": "Context",
                "details": rationale_items,
                "muted": False,
            },
        ]
    )

    return {
        "status": "ready",
        "cards": cards,
        "latest_trade": latest_summary,
        "confidence": confidence_summary,
        "rationale": rationale_items,
    }


def render_signal_cards(df_chart: pd.DataFrame, df_trades: Optional[pd.DataFrame]) -> List[html.Div]:
    summary = summarize_signal_context(df_chart, df_trades)
    html_cards: List[html.Div] = []
    for card in summary.get("cards", []):
        html_cards.append(
            _signal_card(
                card.get("title", ""),
                card.get("headline", ""),
                card.get("details", []),
                muted=bool(card.get("muted")),
            )
        )
    return html_cards


def _format_optional(value: Optional[float], suffix: str = "", precision: int = 2, scale: Optional[float] = None) -> str:
    if value is None:
        return "n/a"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if math.isnan(numeric):
        return "n/a"
    scaled = numeric * scale if scale is not None else numeric
    return f"{scaled:.{precision}f}{suffix}"


def _coerce_optional_float(value: object) -> Optional[float]:
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(numeric):
        return None
    return numeric


def _coerce_optional_int(value: object) -> Optional[int]:
    numeric = _coerce_optional_float(value)
    if numeric is None:
        return None
    return int(numeric)


def _stat_card(title: str, value: str) -> html.Div:
    return html.Div(
        [
            html.Div(title, className="stats-card-title"),
            html.Div(value, className="stats-card-value"),
        ],
        className="stats-card",
        style=_card_style(),
    )


def _card_style(background: str = "#ffffff", color: str = "#212529") -> Dict[str, str]:
    return {
        "background": background,
        "color": color,
        "border": "1px solid #dee2e6",
        "borderRadius": "12px",
        "padding": "16px",
        "boxShadow": "0 1px 2px rgba(0,0,0,0.08)",
        "minWidth": "160px",
        "flex": "1 1 160px",
    }


def _signal_card(title: str, headline: str, details: Iterable[str], muted: bool = False) -> html.Div:
    style = _card_style(background="#f8f9fa" if muted else "#ffffff", color="#6c757d" if muted else "#212529")
    return html.Div(
        [
            html.Div(title, className="signal-card-title"),
            html.Div(headline, className="signal-card-value", style={"fontSize": "22px", "fontWeight": 600}),
            html.Ul([html.Li(text) for text in details], style={"margin": "12px 0 0", "paddingLeft": "20px"}),
        ],
        className="signal-card",
        style={**style, "flex": "1 1 260px", "minWidth": "240px"},
    )


def _safe_index(trade_row: pd.Series, column: str) -> Optional[int]:
    value = trade_row.get(column)
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _price_at(df_chart: pd.DataFrame, idx: Optional[int]) -> Optional[float]:
    if idx is None:
        return None
    if idx < 0 or idx >= len(df_chart):
        return None
    return float(df_chart.iloc[idx]["close"])


def _format_timestamp(value: Optional[pd.Timestamp]) -> Optional[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, str):
        try:
            value = pd.to_datetime(value, utc=True)
        except Exception:
            return value
    if isinstance(value, pd.Timestamp):
        if value.tzinfo is None:
            value = value.tz_localize("UTC")
        return value.tz_convert("UTC").strftime("%Y-%m-%d %H:%M UTC")
    return str(value)


def _confidence_label(hit_rate: Optional[float]) -> str:
    if hit_rate is None or math.isnan(hit_rate):
        return "Unknown"
    if hit_rate >= 0.65:
        return "High"
    if hit_rate >= 0.5:
        return "Moderate"
    return "Caution"


def _rationale_messages(trade_row: pd.Series) -> Iterable[str]:
    mappings = {
        "volume_ok": "Volume passed liquidity threshold",
        "volatility_ok": "ATR-based volatility within guardrails",
        "trend_long": "Higher timeframe trend aligned long",
        "impulse_long": "Momentum impulse in trade direction",
        "bias_long": "Bias filter confirmed direction",
        "price_above_vwap_band": "Price held above VWAP band",
        "price_below_vwap_band": "Price rotated below VWAP band",
        "rsi_above_buy": "RSI cleared buy trigger",
        "rsi_below_sell": "RSI pierced sell trigger",
    }
    for column, message in mappings.items():
        value = trade_row.get(column)
        if value is None:
            continue
        try:
            active = bool(int(value))
        except (TypeError, ValueError):
            active = bool(value)
        if active:
            yield message


def compute_indicator_leaderboard(df_trades: Optional[pd.DataFrame]) -> tuple[List[Dict[str, float]], Optional[float]]:
    if df_trades is None or df_trades.empty:
        return [], None

    if "is_profitable" not in df_trades.columns:
        return [], None

    total_trades = int(len(df_trades))
    baseline_win_rate = df_trades["is_profitable"].mean()
    leaderboard: List[Dict[str, float]] = []

    for column, label in INDICATOR_FLAG_LABELS.items():
        if column not in df_trades.columns:
            continue

        active_mask = df_trades[column] == 1
        activation_count = int(active_mask.sum())
        if activation_count == 0:
            continue

        active_subset = df_trades.loc[active_mask]
        win_rate = active_subset["is_profitable"].mean()
        avg_return = active_subset["gross_return_pct"].mean() if "gross_return_pct" in active_subset else float("nan")

        leaderboard.append(
            {
                "id": column,
                "label": label,
                "activations": activation_count,
                "activation_share": activation_count / total_trades if total_trades else 0.0,
                "win_rate": win_rate,
                "avg_return": avg_return,
            }
        )

    leaderboard.sort(key=lambda row: (row["win_rate"] if row["win_rate"] is not None and not math.isnan(row["win_rate"]) else -1), reverse=True)
    return leaderboard, baseline_win_rate


def build_indicator_leaderboard_chart(leaderboard: List[Dict[str, float]], baseline: Optional[float]) -> go.Figure:
    if not leaderboard:
        fig = go.Figure()
        fig.update_layout(
            template="plotly_white",
            xaxis_title="Win rate (%)",
            yaxis_title="Indicator",
            annotations=[
                dict(
                    text="Indicator statistics unavailable",
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=16, color="#6c757d"),
                )
            ],
        )
        return fig

    top_items = leaderboard[:8]
    y = [item["label"] for item in top_items]
    win_rates = [item["win_rate"] * 100 if item["win_rate"] is not None and not math.isnan(item["win_rate"]) else None for item in top_items]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=win_rates,
            y=y,
            orientation="h",
            marker_color="#1f77b4",
            text=[f"{wr:.1f}%" if wr is not None else "n/a" for wr in win_rates],
            textposition="auto",
            hovertemplate="Win rate: %{x:.2f}%<extra></extra>",
        )
    )

    if baseline is not None and not math.isnan(baseline):
        fig.add_shape(
            type="line",
            x0=baseline * 100,
            x1=baseline * 100,
            y0=-0.5,
            y1=len(top_items) - 0.5,
            line=dict(color="#6c757d", dash="dash"),
        )
        fig.add_annotation(
            x=baseline * 100,
            y=len(top_items) - 0.4,
            text=f"Baseline {baseline * 100:.1f}%",
            showarrow=False,
            font=dict(size=11, color="#6c757d"),
            xanchor="left",
        )

    fig.update_layout(
        template="plotly_white",
        xaxis_title="Win rate (%)",
        yaxis_title="Indicator",
        margin=dict(l=10, r=10, t=30, b=10),
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def render_indicator_table(leaderboard: List[Dict[str, float]], baseline: Optional[float]) -> html.Div:
    if not leaderboard:
        return html.Div("Indicator metrics will appear after importing a trade dataset.", className="muted")

    header = ["Indicator", "Activations", "Share", "Win rate", "Δ vs baseline", "Avg return"]
    rows = []
    for item in leaderboard:
        win_rate = item["win_rate"]
        delta = None
        if win_rate is not None and not math.isnan(win_rate) and baseline is not None and not math.isnan(baseline):
            delta = (win_rate - baseline) * 100
        rows.append(
            html.Tr(
                [
                    html.Td(item["label"]),
                    html.Td(f"{int(item['activations']):,}"),
                    html.Td(f"{item['activation_share'] * 100:.1f}%"),
                    html.Td("n/a" if win_rate is None or math.isnan(win_rate) else f"{win_rate * 100:.1f}%"),
                    html.Td("n/a" if delta is None else f"{delta:+.1f}%"),
                    html.Td(
                        "n/a"
                        if item["avg_return"] is None or math.isnan(item["avg_return"])
                        else f"{item['avg_return']:.2f}%"
                    ),
                ]
            )
        )

    table = html.Table(
        [
            html.Thead(html.Tr([html.Th(col) for col in header])),
            html.Tbody(rows),
        ],
        style={
            "width": "100%",
            "borderCollapse": "collapse",
            "marginTop": "12px",
        },
    )

    return html.Div(
        table,
        style={
            "overflowX": "auto",
        },
    )


def _fetch_global_indicator_leaderboard(per_group: int = 4) -> Tuple[List[IndicatorLeaderboardRecord], Optional[str]]:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        return [], "AI_FEATURE_STORE_PATH is not configured."

    try:
        records = list_indicator_leaderboard(Path(store_env), per_group=per_group)
    except FeatureStoreUnavailable as exc:
        return [], f"Feature store unavailable: {exc}"
    except Exception as exc:  # pragma: no cover - defensive guard for unexpected errors
        return [], f"Failed to load indicator leaderboard: {exc}"

    if not records:
        return [], "Indicator leaderboard is empty. Ingest trade CSVs into the feature store first."

    return records, None


def build_global_indicator_chart(records: List[IndicatorLeaderboardRecord], error: Optional[str]) -> go.Figure:
    if error:
        fig = go.Figure()
        fig.update_layout(
            template="plotly_white",
            xaxis_title="Expectancy (%)",
            yaxis_title="Symbol / Timeframe",
            annotations=[
                dict(
                    text=error,
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=15, color="#6c757d"),
                )
            ],
        )
        return fig

    if not records:
        return build_global_indicator_chart(records, "Indicator leaderboard is empty. Ingest trade CSVs into the feature store first.")

    top_records = records[:12]
    y_labels = [f"{rec.symbol} {rec.timeframe} • #{rec.rank}" for rec in top_records]
    expectancy_values = [rec.expectancy for rec in top_records]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=expectancy_values,
            y=y_labels,
            orientation="h",
            marker_color="#17becf",
            text=[f"{value:.2f}%" for value in expectancy_values],
            textposition="auto",
            hovertemplate="Expectancy: %{x:.2f}%<br>%{y}<extra></extra>",
        )
    )

    fig.update_layout(
        template="plotly_white",
        xaxis_title="Expectancy (%)",
        yaxis_title="Symbol / Timeframe",
        margin=dict(l=10, r=10, t=30, b=10),
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def render_global_indicator_table(records: List[IndicatorLeaderboardRecord], error: Optional[str]) -> html.Div:
    if error:
        return html.Div(error, className="muted")

    if not records:
        return html.Div("Indicator leaderboard is empty.", className="muted")

    header = [
        "Symbol",
        "Timeframe",
        "Rank",
        "Run label",
        "Trades",
        "Win rate",
        "Expectancy",
        "Avg return",
    ]

    body_rows = []
    for rec in records:
        run_label = rec.run_label or rec.dataset_id
        body_rows.append(
            html.Tr(
                [
                    html.Td(rec.symbol),
                    html.Td(rec.timeframe),
                    html.Td(f"#{rec.rank}"),
                    html.Td(run_label),
                    html.Td(f"{rec.trades_total:,}"),
                    html.Td(f"{rec.win_rate * 100:.1f}%"),
                    html.Td(f"{rec.expectancy:.2f}%"),
                    html.Td("n/a" if rec.avg_return_pct is None else f"{rec.avg_return_pct:.2f}%"),
                ]
            )
        )

    table = html.Table(
        [
            html.Thead(html.Tr([html.Th(col) for col in header])),
            html.Tbody(body_rows),
        ],
        style={
            "width": "100%",
            "borderCollapse": "collapse",
            "marginTop": "12px",
        },
    )

    return html.Div(table, style={"overflowX": "auto"})


def _marker_price(row: pd.Series, signal_type: str) -> float:
    buffer = (row["high"] - row["low"]) * 0.02 or 0.0001
    if signal_type == "entry_signals":
        return row["low"] - buffer
    return row["high"] + buffer


def _timeframe_sort_key(timeframe: str) -> Tuple[int, int]:
    if not timeframe:
        return (999, 0)
    unit = timeframe[-1].lower()
    magnitude_part = timeframe[:-1]
    try:
        magnitude = int(magnitude_part)
    except ValueError:
        magnitude = 0
    unit_order = {"m": 0, "h": 1, "d": 2, "w": 3}
    return (unit_order.get(unit, 4), magnitude)


def _fetch_portfolio_heatmap(min_trades: int = 5) -> Tuple[List[PortfolioHeatmapRecord], Optional[str]]:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        return [], "AI_FEATURE_STORE_PATH is not configured."

    try:
        records = list_portfolio_heatmap(Path(store_env), min_trades=min_trades)
    except FeatureStoreUnavailable as exc:
        return [], f"Feature store unavailable: {exc}"
    except Exception as exc:  # pragma: no cover - defensive guard for unexpected errors
        return [], f"Failed to load portfolio heatmap: {exc}"

    if not records:
        return [], "Portfolio heatmap is empty. Ingest trade CSVs into the feature store first."

    return records, None


def build_portfolio_heatmap_chart(records: List[PortfolioHeatmapRecord], error: Optional[str]) -> go.Figure:
    if error:
        fig = go.Figure()
        fig.update_layout(
            template="plotly_white",
            xaxis_title="Timeframe",
            yaxis_title="Symbol",
            annotations=[
                dict(
                    text=error,
                    xref="paper",
                    yref="paper",
                    x=0.5,
                    y=0.5,
                    showarrow=False,
                    font=dict(size=15, color="#6c757d"),
                )
            ],
        )
        return fig

    if not records:
        return build_portfolio_heatmap_chart(records, "Portfolio heatmap is empty. Ingest trade CSVs into the feature store first.")

    symbols = sorted({record.symbol for record in records})
    timeframes = sorted({record.timeframe for record in records}, key=_timeframe_sort_key)
    record_map = {(record.symbol, record.timeframe): record for record in records}

    all_values = [record.expectancy_best for record in records if record.expectancy_best is not None and not math.isnan(record.expectancy_best)]
    if all_values:
        zmin = min(all_values)
        zmax = max(all_values)
        if math.isclose(zmin, zmax):
            zmax = zmin + 1.0
    else:
        zmin = 0.0
        zmax = 1.0

    z_matrix: List[List[Optional[float]]] = []
    text_matrix: List[List[str]] = []

    for symbol in symbols:
        row_values: List[Optional[float]] = []
        row_text: List[str] = []
        for timeframe in timeframes:
            record = record_map.get((symbol, timeframe))
            if record is None:
                row_values.append(None)
                row_text.append(f"{symbol} {timeframe}<br>No data")
                continue

            best_expectancy = record.expectancy_best
            display_value = None if best_expectancy is None or math.isnan(best_expectancy) else float(best_expectancy)
            row_values.append(display_value)

            text_lines = [
                f"{symbol} {timeframe}",
                f"Best expectancy: {_format_optional(best_expectancy, suffix='%', precision=2)}",
                f"Avg expectancy: {_format_optional(record.expectancy_avg, suffix='%', precision=2)}",
                f"Win rate avg: {_format_optional(record.win_rate_avg, suffix='%', precision=1, scale=100)}",
                f"Runs: {record.run_count:,} • Trades: {record.trades_total:,}",
            ]
            row_text.append("<br>".join(text_lines))

        z_matrix.append(row_values)
        text_matrix.append(row_text)

    fig = go.Figure(
        data=
        [
            go.Heatmap(
                z=z_matrix,
                x=timeframes,
                y=symbols,
                colorscale="Viridis",
                zmin=zmin,
                zmax=zmax,
                colorbar=dict(title="Best expectancy (%)"),
                hovertemplate="%{text}<extra></extra>",
                text=text_matrix,
            )
        ]
    )

    fig.update_layout(
        template="plotly_white",
        xaxis_title="Timeframe",
        yaxis_title="Symbol",
        margin=dict(l=10, r=10, t=30, b=10),
    )

    return fig


def render_portfolio_heatmap_summary(records: List[PortfolioHeatmapRecord], error: Optional[str]) -> List[html.Div]:
    if error:
        return [html.Div(error, className="muted")]

    if not records:
        return [html.Div("Portfolio heatmap is empty. Ingest trade CSVs into the feature store first.", className="muted")]

    total_runs = sum(record.run_count for record in records)
    total_trades = sum(record.trades_total for record in records)
    buckets = len(records)

    valid_records = [record for record in records if record.expectancy_best is not None and not math.isnan(record.expectancy_best)]
    best_record = max(valid_records, key=lambda rec: rec.expectancy_best) if valid_records else None

    cards = [
        _stat_card("Buckets", f"{buckets:,}"),
        _stat_card("Runs aggregated", f"{total_runs:,}"),
        _stat_card("Trades aggregated", f"{total_trades:,}"),
    ]

    if best_record is not None:
        best_text = f"{best_record.symbol} {best_record.timeframe} • {_format_optional(best_record.expectancy_best, suffix='%', precision=2)}"
        cards.append(_stat_card("Top expectancy", best_text))

    return cards


def render_portfolio_heatmap_table(records: List[PortfolioHeatmapRecord], error: Optional[str]) -> html.Div:
    if error:
        return html.Div(error, className="muted")

    if not records:
        return html.Div("Portfolio heatmap is empty.", className="muted")

    sorted_records = sorted(
        records,
        key=lambda record: (record.expectancy_best if record.expectancy_best is not None and not math.isnan(record.expectancy_best) else float("-inf")),
        reverse=True,
    )

    header = [
        "Symbol",
        "Timeframe",
        "Best expectancy",
        "Avg expectancy",
        "Win rate avg",
        "Trades",
        "Runs",
    ]

    rows = []
    for record in sorted_records[:20]:
        rows.append(
            html.Tr(
                [
                    html.Td(record.symbol),
                    html.Td(record.timeframe),
                    html.Td(_format_optional(record.expectancy_best, suffix="%", precision=2)),
                    html.Td(_format_optional(record.expectancy_avg, suffix="%", precision=2)),
                    html.Td(_format_optional(record.win_rate_avg, suffix="%", precision=1, scale=100)),
                    html.Td(f"{record.trades_total:,}"),
                    html.Td(f"{record.run_count:,}"),
                ]
            )
        )

    table = html.Table(
        [
            html.Thead(html.Tr([html.Th(col) for col in header])),
            html.Tbody(rows),
        ],
        style={
            "width": "100%",
            "borderCollapse": "collapse",
        },
    )

    return html.Div(table, style={"overflowX": "auto"})


def _infer_symbol_timeframe_from_name(filename: str) -> Tuple[Optional[str], Optional[str]]:
    name = Path(filename).stem if filename else ""
    tokens = name.split("_")
    symbol: Optional[str] = None
    timeframe: Optional[str] = None

    for token in tokens[::-1]:
        if timeframe is None and _looks_like_timeframe_token(token):
            timeframe = token
            continue
        if symbol is None and token.isupper() and 2 < len(token) <= 12:
            symbol = token
        if symbol and timeframe:
            break

    return symbol, timeframe


def _looks_like_timeframe_token(token: str) -> bool:
    if not token:
        return False
    unit = token[-1].lower()
    magnitude = token[:-1]
    return unit in {"m", "h", "d", "w"} and magnitude.isdigit()


def _fetch_symbol_timeframe_summary(
    symbol: str,
    *,
    min_trades: int = 5,
    limit: int = 12,
) -> Tuple[List[SymbolTimeframeSummaryRecord], Optional[str]]:
    store_env = os.getenv("AI_FEATURE_STORE_PATH")
    if not store_env:
        return [], "AI_FEATURE_STORE_PATH is not configured."

    try:
        records = list_symbol_timeframe_summary(
            Path(store_env),
            symbol=symbol,
            min_trades=min_trades,
            limit=limit,
        )
    except FeatureStoreUnavailable as exc:
        return [], f"Feature store unavailable: {exc}"
    except Exception as exc:  # pragma: no cover - defensive guard
        return [], f"Failed to load timeframe summary: {exc}"

    if not records:
        return [], f"No timeframe summary available for {symbol}. Ingest trade CSVs into the feature store first."

    return records, None


def render_timeframe_summary_cards(
    symbol: Optional[str],
    records: List[SymbolTimeframeSummaryRecord],
    error: Optional[str],
) -> List[html.Div]:
    if error:
        return [html.Div(error, className="muted")]

    if not records:
        message = "Select a dataset to infer symbol and load timeframe comparisons." if symbol is None else f"No timeframe stats available for {symbol}."
        return [html.Div(message, className="muted")]

    total_timeframes = len(records)
    best_expectancy = max(records, key=lambda rec: rec.expectancy if not math.isnan(rec.expectancy) else float("-inf"))
    best_win_rate = max(records, key=lambda rec: rec.win_rate if not math.isnan(rec.win_rate) else float("-inf"))

    cards = [
        _stat_card("Timeframes", f"{total_timeframes:,}"),
        _stat_card(
            "Best expectancy",
            f"{best_expectancy.timeframe} • {_format_optional(best_expectancy.expectancy, suffix='%', precision=2)}",
        ),
        _stat_card(
            "Best win rate",
            f"{best_win_rate.timeframe} • {_format_optional(best_win_rate.win_rate, suffix='%', precision=1, scale=100)}",
        ),
    ]

    if best_expectancy.run_label:
        cards.append(_stat_card("Recommended run", best_expectancy.run_label))

    return cards


def render_timeframe_summary_table(
    records: List[SymbolTimeframeSummaryRecord],
    error: Optional[str],
) -> html.Div:
    if error:
        return html.Div(error, className="muted")

    if not records:
        return html.Div("Timeframe summary will appear when data is available.", className="muted")

    sorted_records = sorted(records, key=lambda rec: _timeframe_sort_key(rec.timeframe))

    header = [
        "Timeframe",
        "Expectancy",
        "Win rate",
        "Trades",
        "Run label",
        "Dataset",
        "Ingested",
    ]

    rows: List[html.Tr] = []
    for record in sorted_records:
        rows.append(
            html.Tr(
                [
                    html.Td(record.timeframe),
                    html.Td(_format_optional(record.expectancy, suffix="%", precision=2)),
                    html.Td(_format_optional(record.win_rate, suffix="%", precision=1, scale=100)),
                    html.Td(f"{record.trades_total:,}"),
                    html.Td(record.run_label or "—"),
                    html.Td(record.dataset_id),
                    html.Td(record.ingested_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")),
                ]
            )
        )

    table = html.Table(
        [
            html.Thead(html.Tr([html.Th(col) for col in header])),
            html.Tbody(rows),
        ],
        style={
            "width": "100%",
            "borderCollapse": "collapse",
        },
    )

    return html.Div(table, style={"overflowX": "auto"})


def create_app(chart_files: List[Path]) -> Dash:
    app = Dash(__name__)
    default_value = chart_files[-1].name if chart_files else None

    app.layout = html.Div(
        [
            html.H1("Solana Scalper Dashboard"),
            html.P(
                "Select an exported chart dataset to visualize price action, volume, equity curve, trade annotations, and key performance stats."
            ),
            dcc.Dropdown(
                id="chart-selector",
                options=[{"label": f.name, "value": f.name} for f in chart_files],
                value=default_value,
                placeholder="No chart datasets found" if not chart_files else None,
                clearable=False,
                style={"maxWidth": 520, "marginBottom": "12px"},
            ),
            html.Div(
                [
                    html.Button("Download PNG", id="download-png", n_clicks=0, className="download-btn"),
                    html.Button("Download SVG", id="download-svg", n_clicks=0, className="download-btn"),
                ],
                style={"display": "flex", "gap": "12px", "marginBottom": "16px"},
            ),
            dcc.Graph(id="chart-graph", style={"height": "70vh"}),
            html.Div(id="stats-container", style={"display": "flex", "flexWrap": "wrap", "gap": "16px", "marginTop": "16px"}),
            html.Div(
                [
                    html.H2("Signal insights", style={"marginTop": "32px", "marginBottom": "12px"}),
                    html.Div(id="signal-card-container", style={"display": "flex", "flexWrap": "wrap", "gap": "16px"}),
                ]
            ),
            html.Div(
                [
                    html.H2("Indicator leaderboard", style={"marginTop": "32px", "marginBottom": "12px"}),
                    html.P(
                        "Top guardrails ranked by win rate when active. Baseline line reflects overall trade win rate.",
                        className="muted",
                        style={"marginBottom": "8px"},
                    ),
                    dcc.Graph(id="indicator-leaderboard-chart", style={"height": "360px"}),
                    html.Div(id="indicator-leaderboard-table", style={"marginTop": "8px"}),
                ]
            ),
            html.Div(
                [
                    html.H2("Feature store leaderboard", style={"marginTop": "32px", "marginBottom": "12px"}),
                    html.P(
                        "Aggregated top-performing strategy runs from the DuckDB feature store.",
                        className="muted",
                        style={"marginBottom": "8px"},
                    ),
                    dcc.Graph(id="global-indicator-leaderboard-chart", style={"height": "360px"}),
                    html.Div(id="global-indicator-leaderboard-table", style={"marginTop": "8px"}),
                ]
            ),
            html.Div(
                [
                    html.H2("Multi-timeframe comparison", style={"marginTop": "32px", "marginBottom": "12px"}),
                    html.P(
                        "Best-performing runs per timeframe for the current symbol (from the feature store).",
                        className="muted",
                        style={"marginBottom": "8px"},
                    ),
                    html.Div(
                        id="timeframe-summary-cards",
                        style={"display": "flex", "flexWrap": "wrap", "gap": "16px", "marginBottom": "12px"},
                    ),
                    html.Div(id="timeframe-summary-table"),
                ]
            ),
            html.Div(
                [
                    html.H2("Portfolio opportunity heatmap", style={"marginTop": "32px", "marginBottom": "12px"}),
                    html.P(
                        "Expectancy-focused view across symbols/timeframes using feature-store aggregates.",
                        className="muted",
                        style={"marginBottom": "8px"},
                    ),
                    html.Div(
                        id="portfolio-heatmap-summary",
                        style={"display": "flex", "flexWrap": "wrap", "gap": "16px", "marginBottom": "12px"},
                    ),
                    dcc.Graph(id="portfolio-heatmap-chart", style={"height": "420px"}),
                    html.Div(id="portfolio-heatmap-table", style={"marginTop": "8px"}),
                ]
            ),
            dcc.Download(id="download-png-file"),
            dcc.Download(id="download-svg-file"),
        ],
        style={"maxWidth": "1200px", "margin": "0 auto", "padding": "24px"},
    )

    @app.callback(
        Output("chart-graph", "figure"),
        Output("stats-container", "children"),
        Output("signal-card-container", "children"),
        Output("indicator-leaderboard-chart", "figure"),
        Output("indicator-leaderboard-table", "children"),
        Output("global-indicator-leaderboard-chart", "figure"),
        Output("global-indicator-leaderboard-table", "children"),
        Output("timeframe-summary-cards", "children"),
        Output("timeframe-summary-table", "children"),
        Output("portfolio-heatmap-summary", "children"),
        Output("portfolio-heatmap-chart", "figure"),
        Output("portfolio-heatmap-table", "children"),
        Input("chart-selector", "value"),
    )
    def update_chart(selected_value: Optional[str]):
        global_records, global_error = _fetch_global_indicator_leaderboard()
        global_chart = build_global_indicator_chart(global_records, global_error)
        global_table = render_global_indicator_table(global_records, global_error)
        portfolio_records, portfolio_error = _fetch_portfolio_heatmap()
        portfolio_summary = render_portfolio_heatmap_summary(portfolio_records, portfolio_error)
        portfolio_chart = build_portfolio_heatmap_chart(portfolio_records, portfolio_error)
        portfolio_table = render_portfolio_heatmap_table(portfolio_records, portfolio_error)

        inferred_symbol, _ = _infer_symbol_timeframe_from_name(selected_value or "")
        timeframe_records: List[SymbolTimeframeSummaryRecord] = []
        timeframe_error: Optional[str] = None
        if inferred_symbol:
            timeframe_records, timeframe_error = _fetch_symbol_timeframe_summary(inferred_symbol)

        timeframe_cards = render_timeframe_summary_cards(inferred_symbol, timeframe_records, timeframe_error)
        timeframe_table = render_timeframe_summary_table(timeframe_records, timeframe_error)

        if not selected_value:
            return (
                go.Figure(),
                [],
                [],
                go.Figure(),
                html.Div("Select a dataset to view indicator metrics", className="muted"),
                global_chart,
                global_table,
                timeframe_cards,
                timeframe_table,
                portfolio_summary,
                portfolio_chart,
                portfolio_table,
            )

        chart_path = DATA_DIR / selected_value
        df_chart = load_chart_df(chart_path)
        trade_path = find_trade_file(chart_path)
        df_trades = load_trade_df(trade_path) if trade_path else None

        figure = build_figure(df_chart, df_trades)
        stats = summarize_stats(df_chart, df_trades)
        cards = render_stats_cards(stats, df_trades is not None and not df_trades.empty)
        signal_cards = render_signal_cards(df_chart, df_trades)
        leaderboard, baseline = compute_indicator_leaderboard(df_trades)
        leaderboard_chart = build_indicator_leaderboard_chart(leaderboard, baseline)
        leaderboard_table = render_indicator_table(leaderboard, baseline)
        return (
            figure,
            cards,
            signal_cards,
            leaderboard_chart,
            leaderboard_table,
            global_chart,
            global_table,
            timeframe_cards,
            timeframe_table,
            portfolio_summary,
            portfolio_chart,
            portfolio_table,
        )

    @app.callback(
        Output("download-png-file", "data"),
        Input("download-png", "n_clicks"),
        State("chart-selector", "value"),
        prevent_initial_call=True,
    )
    def download_png(n_clicks: int, selected_value: Optional[str]):
        return _download_image(selected_value, "png")

    @app.callback(
        Output("download-svg-file", "data"),
        Input("download-svg", "n_clicks"),
        State("chart-selector", "value"),
        prevent_initial_call=True,
    )
    def download_svg(n_clicks: int, selected_value: Optional[str]):
        return _download_image(selected_value, "svg")

    return app


def _download_image(selected_value: Optional[str], fmt: str):
    if not selected_value:
        return None
    chart_path = DATA_DIR / selected_value
    if not chart_path.exists():
        return None

    df_chart = load_chart_df(chart_path)
    trade_path = find_trade_file(chart_path)
    df_trades = load_trade_df(trade_path) if trade_path else None
    figure = build_figure(df_chart, df_trades)

    buffer = BytesIO()
    pio.write_image(figure, buffer, format=fmt, scale=2)
    buffer.seek(0)

    filename = chart_path.with_suffix(f".{fmt}").name
    return {
        "content": buffer.getvalue(),
        "filename": filename,
        "type": "image/png" if fmt == "png" else "image/svg+xml",
    }


def main() -> None:
    chart_files = find_chart_files(DATA_DIR)
    app = create_app(chart_files)
    if not chart_files:
        print("No chart datasets found under", DATA_DIR)
    app.run_server(debug=True)


if __name__ == "__main__":
    main()
