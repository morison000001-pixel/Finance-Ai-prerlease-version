"""DuckDB-backed feature store for aggregated trade metrics.

The feature store provides a lightweight layer to reuse backtest trade exports
across downstream services. It intentionally keeps a pure-Python ingestion
surface so it can operate in headless or scheduled environments without
requiring the full orchestrator stack to be spun up.
"""
from __future__ import annotations

import csv
import json
import math
import os
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Dict, Iterable, Iterator, List, Optional, Sequence

try:  # DuckDB is optional until ingestion is invoked.
    import duckdb
except Exception:  # pragma: no cover - import guard for environments without duckdb
    duckdb = None  # type: ignore[misc]


AI_FEATURE_STORE_PATH = "AI_FEATURE_STORE_PATH"


class FeatureStoreUnavailable(RuntimeError):
    """Raised when the feature store cannot be accessed."""


@dataclass(slots=True)
class TradeMetricsRecord:
    dataset_id: str
    source_path: str
    symbol: Optional[str]
    timeframe: Optional[str]
    run_label: Optional[str]
    trades_total: int
    wins: int
    losses: int
    win_rate: float
    avg_win: float
    avg_loss: float
    expectancy: float
    avg_return_pct: float
    net_return_pct: Optional[float]
    hold_minutes_avg: Optional[float]
    ingested_at: datetime
    tags: Dict[str, str]

    def as_dict(self) -> Dict[str, object]:
        payload = asdict(self)
        payload["ingested_at"] = self.ingested_at.astimezone(UTC).isoformat()
        return payload


@dataclass(slots=True)
class IndicatorLeaderboardRecord:
    dataset_id: str
    source_path: str
    symbol: str
    timeframe: str
    run_label: Optional[str]
    rank: int
    trades_total: int
    win_rate: float
    expectancy: float
    avg_return_pct: float
    net_return_pct: Optional[float]
    hold_minutes_avg: Optional[float]
    ingested_at: datetime
    tags: Dict[str, str]

    def as_dict(self) -> Dict[str, object]:
        payload = asdict(self)
        payload["ingested_at"] = self.ingested_at.astimezone(UTC).isoformat()
        return payload


@dataclass(slots=True)
class PortfolioHeatmapRecord:
    symbol: str
    timeframe: str
    expectancy_best: float
    expectancy_avg: float
    win_rate_avg: float
    trades_total: int
    run_count: int

    def as_dict(self) -> Dict[str, object]:
        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "expectancy_best": self.expectancy_best,
            "expectancy_avg": self.expectancy_avg,
            "win_rate_avg": self.win_rate_avg,
            "trades_total": self.trades_total,
            "run_count": self.run_count,
        }


@dataclass(slots=True)
class _RawTrade:
    gross_return_pct: Optional[float]
    net_return_pct: Optional[float]
    is_profitable: Optional[int]
    entry_time: Optional[datetime]
    exit_time: Optional[datetime]


@contextmanager
def _connect(path: Path) -> Iterator["duckdb.DuckDBPyConnection"]:
    if duckdb is None:
        raise FeatureStoreUnavailable("duckdb package is not installed")

    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        yield connection
    finally:
        connection.close()


