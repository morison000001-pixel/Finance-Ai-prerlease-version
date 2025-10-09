"""Market data fetchers and caching for orchestrator jobs."""
from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib import parse, request

CACHE_DIR = Path(__file__).resolve().parents[1] / "market-data"
CACHE_DIR.mkdir(exist_ok=True)

BINANCE_BASE_URL = "https://api.binance.com/api/v3/klines"
MAX_KLINES_PER_CALL = 1000

INTERVAL_TO_MILLIS: Dict[str, int] = {
    "1m": 60_000,
    "3m": 180_000,
    "5m": 300_000,
    "15m": 900_000,
    "30m": 1_800_000,
    "1h": 3_600_000,
    "2h": 7_200_000,
    "4h": 14_400_000,
    "6h": 21_600_000,
    "8h": 28_800_000,
    "12h": 43_200_000,
    "1d": 86_400_000,
    "3d": 259_200_000,
    "1w": 604_800_000,
}

LOOKBACK_UNITS: Dict[str, timedelta] = {
    "m": timedelta(days=30),
    "w": timedelta(weeks=1),
    "d": timedelta(days=1),
    "h": timedelta(hours=1),
    "min": timedelta(minutes=1),
    "y": timedelta(days=365),
}


class BinanceDataError(RuntimeError):
    """Raised when Binance market data retrieval fails."""


@dataclass(slots=True)
class DatasetInfo:
    symbol: str
    interval: str
    lookback: str
    start_time: datetime
    end_time: datetime
    path: Path
    source: str
    duration_ms: int
    rows: int

    def to_dict(self) -> Dict[str, object]:
        return {
            "symbol": self.symbol,
            "interval": self.interval,
            "lookback": self.lookback,
            "start_time": self.start_time.astimezone(UTC).isoformat(),
            "end_time": self.end_time.astimezone(UTC).isoformat(),
            "path": str(self.path),
            "source": self.source,
            "duration_ms": self.duration_ms,
            "rows": self.rows,
        }


