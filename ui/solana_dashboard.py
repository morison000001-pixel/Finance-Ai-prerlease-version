"""Interactive Plotly Dash dashboard for Solana scalper backtest artifacts.

Run this app after exporting chart and trade CSVs via
`ta4jexamples.solana.SolanaScalperBacktest`. It will automatically discover the
latest chart files inside `solana-datasets/` and render an interactive
candlestick chart with entry/exit markers, plus basic trade statistics.
"""

from __future__ import annotations

import math
from io import BytesIO
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
from dash import Dash, Input, Output, State, dcc, html
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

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


def render_signal_cards(df_chart: pd.DataFrame, df_trades: Optional[pd.DataFrame]) -> List[html.Div]:
    if df_chart is None or df_chart.empty:
        return [
            _signal_card(
                "Signal overview",
                "Waiting for chart",
                ["Load a dataset to surface the most recent signal context."],
                muted=True,
            )
        ]

    if df_trades is None or df_trades.empty:
        last_price = df_chart["close"].iloc[-1]
        last_time = df_chart["timestamp_iso"].iloc[-1]
        return [
            _signal_card(
                "Signal overview",
                "No trades exported",
                [
                    f"Latest bar {last_time.strftime('%Y-%m-%d %H:%M UTC')} at {last_price:.4f} USDT.",
                    "Run the strategy with trade export enabled to see entry/exit guidance.",
                ],
                muted=True,
            )
        ]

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
    hit_rate = confidence_window["is_profitable"].mean()
    expectancy = confidence_window["gross_return_pct"].mean()
    confidence_label = _confidence_label(hit_rate)

    rationale_items = list(_rationale_messages(latest_trade))
    if not rationale_items:
        rationale_items.append("No qualitative signals exported for this trade.")

    clean_hit_rate = None if hit_rate is None or math.isnan(hit_rate) else float(hit_rate)
    clean_expectancy = None if expectancy is None or math.isnan(expectancy) else float(expectancy)
    clean_gross = None if gross_return is None or math.isnan(gross_return) else float(gross_return)

    cards = [
        _signal_card(
            "Latest signal",
            f"{side} @ {_format_optional(entry_price, precision=2)} USDT",
            [
                f"Entry: {entry_time}" if entry_time else "Entry time unavailable",
                f"Exit target: {_format_optional(exit_price, precision=2)} USDT" if exit_price is not None else "Exit target unavailable",
                f"Holding window: {int(holding)} bars" if holding is not None and not math.isnan(holding) else "Holding window unavailable",
            ],
        ),
        _signal_card(
            "Confidence",
            confidence_label,
            [
                f"Hit rate (last {len(confidence_window)} trades): {_format_optional(clean_hit_rate, suffix='%', precision=0, scale=100)}",
                f"Avg return: {_format_optional(clean_expectancy, suffix='%', precision=2)}",
                f"Latest trade PnL: {_format_optional(clean_gross, suffix='%', precision=2)}",
            ],
        ),
        _signal_card(
            "Rationale",
            "Context",
            rationale_items,
        ),
    ]

    return cards


def _format_optional(value: Optional[float], suffix: str = "", precision: int = 2, scale: Optional[float] = None) -> str:
    if value is None:
        return "n/a"
    scaled = value * scale if scale is not None else value
    return f"{scaled:.{precision}f}{suffix}"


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


def _marker_price(row: pd.Series, signal_type: str) -> float:
    buffer = (row["high"] - row["low"]) * 0.02 or 0.0001
    if signal_type == "entry_signals":
        return row["low"] - buffer
    return row["high"] + buffer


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
            dcc.Download(id="download-png-file"),
            dcc.Download(id="download-svg-file"),
        ],
        style={"maxWidth": "1200px", "margin": "0 auto", "padding": "24px"},
    )

    @app.callback(
        Output("chart-graph", "figure"),
        Output("stats-container", "children"),
        Output("signal-card-container", "children"),
        Input("chart-selector", "value"),
    )
    def update_chart(selected_value: Optional[str]):
        if not selected_value:
            return go.Figure(), [], []

        chart_path = DATA_DIR / selected_value
        df_chart = load_chart_df(chart_path)
        trade_path = find_trade_file(chart_path)
        df_trades = load_trade_df(trade_path) if trade_path else None

        figure = build_figure(df_chart, df_trades)
        stats = summarize_stats(df_chart, df_trades)
        cards = render_stats_cards(stats, df_trades is not None and not df_trades.empty)
        signal_cards = render_signal_cards(df_chart, df_trades)
        return figure, cards, signal_cards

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
