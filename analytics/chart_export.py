"""Utilities for generating chart overlays (PNG/SVG) from exported datasets.

This module scans the ``solana-datasets`` directory, loads the paired chart and
trade CSV files emitted by the Java backtests, and renders static image exports
using the existing Dash figure logic.  It can be invoked as a library function
or as a CLI utility via ``python -m analytics.chart_export``.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

import plotly.io as pio

from ui.solana_dashboard import (
    DATA_DIR as DEFAULT_DATA_DIR,
    build_figure,
    find_chart_files,
    find_trade_file,
    load_chart_df,
    load_trade_df,
)


def generate_overlays(
    *,
    data_dir: Path,
    output_dir: Path,
    formats: Sequence[str] = ("png", "svg"),
    limit: int | None = None,
    overwrite: bool = False,
) -> List[Path]:
    """Render chart overlays for exported datasets.

    Args:
        data_dir: Directory containing chart/trade CSV exports.
        output_dir: Destination folder for rendered images.
        formats: Iterable of image formats supported by Plotly ``write_image``.
        limit: Optional cap on the number of chart files processed (most recent).
        overwrite: Whether to overwrite existing files with the same name.

    Returns:
        A list of file paths that were successfully written.
    """

    output_dir.mkdir(parents=True, exist_ok=True)
    normalized_formats: Tuple[str, ...] = tuple(fmt.lower() for fmt in formats)
    written: List[Path] = []

    chart_files = find_chart_files(data_dir)
    if limit is not None:
        chart_files = chart_files[-limit:]

    for chart_path in chart_files:
        trade_path = find_trade_file(chart_path)
        df_chart = load_chart_df(chart_path)
        df_trades = load_trade_df(trade_path) if trade_path else None
        figure = build_figure(df_chart, df_trades)

        for fmt in normalized_formats:
            if fmt not in {"png", "svg", "jpeg", "jpg", "webp"}:
                raise ValueError(f"Unsupported image format: {fmt}")

            target = output_dir / f"{chart_path.stem}.{fmt}"
            if target.exists() and not overwrite:
                continue

            try:
                pio.write_image(figure, target, format=fmt, scale=2)
            except ValueError as exc:  # plotly raises ValueError when kaleido is missing
                raise RuntimeError(
                    "Plotly static image export requires the 'kaleido' package."
                    " Install it via 'pip install kaleido' and retry."
                ) from exc
            written.append(target)

    return written


def _parse_args(argv: Iterable[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate chart overlays from solana datasets")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing *_chart CSV files (defaults to solana-datasets/)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory to write generated image files (defaults to data dir)",
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["png", "svg"],
        help="Image formats to generate (png, svg, jpeg, webp)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional number of most-recent chart files to render",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing files if present",
    )
    return parser.parse_args(list(argv))


def main(argv: Iterable[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    written = generate_overlays(
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        formats=args.formats,
        limit=args.limit,
        overwrite=args.overwrite,
    )
    for path in written:
        print(path)  # noqa: T201
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
