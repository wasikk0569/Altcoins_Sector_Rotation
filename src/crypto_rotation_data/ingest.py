"""Parse Binance kline sources and maintain canonical Parquet partitions."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .archive import ArchiveObject, BinanceClient
from .catalog import Catalog

HOUR = timedelta(hours=1)
FIELDS = (
    "symbol",
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "taker_buy_base_volume",
    "taker_buy_quote_volume",
    "source_url",
    "source_object",
    "ingested_at",
)
SCHEMA = pa.schema(
    [
        pa.field("symbol", pa.string(), nullable=False),
        pa.field("open_time", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("close_time", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("open", pa.float64(), nullable=False),
        pa.field("high", pa.float64(), nullable=False),
        pa.field("low", pa.float64(), nullable=False),
        pa.field("close", pa.float64(), nullable=False),
        pa.field("volume", pa.float64(), nullable=False),
        pa.field("quote_volume", pa.float64(), nullable=False),
        pa.field("trade_count", pa.int64(), nullable=False),
        pa.field("taker_buy_base_volume", pa.float64(), nullable=False),
        pa.field("taker_buy_quote_volume", pa.float64(), nullable=False),
        pa.field("source_url", pa.string(), nullable=False),
        pa.field("source_object", pa.string(), nullable=False),
        pa.field("ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
    ]
)
MARKET_FIELDS = (
    "symbol",
    "open_time",
    "close_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "trade_count",
    "taker_buy_base_volume",
    "taker_buy_quote_volume",
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def closed_hour() -> datetime:
    now = utc_now().replace(minute=0, second=0, microsecond=0)
    return now - HOUR


def normalize_timestamp(value: str | float) -> datetime:
    """Normalize Binance epoch milliseconds or microseconds without a date assumption."""
    raw = int(value)
    divisor = 1_000_000 if abs(raw) >= 10_000_000_000_000 else 1_000
    return datetime.fromtimestamp(raw / divisor, tz=UTC)


def _row_from_values(
    values: list[str] | list,
    symbol: str,
    source_url: str,
    source_object: str,
    ingested_at: datetime,
) -> dict:
    if len(values) < 11:
        raise ValueError(f"Expected 11 kline values, received {len(values)}")
    return {
        "symbol": symbol,
        "open_time": normalize_timestamp(values[0]),
        "open": float(values[1]),
        "high": float(values[2]),
        "low": float(values[3]),
        "close": float(values[4]),
        "volume": float(values[5]),
        "close_time": normalize_timestamp(values[6]),
        "quote_volume": float(values[7]),
        "trade_count": int(values[8]),
        "taker_buy_base_volume": float(values[9]),
        "taker_buy_quote_volume": float(values[10]),
        "source_url": source_url,
        "source_object": source_object,
        "ingested_at": ingested_at,
    }


def read_archive_rows(path: Path, obj: ArchiveObject) -> list[dict]:
    ingested_at = utc_now()
    rows: list[dict] = []
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"Corrupt ZIP member {bad} in {path}")
        members = [member for member in archive.infolist() if not member.is_dir()]
        if len(members) != 1:
            raise ValueError(f"Expected one CSV member in {path}, found {len(members)}")
        with archive.open(members[0]) as raw:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8"))
            for values in reader:
                if not values:
                    continue
                # Some sources may include a header; never attempt to parse it as a candle.
                if values[0].lower().replace("_", " ") in {"open time", "opentime"}:
                    continue
                rows.append(_row_from_values(values, obj.symbol, obj.url, obj.key, ingested_at))
    return rows


class DataLake:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.catalog = Catalog(data_dir)

    def partition_path(self, symbol: str, year: int, month: int) -> Path:
        return (
            self.data_dir
            / "market"
            / "binance"
            / "spot"
            / "klines_1h"
            / f"symbol={symbol}"
            / f"year={year:04d}"
            / f"month={month:02d}"
            / "data.parquet"
        )

    def source_cache_path(self, obj: ArchiveObject) -> Path:
        return self.data_dir / "sources" / "binance" / "spot" / obj.key

    @staticmethod
    def _same_market_row(left: dict, right: dict) -> bool:
        return all(left[field] == right[field] for field in MARKET_FIELDS)

    def _read_partition_rows(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        # ParquetFile avoids automatic Hive partition discovery, which would otherwise
        # collide with the canonical in-file `symbol` column.
        return pq.ParquetFile(path).read().to_pylist()

    def _write_partition(self, symbol: str, year: int, month: int, rows: list[dict]) -> None:
        path = self.partition_path(symbol, year, month)
        path.parent.mkdir(parents=True, exist_ok=True)
        ordered = sorted(rows, key=lambda row: row["open_time"])
        table = pa.Table.from_pylist(ordered, schema=SCHEMA)
        temporary = path.with_suffix(".parquet.part")
        pq.write_table(table, temporary, compression="zstd", use_dictionary=["symbol", "source_object"])
        content_sha256 = hashlib.sha256(temporary.read_bytes()).hexdigest()
        temporary.replace(path)
        self.catalog.record_partition(
            symbol,
            year,
            month,
            path,
            len(ordered),
            ordered[0]["open_time"].isoformat(),
            ordered[-1]["open_time"].isoformat(),
            content_sha256,
        )

    def merge_rows(self, rows: Iterable[dict]) -> int:
        """Merge canonical rows; identical overlaps are harmless, conflicts stop ingestion."""
        groups: dict[tuple[str, int, int], list[dict]] = defaultdict(list)
        for row in rows:
            timestamp = row["open_time"]
            groups[(row["symbol"], timestamp.year, timestamp.month)].append(row)
        accepted = 0
        for (symbol, year, month), incoming in groups.items():
            path = self.partition_path(symbol, year, month)
            existing = self._read_partition_rows(path)
            by_time = {row["open_time"]: row for row in existing}
            for row in incoming:
                present = by_time.get(row["open_time"])
                if present is None:
                    by_time[row["open_time"]] = row
                    accepted += 1
                elif not self._same_market_row(present, row):
                    quarantine = self.data_dir / "quarantine" / f"{symbol}-{year:04d}-{month:02d}.jsonl"
                    quarantine.parent.mkdir(parents=True, exist_ok=True)
                    with quarantine.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps({"existing": _json_row(present), "incoming": _json_row(row)}) + "\n")
                    raise ValueError(
                        f"Conflicting candle for {symbol} at {row['open_time'].isoformat()}; quarantined"
                    )
            self._write_partition(symbol, year, month, list(by_time.values()))
        return accepted

    def ingest_archive_object(self, client: BinanceClient, obj: ArchiveObject) -> int:
        self.catalog.upsert_source(
            object_key=obj.key,
            url=obj.url,
            symbol=obj.symbol,
            source_kind=obj.kind,
            period_start=obj.period_start.isoformat(),
            period_end=obj.period_end.isoformat(),
        )
        if self.catalog.source_status(obj.key) == "ingested":
            return 0
        try:
            cache_path = self.source_cache_path(obj)
            if cache_path.exists():
                actual = hashlib.sha256(cache_path.read_bytes()).hexdigest()
                expected = None
            else:
                actual, expected = client.download(obj, cache_path)
            rows = read_archive_rows(cache_path, obj)
            count = self.merge_rows(rows)
            self.catalog.mark_source(
                obj.key,
                "ingested",
                actual_sha256=actual,
                expected_sha256=expected,
                rows_ingested=len(rows),
            )
            return count
        except Exception as error:
            self.catalog.mark_source(obj.key, "failed", error=f"{type(error).__name__}: {error}")
            raise

    def ingest_api_rows(self, symbol: str, values: list[list], period: str) -> int:
        if not values:
            return 0
        now = utc_now()
        object_key = f"api://spot/klines/{symbol}/1h/{period}"
        source_url = "https://api.binance.com/api/v3/klines"
        self.catalog.upsert_source(
            object_key=object_key,
            url=source_url,
            symbol=symbol,
            source_kind="api",
            period_start=normalize_timestamp(values[0][0]).isoformat(),
            period_end=normalize_timestamp(values[-1][0]).isoformat(),
        )
        try:
            rows = [_row_from_values(value, symbol, source_url, object_key, now) for value in values]
            count = self.merge_rows(rows)
            digest = hashlib.sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()
            self.catalog.mark_source(
                object_key, "ingested", actual_sha256=digest, rows_ingested=len(rows)
            )
            return count
        except Exception as error:
            self.catalog.mark_source(object_key, "failed", error=f"{type(error).__name__}: {error}")
            raise

    def snapshot_exchange_info(self, exchange_info: dict) -> list[str]:
        observed_at = utc_now()
        output = self.data_dir / "metadata" / "exchange_info" / f"{observed_at:%Y%m%dT%H%M%SZ}.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(exchange_info, indent=2, sort_keys=True), encoding="utf-8")
        active: list[str] = []
        with self.catalog.connect() as conn:
            for item in exchange_info.get("symbols", []):
                if item.get("quoteAsset") != "USDT":
                    continue
                symbol = str(item["symbol"])
                conn.execute(
                    "INSERT INTO current_symbols VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        observed_at.isoformat(),
                        symbol,
                        item.get("status"),
                        item.get("baseAsset"),
                        item.get("quoteAsset"),
                        json.dumps(item, separators=(",", ":")),
                    ),
                )
                if item.get("status") == "TRADING":
                    active.append(symbol)
        return sorted(active)

    def export_metadata(self) -> Path:
        output = self.data_dir / "metadata" / "symbol_coverage.parquet"
        self.catalog.refresh_symbol_metadata(output)
        return output

    def import_events(self, csv_path: Path) -> int:
        with csv_path.open(newline="", encoding="utf-8") as handle:
            return self.catalog.import_events(list(csv.DictReader(handle)))

    def latest_open_time(self, symbol: str) -> datetime | None:
        with self.catalog.connect() as conn:
            row = conn.execute(
                "SELECT MAX(max_open_time) AS max_time FROM partitions WHERE symbol=?", (symbol,)
            ).fetchone()
        return None if row is None or row["max_time"] is None else datetime.fromisoformat(row["max_time"])


def _json_row(row: dict) -> dict:
    return {key: value.isoformat() if isinstance(value, datetime) else value for key, value in row.items()}


def objects_for_backfill(
    client: BinanceClient, symbols: Iterable[str], start: date, end: date
) -> Iterable[ArchiveObject]:
    """Monthly files are canonical; daily files close the archive publication gap."""
    for symbol in symbols:
        monthly = client.archive_objects(symbol, start, end, "monthly")
        yield from monthly
        last_month_end = max((obj.period_end.date() for obj in monthly), default=start - timedelta(days=1))
        daily_start = max(start, last_month_end + timedelta(days=1))
        if daily_start <= end:
            yield from client.archive_objects(symbol, daily_start, end, "daily")