def _ensure_schema(connection: "duckdb.DuckDBPyConnection") -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS trade_metrics (
            dataset_id TEXT,
            source_path TEXT,
            symbol TEXT,
            timeframe TEXT,
            run_label TEXT,
            trades_total INTEGER,
            wins INTEGER,
            losses INTEGER,
            win_rate DOUBLE,
            avg_win DOUBLE,
            avg_loss DOUBLE,
            expectancy DOUBLE,
            avg_return_pct DOUBLE,
            net_return_pct DOUBLE,
            hold_minutes_avg DOUBLE,
            ingested_at TIMESTAMP,
            tags TEXT,
            PRIMARY KEY (dataset_id, source_path)
        )
        """
    )


def _load_feature_store_path(path: Optional[Path] = None) -> Path:
    if path is not None:
        return path.expanduser()

    env_path = os.getenv(AI_FEATURE_STORE_PATH)
    if not env_path:
        raise FeatureStoreUnavailable("Feature store path not configured")
    return Path(env_path).expanduser()


def _looks_like_timeframe(token: str) -> bool:
    if not token:
        return False
    if token[-1].lower() not in {"m", "h", "d", "w"}:
        return False
    return token[:-1].isdigit()


def _infer_metadata(csv_path: Path) -> Dict[str, Optional[str]]:
    stem = csv_path.stem
    parts = stem.split("_")
    symbol: Optional[str] = None
    timeframe: Optional[str] = None
    run_label: Optional[str] = None

    for token in reversed(parts):
        if timeframe is None and _looks_like_timeframe(token):
            timeframe = token
            continue
        if symbol is None and token.isupper() and 2 < len(token) <= 12:
            symbol = token
            continue
        if run_label is None and token and (token.isdigit() or token.isalpha()):
            run_label = token
        if symbol and timeframe and run_label:
            break

    dataset_id = stem
    tags: Dict[str, str] = {"file_name": csv_path.name}
    if symbol:
        tags.setdefault("symbol", symbol)
    if timeframe:
        tags.setdefault("timeframe", timeframe)
    if run_label:
        tags.setdefault("run_label", run_label)

    return {
        "dataset_id": dataset_id,
        "symbol": symbol,
        "timeframe": timeframe,
        "run_label": run_label,
        "tags": tags,
    }


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _read_trades(csv_path: Path) -> List[_RawTrade]:
    trades: List[_RawTrade] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            gross_return: Optional[float] = None
            net_return: Optional[float] = None
            is_profitable: Optional[int] = None

            if "gross_return_pct" in row and row["gross_return_pct"]:
                try:
                    gross_return = float(row["gross_return_pct"])
                except ValueError:
                    gross_return = None

            if "net_return_pct" in row and row["net_return_pct"]:
                try:
                    net_return = float(row["net_return_pct"])
                except ValueError:
                    net_return = None

            if "is_profitable" in row and row["is_profitable"]:
                try:
                    is_profitable = int(float(row["is_profitable"]))
                    if is_profitable not in (0, 1):
                        is_profitable = 1 if is_profitable > 0 else 0
                except ValueError:
                    is_profitable = None

            entry_time = _parse_datetime(row.get("entry_time_iso"))
            exit_time = _parse_datetime(row.get("exit_time_iso"))

            trades.append(
                _RawTrade(
                    gross_return_pct=gross_return,
                    net_return_pct=net_return,
                    is_profitable=is_profitable,
                    entry_time=entry_time,
                    exit_time=exit_time,
                )
            )
    return trades


def _compute_metrics(trades: Sequence[_RawTrade]) -> Dict[str, Optional[float]]:
    total = len(trades)
    if total == 0:
        return {
            "trades_total": 0,
            "wins": 0,
            "losses": 0,
            "win_rate": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
            "expectancy": 0.0,
            "avg_return_pct": 0.0,
            "net_return_pct": None,
            "hold_minutes_avg": None,
        }

    wins: List[float] = []
    losses: List[float] = []
    all_returns: List[float] = []
    net_returns: List[float] = []
    hold_minutes: List[float] = []

    win_count = 0

    for trade in trades:
        gross = trade.gross_return_pct or 0.0
        all_returns.append(gross)
        if trade.net_return_pct is not None:
            net_returns.append(trade.net_return_pct)

        flag = trade.is_profitable
        if flag is None:
            flag = 1 if gross >= 0 else 0

        if flag == 1:
            win_count += 1
            wins.append(gross)
        else:
            losses.append(gross)

        if trade.entry_time and trade.exit_time:
            delta = (trade.exit_time - trade.entry_time).total_seconds() / 60.0
            if not math.isnan(delta):
                hold_minutes.append(delta)

    losses_count = total - win_count
    win_rate = win_count / total if total else 0.0
    avg_win = mean(wins) if wins else 0.0
    avg_loss = mean(losses) if losses else 0.0
    expectancy = (win_rate * avg_win) + ((1 - win_rate) * avg_loss)
    avg_return_pct = mean(all_returns) if all_returns else 0.0
    net_return_avg = mean(net_returns) if net_returns else None
    hold_minutes_avg = mean(hold_minutes) if hold_minutes else None

    return {
        "trades_total": total,
        "wins": win_count,
        "losses": losses_count,
        "win_rate": round(win_rate, 6),
        "avg_win": round(avg_win, 6),
        "avg_loss": round(avg_loss, 6),
        "expectancy": round(expectancy, 6),
        "avg_return_pct": round(avg_return_pct, 6),
        "net_return_pct": round(net_return_avg, 6) if net_return_avg is not None else None,
        "hold_minutes_avg": round(hold_minutes_avg, 6) if hold_minutes_avg is not None else None,
    }


def ingest_trade_csv(
    csv_path: Path,
    store_path: Optional[Path] = None,
    *,
    dataset_id: Optional[str] = None,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
    run_label: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
) -> TradeMetricsRecord:
    """Compute trade metrics from ``csv_path`` and persist them into DuckDB."""

    csv_path = csv_path.expanduser()
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    inferred = _infer_metadata(csv_path)

    dataset_id = dataset_id or inferred["dataset_id"]
    symbol = symbol or inferred["symbol"]
    timeframe = timeframe or inferred["timeframe"]
    run_label = run_label or inferred["run_label"]
    combined_tags = {**inferred["tags"], **(tags or {})}

    trades = _read_trades(csv_path)
    metrics = _compute_metrics(trades)
    ingested_at = datetime.now(tz=UTC)

    store = _load_feature_store_path(store_path)
    with _connect(store) as connection:
        _ensure_schema(connection)
        connection.execute(
            "DELETE FROM trade_metrics WHERE dataset_id = ? AND source_path = ?",
            (dataset_id, str(csv_path)),
        )
        connection.execute(
            """
            INSERT INTO trade_metrics (
                dataset_id,
                source_path,
                symbol,
                timeframe,
                run_label,
                trades_total,
                wins,
                losses,
                win_rate,
                avg_win,
                avg_loss,
                expectancy,
                avg_return_pct,
                net_return_pct,
                hold_minutes_avg,
                ingested_at,
                tags
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                str(csv_path),
                symbol,
                timeframe,
                run_label,
                metrics["trades_total"],
                metrics["wins"],
                metrics["losses"],
                metrics["win_rate"],
                metrics["avg_win"],
                metrics["avg_loss"],
                metrics["expectancy"],
                metrics["avg_return_pct"],
                metrics["net_return_pct"],
                metrics["hold_minutes_avg"],
                ingested_at,
                json.dumps(combined_tags, ensure_ascii=False),
            ),
        )

    return TradeMetricsRecord(
        dataset_id=dataset_id,
        source_path=str(csv_path),
        symbol=symbol,
        timeframe=timeframe,
        run_label=run_label,
        trades_total=metrics["trades_total"],
        wins=metrics["wins"],
        losses=metrics["losses"],
        win_rate=metrics["win_rate"],
        avg_win=metrics["avg_win"],
        avg_loss=metrics["avg_loss"],
        expectancy=metrics["expectancy"],
        avg_return_pct=metrics["avg_return_pct"],
        net_return_pct=metrics["net_return_pct"],
        hold_minutes_avg=metrics["hold_minutes_avg"],
        ingested_at=ingested_at,
        tags=combined_tags,
    )


