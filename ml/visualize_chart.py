"""Interactive visualization for Solana scalper chart exports.

This script takes the CSV artifacts produced by
`ta4jexamples.solana.SolanaScalperBacktest` and renders an interactive HTML
chart with entry/exit markers, equity curve, and indicator overlays.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable

import pandas as pd
import plotly.graph_objects as go


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render an interactive candlestick chart from the Solana scalper exports.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--chart-csv",
        required=True,
        type=Path,
        help="Path to the `solana_scalper_chart_*.csv` file.",
    )
    parser.add_argument(
        "--trades-csv",
        type=Path,
        help="Optional path to the `solana_scalper_trades_*.csv` file for detailed markers.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional path to persist the interactive HTML file. If omitted, the HTML is printed to stdout.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit visualization to the most recent N bars to keep the chart responsive.",
    )
    parser.add_argument(
        "--title",
        type=str,
        default="Solana Scalper Backtest",
        help="Title for the generated chart.",
    )
    return parser.parse_args(argv)


def load_chart_data(path: Path, limit: int | None) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["timestamp_iso"])
    frame = frame.sort_values("timestamp_iso").reset_index(drop=True)
    if limit is not None and limit > 0:
        frame = frame.tail(limit).reset_index(drop=True)
    return frame


def load_trade_markers(path: Path | None) -> pd.DataFrame | None:
    if path is None:
        return None
    trades = pd.read_csv(path, parse_dates=["entry_time_iso", "exit_time_iso"])
    trades = trades.sort_values("entry_time_iso").reset_index(drop=True)
    return trades


def build_figure(chart: pd.DataFrame, trades: pd.DataFrame | None, title: str) -> go.Figure:
    fig = go.Figure()

    fig.add_trace(
        go.Candlestick(
            x=chart["timestamp_iso"],
            open=chart["open"],
            high=chart["high"],
            low=chart["low"],
            close=chart["close"],
            name="Price",
            increasing_line_color="#26a69a",
            decreasing_line_color="#ef5350",
            hovertext=[
                (
                    f"Volume: {vol:,.2f}<br>Entries: {entry}<br>Exits: {exit}\n"
                    f"Equity: {equity:.4f}"
                )
                for vol, entry, exit, equity in zip(
                    chart["volume"],
                    chart["entry_signals"],
                    chart["exit_signals"],
                    chart["equity_curve"],
                )
            ],
            hoverinfo="x+text",
        )
    )

    fig.add_trace(
        go.Bar(
            x=chart["timestamp_iso"],
            y=chart["volume"],
            marker_color="rgba(158,158,158,0.3)",
            name="Volume",
            yaxis="y2",
            opacity=0.5,
        )
    )

    fig.add_trace(
        go.Scatter(
            x=chart["timestamp_iso"],
            y=chart["equity_curve"],
            name="Equity",
            line=dict(color="#1e88e5", width=1.8),
            yaxis="y3",
        )
    )

    if trades is not None and not trades.empty:
        entries = trades[trades["is_profitable"] == 1]
        losses = trades[trades["is_profitable"] == 0]

        fig.add_trace(
            go.Scatter(
                x=entries["entry_time_iso"],
                y=entries["close"],
                mode="markers",
                marker=dict(color="#43a047", size=6, symbol="triangle-up"),
                name="Profitable entry",
                yaxis="y",
                hovertext=[
                    f"PnL: {row['gross_return_pct']:.2f}%" for _, row in entries.iterrows()
                ],
                hoverinfo="x+text",
            )
        )

        fig.add_trace(
            go.Scatter(
                x=losses["entry_time_iso"],
                y=losses["close"],
                mode="markers",
                marker=dict(color="#e53935", size=6, symbol="triangle-up"),
                name="Losing entry",
                yaxis="y",
                hovertext=[
                    f"PnL: {row['gross_return_pct']:.2f}%" for _, row in losses.iterrows()
                ],
                hoverinfo="x+text",
            )
        )

        fig.add_trace(
            go.Scatter(
                x=trades["exit_time_iso"],
                y=trades["close"],
                mode="markers",
                marker=dict(color="#6d4c41", size=5, symbol="x"),
                name="Exit",
                yaxis="y",
            )
        )

    fig.update_layout(
        title=title,
        template="plotly_dark",
        xaxis=dict(rangeslider=dict(visible=True), type="date"),
        yaxis=dict(title="Price", fixedrange=False),
        yaxis2=dict(
            title="Volume",
            overlaying="y",
            side="right",
            showgrid=False,
            rangemode="tozero",
        ),
        yaxis3=dict(
            title="Equity",
            overlaying="y",
            side="left",
            showgrid=False,
            anchor="free",
            position=0.02,
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=60, r=80, t=60, b=40),
        hovermode="x unified",
    )

    return fig


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)

    chart_df = load_chart_data(args.chart_csv, args.limit)
    trades_df = load_trade_markers(args.trades_csv)

    figure = build_figure(chart_df, trades_df, args.title)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        figure.write_html(args.output, auto_open=False, include_plotlyjs="cdn")
        print(f"Interactive chart written to {args.output.resolve()}")
    else:
        html = figure.to_html(include_plotlyjs="cdn", full_html=True)
        print(html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