class BinanceDataService:
    """Ensure Binance spot klines are cached locally for orchestrator jobs."""

    def __init__(self, *, cache_dir: Path | None = None, user_agent: str | None = None) -> None:
        self._cache_dir = cache_dir or CACHE_DIR
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._user_agent = user_agent or "finance-ai-orchestrator/1.0"

    def ensure_dataset(
        self,
        *,
        symbol: str,
        interval: str,
        lookback: str,
        end_time: Optional[datetime] = None,
    ) -> DatasetInfo:
        symbol = symbol.upper()
        interval = interval.lower()
        if interval not in INTERVAL_TO_MILLIS:
            raise ValueError(f"Unsupported interval '{interval}' for Binance klines")

        if end_time is None:
            end_time = datetime.now(tz=UTC)
        else:
            end_time = end_time.astimezone(UTC)

        start_time = end_time - _parse_lookback(lookback)
        cache_key = self._cache_key(symbol, interval, start_time, end_time)
        symbol_dir = self._cache_dir / symbol / interval
        symbol_dir.mkdir(parents=True, exist_ok=True)
        dataset_path = symbol_dir / f"{cache_key}.csv"
        meta_path = dataset_path.with_suffix(".meta.json")

        if dataset_path.exists() and meta_path.exists():
            info = self._load_meta(meta_path)
            if info:
                return DatasetInfo(
                    symbol=symbol,
                    interval=interval,
                    lookback=lookback,
                    start_time=datetime.fromisoformat(info["start_time"]).astimezone(UTC),
                    end_time=datetime.fromisoformat(info["end_time"]).astimezone(UTC),
                    path=dataset_path,
                    source="cache",
                    duration_ms=info.get("duration_ms", 0),
                    rows=info.get("rows", 0),
                )

        fetch_started = time.monotonic()
        rows = self._download_klines(dataset_path, symbol, interval, start_time, end_time)
        duration_ms = max(int((time.monotonic() - fetch_started) * 1000), 0)

        meta = {
            "symbol": symbol,
            "interval": interval,
            "lookback": lookback,
            "start_time": start_time.astimezone(UTC).isoformat(),
            "end_time": end_time.astimezone(UTC).isoformat(),
            "rows": rows,
            "duration_ms": duration_ms,
            "fetched_at": datetime.now(tz=UTC).isoformat(),
        }
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        return DatasetInfo(
            symbol=symbol,
            interval=interval,
            lookback=lookback,
            start_time=start_time,
            end_time=end_time,
            path=dataset_path,
            source="fetched",
            duration_ms=duration_ms,
            rows=rows,
        )

    def _cache_key(self, symbol: str, interval: str, start: datetime, end: datetime) -> str:
        return "_".join([
            symbol.lower(),
            interval,
            start.astimezone(UTC).strftime("%Y%m%dT%H%M%S"),
            end.astimezone(UTC).strftime("%Y%m%dT%H%M%S"),
        ])

    def _load_meta(self, meta_path: Path) -> Optional[Dict[str, object]]:
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def _download_klines(
        self,
        dataset_path: Path,
        symbol: str,
        interval: str,
        start_time: datetime,
        end_time: datetime,
    ) -> int:
        interval_ms = INTERVAL_TO_MILLIS[interval]
        current = int(start_time.timestamp() * 1000)
        end_ms = int(end_time.timestamp() * 1000)
        rows_written = 0
        tmp_path = dataset_path.with_suffix(".part")

        with tmp_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["timestamp_iso", "open", "high", "low", "close", "volume", "trades"])

            while current < end_ms:
                batch, last_open = self._fetch_batch(symbol, interval, current, end_ms)
                if not batch:
                    break
                for row in batch:
                    close_time_ms = int(row[6])  # close time
                    if close_time_ms > end_ms:
                        break
                    timestamp = datetime.fromtimestamp(close_time_ms / 1000, tz=UTC).isoformat()
                    writer.writerow([
                        timestamp,
                        row[1],
                        row[2],
                        row[3],
                        row[4],
                        row[5],
                        row[8],
                    ])
                    rows_written += 1
                if last_open is None or last_open <= current:
                    break
                current = last_open + interval_ms
                # Prevent tight loops if Binance returns overlapping candles
                current = min(current, end_ms)
                time.sleep(0.1)

        tmp_path.replace(dataset_path)
        return rows_written

    def _fetch_batch(
        self,
        symbol: str,
        interval: str,
        start_ms: int,
        end_ms: int,
    ) -> Tuple[list, Optional[int]]:
        params = {
            "symbol": symbol,
            "interval": interval,
            "limit": str(MAX_KLINES_PER_CALL),
            "startTime": str(start_ms),
            "endTime": str(end_ms),
        }
        url = BINANCE_BASE_URL + "?" + parse.urlencode(params)
        req = request.Request(url, headers={"User-Agent": self._user_agent})
        try:
            with request.urlopen(req, timeout=30) as resp:
                if resp.status != 200:
                    raise BinanceDataError(f"Binance returned HTTP {resp.status} for klines request")
                payload = resp.read()
        except Exception as exc:  # noqa: BLE001
            raise BinanceDataError(f"Failed to fetch klines for {symbol}: {exc}") from exc

        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:  # noqa: BLE001
            raise BinanceDataError("Malformed JSON response from Binance") from exc

        if not isinstance(data, list):
            raise BinanceDataError("Unexpected payload type from Binance klines API")

        last_open: Optional[int] = None
        batch: list = []
        for entry in data:
            if not isinstance(entry, list) or len(entry) < 12:
                continue
            open_time = int(entry[0])
            if open_time >= end_ms:
                continue
            batch.append(entry)
            last_open = open_time

        return batch, last_open


def _parse_lookback(value: str) -> timedelta:
    if not value:
        raise ValueError("Lookback value is required")

    value = value.strip().lower()
    if value.isdigit():
        raise ValueError("Lookback must include a unit suffix (e.g. 3d, 6m, 1y)")

    for unit in ("min", "h", "d", "w", "m", "y"):
        if value.endswith(unit):
            magnitude_str = value[: -len(unit)]
            if not magnitude_str:
                raise ValueError(f"Lookback magnitude missing before unit '{unit}'")
            magnitude = int(float(magnitude_str))
            if magnitude <= 0:
                raise ValueError("Lookback magnitude must be positive")
            base = LOOKBACK_UNITS[unit]
            if unit == "m":
                return timedelta(days=30 * magnitude)
            if unit == "y":
                return timedelta(days=365 * magnitude)
            return base * magnitude
    raise ValueError(f"Unsupported lookback format '{value}'")


__all__ = ["BinanceDataService", "DatasetInfo", "BinanceDataError"]