def list_trade_metrics(
    store_path: Optional[Path] = None,
    *,
    limit: int = 50,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
) -> List[TradeMetricsRecord]:
    """Return the most recent trade metrics stored in DuckDB."""

    store = _load_feature_store_path(store_path)
    with _connect(store) as connection:
        _ensure_schema(connection)

        query = [
            "SELECT dataset_id, source_path, symbol, timeframe, run_label, trades_total,",
            "wins, losses, win_rate, avg_win, avg_loss, expectancy, avg_return_pct,",
            "net_return_pct, hold_minutes_avg, ingested_at, tags",
            "FROM trade_metrics",
        ]
        conditions: List[str] = []
        params: List[object] = []

        if symbol:
            conditions.append("UPPER(symbol) = UPPER(?)")
            params.append(symbol)
        if timeframe:
            conditions.append("LOWER(timeframe) = LOWER(?)")
            params.append(timeframe)

        if conditions:
            query.append("WHERE " + " AND ".join(conditions))

        query.append("ORDER BY ingested_at DESC LIMIT ?")
        params.append(limit)

        rows = connection.execute(" ".join(query), params).fetchall()

    records = []
    for row in rows:
        (
            dataset_id,
            source_path,
            symbol_val,
            timeframe_val,
            run_label,
            trades_total,
            wins,
            losses,
            win_rate,
            avg_win,
            avg_loss,
            expectancy,
            avg_return_pct,
            net_return_pct,
            hold_minutes_avg,
            ingested_at,
            tags_json,
        ) = row
        if isinstance(ingested_at, datetime):
            ingested_dt = ingested_at if ingested_at.tzinfo else ingested_at.replace(tzinfo=UTC)
        elif isinstance(ingested_at, str):
            ingested_dt = _parse_datetime(ingested_at)
        elif isinstance(ingested_at, (int, float)):
            ingested_dt = datetime.fromtimestamp(float(ingested_at), tz=UTC)
        else:
            ingested_dt = None
        if ingested_dt is None:
            ingested_dt = datetime.now(tz=UTC)
        tags_dict = json.loads(tags_json) if tags_json else {}
        records.append(
            TradeMetricsRecord(
                dataset_id=dataset_id,
                source_path=source_path,
                symbol=symbol_val,
                timeframe=timeframe_val,
                run_label=run_label,
                trades_total=int(trades_total),
                wins=int(wins),
                losses=int(losses),
                win_rate=float(win_rate),
                avg_win=float(avg_win),
                avg_loss=float(avg_loss),
                expectancy=float(expectancy),
                avg_return_pct=float(avg_return_pct),
                net_return_pct=float(net_return_pct) if net_return_pct is not None else None,
                hold_minutes_avg=float(hold_minutes_avg) if hold_minutes_avg is not None else None,
                ingested_at=ingested_dt or datetime.now(tz=UTC),
                tags={str(k): str(v) for k, v in tags_dict.items()},
            )
        )
    return records

