"""Non-destructive quality checks for persisted candle partitions."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyarrow.parquet as pq

from .ingest import FIELDS, HOUR


def _iso(value: object) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def validate_partition(path: Path) -> dict:
    rows = pq.ParquetFile(path).read().to_pylist()
    issues: list[dict] = []
    if not rows:
        return {"path": str(path), "rows": 0, "errors": [{"kind": "empty_partition"}], "warnings": []}
    missing_columns = set(FIELDS) - set(rows[0])
    if missing_columns:
        issues.append({"kind": "schema", "message": f"missing columns: {sorted(missing_columns)}"})
        return {"path": str(path), "rows": len(rows), "errors": issues, "warnings": []}

    rows.sort(key=lambda row: row["open_time"])
    seen: set[datetime] = set()
    gap_count = 0
    gap_samples: list[str] = []
    previous: datetime | None = None
    for row in rows:
        open_time = row["open_time"]
        close_time = row["close_time"]
        if open_time.tzinfo is None or open_time.utcoffset() != timedelta(0):
            issues.append({"kind": "timestamp_timezone", "at": _iso(open_time)})
        if open_time.minute or open_time.second or open_time.microsecond:
            issues.append({"kind": "non_hourly_open", "at": _iso(open_time)})
        if open_time in seen:
            issues.append({"kind": "duplicate_open_time", "at": _iso(open_time)})
        seen.add(open_time)
        if close_time < open_time or close_time > open_time + HOUR:
            issues.append({"kind": "invalid_close_time", "at": _iso(open_time)})
        open_, high, low, close = (row[field] for field in ("open", "high", "low", "close"))
        if min(open_, high, low, close) <= 0 or low > min(open_, close) or high < max(open_, close):
            issues.append({"kind": "invalid_ohlc", "at": _iso(open_time)})
        for field in ("volume", "quote_volume", "taker_buy_base_volume", "taker_buy_quote_volume"):
            if row[field] < 0:
                issues.append({"kind": "negative_volume", "field": field, "at": _iso(open_time)})
        if row["trade_count"] < 0:
            issues.append({"kind": "negative_trade_count", "at": _iso(open_time)})
        if row["taker_buy_base_volume"] > row["volume"] + 1e-12:
            issues.append({"kind": "taker_base_exceeds_volume", "at": _iso(open_time)})
        if row["taker_buy_quote_volume"] > row["quote_volume"] + 1e-8:
            issues.append({"kind": "taker_quote_exceeds_volume", "at": _iso(open_time)})
        if previous is not None and open_time > previous + HOUR:
            cursor = previous + HOUR
            while cursor < open_time:
                gap_count += 1
                if len(gap_samples) < 20:
                    gap_samples.append(cursor.isoformat())
                cursor += HOUR
        previous = open_time
    return {
        "path": str(path),
        "rows": len(rows),
        "errors": issues,
        # A gap is evidence requiring review, not proof of a bad candle or an outage.
        "warnings": ([{"kind": "missing_hourly_candles", "count": gap_count, "samples": gap_samples}]
                     if gap_count else []),
    }


def validate_data_lake(data_dir: Path) -> tuple[dict, Path]:
    root = data_dir / "market" / "binance" / "spot" / "klines_1h"
    reports = [validate_partition(path) for path in sorted(root.glob("**/data.parquet"))]
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "partitions": len(reports),
        "rows": sum(report["rows"] for report in reports),
        "error_count": sum(len(report["errors"]) for report in reports),
        "warning_count": sum(len(report["warnings"]) for report in reports),
        "reports": reports,
    }
    output = data_dir / "reports" / f"validation-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary, output