def list_indicator_leaderboard(
    store_path: Optional[Path] = None,
    *,
    per_group: int = 3,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
    min_trades: int = 5,
) -> List[IndicatorLeaderboardRecord]:
    """Return the top-performing strategy runs per symbol/timeframe.

    Results are ranked primarily by expectancy, breaking ties via win-rate,
    trade throughput, and recency. ``per_group`` controls how many entries are
    surfaced for each (symbol, timeframe) bucket.
    """

    if per_group <= 0:
        return []

    store = _load_feature_store_path(store_path)
    with _connect(store) as connection:
        _ensure_schema(connection)

        filters: List[str] = [
            "symbol IS NOT NULL",
            "timeframe IS NOT NULL",
        ]
        params: List[object] = []

        if symbol:
            filters.append("symbol = ?")
            params.append(symbol)
        if timeframe:
            filters.append("timeframe = ?")
            params.append(timeframe)
        if min_trades > 0:
            filters.append("trades_total >= ?")
            params.append(min_trades)

        where_clause = " AND ".join(filters) if filters else "TRUE"

        query = f"""
            SELECT * FROM (
                SELECT
                    dataset_id,
                    source_path,
                    symbol,
                    timeframe,
                    run_label,
                    trades_total,
                    wins,
                    losses,
                    win_rate,
                    avg_win,
                    avg_loss,
                    expectancy,
                    avg_return_pct,
                    net_return_pct,
                    hold_minutes_avg,
                    ingested_at,
                    tags,
                    ROW_NUMBER() OVER (
                        PARTITION BY symbol, timeframe
                        ORDER BY expectancy DESC, win_rate DESC, trades_total DESC, ingested_at DESC
                    ) AS leaderboard_rank
                FROM trade_metrics
                WHERE {where_clause}
            ) ranked
            WHERE leaderboard_rank <= ?
            ORDER BY symbol, timeframe, leaderboard_rank
        """

        results = connection.execute(query, (*params, per_group)).fetchall()

    entries: List[IndicatorLeaderboardRecord] = []
    for row in results:
        (
            dataset_id,
            source_path,
            symbol_value,
            timeframe_value,
            run_label,
            trades_total,
            _wins,
            _losses,
            win_rate,
            _avg_win,
            _avg_loss,
            expectancy,
            avg_return_pct,
            net_return_pct,
            hold_minutes_avg,
            ingested_at,
            tags_json,
            leaderboard_rank,
        ) = row

        tags_payload = json.loads(tags_json or "{}")
        if symbol_value is None or timeframe_value is None:
            # Defensive guard—filters should prevent this, but skip if NULL sneaks through.
            continue

        ingested_at_value = ingested_at
        if isinstance(ingested_at, datetime):
            if ingested_at.tzinfo is None:
                ingested_at_value = ingested_at.replace(tzinfo=UTC)
            else:
                ingested_at_value = ingested_at.astimezone(UTC)
        elif isinstance(ingested_at, str):
            parsed = _parse_datetime(ingested_at)
            ingested_at_value = parsed or datetime.now(tz=UTC)
        else:
            ingested_at_value = datetime.now(tz=UTC)

        entries.append(
            IndicatorLeaderboardRecord(
                dataset_id=dataset_id,
                source_path=source_path,
                symbol=symbol_value,
                timeframe=timeframe_value,
                run_label=run_label,
                rank=int(leaderboard_rank),
                trades_total=int(trades_total),
                win_rate=float(win_rate),
                expectancy=float(expectancy),
                avg_return_pct=float(avg_return_pct),
                net_return_pct=(float(net_return_pct) if net_return_pct is not None else None),
                hold_minutes_avg=(float(hold_minutes_avg) if hold_minutes_avg is not None else None),
                ingested_at=ingested_at_value,
                tags={str(k): str(v) for k, v in tags_payload.items()},
            )
        )

    return entries


def list_portfolio_heatmap(
    store_path: Optional[Path] = None,
    *,
    symbol: Optional[str] = None,
    timeframe: Optional[str] = None,
    min_trades: int = 5,
) -> List[PortfolioHeatmapRecord]:
    """Aggregate expectancy and win-rate across symbol/timeframe buckets."""

    store = _load_feature_store_path(store_path)
    with _connect(store) as connection:
        _ensure_schema(connection)

        filters: List[str] = [
            "symbol IS NOT NULL",
            "timeframe IS NOT NULL",
        ]
        params: List[object] = []

        if symbol:
            filters.append("symbol = ?")
            params.append(symbol)
        if timeframe:
            filters.append("timeframe = ?")
            params.append(timeframe)
        if min_trades > 0:
            filters.append("trades_total >= ?")
            params.append(min_trades)

        where_clause = " AND ".join(filters) if filters else "TRUE"

        query = f"""
                SELECT
                    symbol,
                    timeframe,
                    MAX(expectancy) AS expectancy_best,
                    AVG(expectancy) AS expectancy_avg,
                    AVG(win_rate) AS win_rate_avg,
                    SUM(trades_total) AS trades_total_sum,
                    COUNT(*) AS run_count
                FROM trade_metrics
                WHERE {where_clause}
                GROUP BY symbol, timeframe
                ORDER BY symbol, timeframe
            """

        rows = connection.execute(query, params).fetchall()

    records: List[PortfolioHeatmapRecord] = []
    for row in rows:
        (
            symbol_value,
            timeframe_value,
            expectancy_best,
            expectancy_avg,
            win_rate_avg,
            trades_total_sum,
            run_count,
        ) = row

        if symbol_value is None or timeframe_value is None:
            continue

        records.append(
            PortfolioHeatmapRecord(
                symbol=symbol_value,
                timeframe=timeframe_value,
                expectancy_best=float(expectancy_best) if expectancy_best is not None else float("nan"),
                expectancy_avg=float(expectancy_avg) if expectancy_avg is not None else float("nan"),
                win_rate_avg=float(win_rate_avg) if win_rate_avg is not None else float("nan"),
                trades_total=int(trades_total_sum) if trades_total_sum is not None else 0,
                run_count=int(run_count) if run_count is not None else 0,
            )
        )

    return records


@dataclass(slots=True)
class SymbolTimeframeSummaryRecord:
    dataset_id: str
    source_path: str
    symbol: str
    timeframe: str
    run_label: Optional[str]
    trades_total: int
    win_rate: float
    expectancy: float
    avg_return_pct: float
    net_return_pct: Optional[float]
    hold_minutes_avg: Optional[float]
    ingested_at: datetime
    tags: Dict[str, str]

    def as_dict(self) -> Dict[str, object]:
        payload = asdict(self)
        payload["ingested_at"] = self.ingested_at.astimezone(UTC).isoformat()
        return payload


def list_symbol_timeframe_summary(
    store_path: Optional[Path] = None,
    *,
    symbol: Optional[str] = None,
    min_trades: int = 5,
    limit: Optional[int] = None,
) -> List[SymbolTimeframeSummaryRecord]:
    """Return the top-performing run per symbol/timeframe bucket."""

    store = _load_feature_store_path(store_path)
    with _connect(store) as connection:
        _ensure_schema(connection)

        filters: List[str] = [
            "symbol IS NOT NULL",
            "timeframe IS NOT NULL",
        ]
        params: List[object] = []

        if symbol:
            filters.append("symbol = ?")
            params.append(symbol)
        if min_trades > 0:
            filters.append("trades_total >= ?")
            params.append(min_trades)

        where_clause = " AND ".join(filters) if filters else "TRUE"

        query = [
            "SELECT",
            "    dataset_id,",
            "    source_path,",
            "    symbol,",
            "    timeframe,",
            "    run_label,",
            "    trades_total,",
            "    wins,",
            "    losses,",
            "    win_rate,",
            "    avg_win,",
            "    avg_loss,",
            "    expectancy,",
            "    avg_return_pct,",
            "    net_return_pct,",
            "    hold_minutes_avg,",
            "    ingested_at,",
            "    tags",
            "FROM (",
            "    SELECT",
            "        dataset_id,",
            "        source_path,",
            "        symbol,",
            "        timeframe,",
            "        run_label,",
            "        trades_total,",
            "        wins,",
            "        losses,",
            "        win_rate,",
            "        avg_win,",
            "        avg_loss,",
            "        expectancy,",
            "        avg_return_pct,",
            "        net_return_pct,",
            "        hold_minutes_avg,",
            "        ingested_at,",
            "        tags,",
            "        ROW_NUMBER() OVER (",
            "            PARTITION BY symbol, timeframe",
            "            ORDER BY expectancy DESC, win_rate DESC, trades_total DESC, ingested_at DESC",
            "        ) AS row_rank",
            "    FROM trade_metrics",
            f"    WHERE {where_clause}",
            ") ranked",
            "WHERE row_rank = 1",
            "ORDER BY symbol, timeframe",
        ]

        if limit is not None and limit > 0:
            query.append("LIMIT ?")
            params.append(limit)

        rows = connection.execute(" ".join(query), params).fetchall()

    records: List[SymbolTimeframeSummaryRecord] = []
    for row in rows:
        (
            dataset_id,
            source_path,
            symbol_value,
            timeframe_value,
            run_label,
            trades_total,
            wins,
            losses,
            win_rate,
            avg_win,
            avg_loss,
            expectancy,
            avg_return_pct,
            net_return_pct,
            hold_minutes_avg,
            ingested_at,
            tags_json,
        ) = row

        ingested_at_value = ingested_at
        if isinstance(ingested_at, datetime):
            if ingested_at.tzinfo is None:
                ingested_at_value = ingested_at.replace(tzinfo=UTC)
            else:
                ingested_at_value = ingested_at.astimezone(UTC)
        elif isinstance(ingested_at, str):
            parsed = _parse_datetime(ingested_at)
            ingested_at_value = parsed or datetime.now(tz=UTC)
        else:
            ingested_at_value = datetime.now(tz=UTC)

        tags_payload = json.loads(tags_json or "{}")

        records.append(
            SymbolTimeframeSummaryRecord(
                dataset_id=dataset_id,
                source_path=source_path,
                symbol=symbol_value,
                timeframe=timeframe_value,
                run_label=run_label,
                trades_total=int(trades_total),
                win_rate=float(win_rate),
                expectancy=float(expectancy),
                avg_return_pct=float(avg_return_pct),
                net_return_pct=float(net_return_pct) if net_return_pct is not None else None,
                hold_minutes_avg=float(hold_minutes_avg) if hold_minutes_avg is not None else None,
                ingested_at=ingested_at_value,
                tags={str(k): str(v) for k, v in tags_payload.items()},
            )
        )

    return records


def ingest_multiple(
    csv_paths: Iterable[Path],
    store_path: Optional[Path] = None,
) -> List[TradeMetricsRecord]:
    """Convenience helper to ingest multiple CSV files in one call."""

    records = []
    for csv_path in csv_paths:
        records.append(ingest_trade_csv(csv_path, store_path))
    return records


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Ingest backtest trade CSVs into the feature store")
    parser.add_argument("inputs", nargs="+", type=Path, help="Trade CSV files to ingest")
    parser.add_argument("--store", type=Path, help="Path to the DuckDB feature store file")
    parser.add_argument("--dataset-id", help="Override dataset identifier for all ingested files")
    parser.add_argument("--symbol", help="Override symbol metadata")
    parser.add_argument("--timeframe", help="Override timeframe metadata")
    parser.add_argument("--run-label", help="Override run label metadata")

    args = parser.parse_args(argv)
    overrides = {
        "dataset_id": args.dataset_id,
        "symbol": args.symbol,
        "timeframe": args.timeframe,
        "run_label": args.run_label,
    }

    inserted = []
    for csv_path in args.inputs:
        record = ingest_trade_csv(
            csv_path,
            args.store,
            dataset_id=overrides["dataset_id"],
            symbol=overrides["symbol"],
            timeframe=overrides["timeframe"],
            run_label=overrides["run_label"],
        )
        inserted.append(record)

    print(json.dumps([record.as_dict() for record in inserted], ensure_ascii=False, indent=2))  # noqa: T201
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI guard
    raise SystemExit(main())
