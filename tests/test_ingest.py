from __future__ import annotations

from datetime import UTC, datetime

import pyarrow.parquet as pq
import pytest

from crypto_rotation_data.ingest import DataLake, _row_from_values, normalize_timestamp


def candle(open_time: int, close_time: int, close: str = "101") -> list[str]:
    return [
        str(open_time), "100", "102", "99", close, "10", str(close_time), "1005", "4", "6", "603", "0"
    ]


def test_normalizes_milliseconds_and_microseconds_equally() -> None:
    millis = normalize_timestamp(1_735_689_600_000)
    micros = normalize_timestamp(1_735_689_600_000_000)
    assert millis == micros == datetime(2025, 1, 1, tzinfo=UTC)


def test_merge_is_idempotent_and_writes_partition(tmp_path) -> None:
    lake = DataLake(tmp_path)
    values = candle(1_704_067_200_000, 1_704_070_799_999)
    row = _row_from_values(values, "TESTUSDT", "test://source", "test-key", datetime.now(UTC))
    assert lake.merge_rows([row]) == 1
    assert lake.merge_rows([row]) == 0
    path = lake.partition_path("TESTUSDT", 2024, 1)
    persisted = pq.ParquetFile(path).read().to_pylist()
    assert len(persisted) == 1
    assert persisted[0]["symbol"] == "TESTUSDT"


def test_conflicting_duplicate_is_quarantined(tmp_path) -> None:
    lake = DataLake(tmp_path)
    timestamp = 1_704_067_200_000
    original = _row_from_values(candle(timestamp, timestamp + 3_599_999), "TESTUSDT", "a", "a", datetime.now(UTC))
    changed = _row_from_values(candle(timestamp, timestamp + 3_599_999, "103"), "TESTUSDT", "b", "b", datetime.now(UTC))
    lake.merge_rows([original])
    with pytest.raises(ValueError, match="Conflicting candle"):
        lake.merge_rows([changed])
    assert list((tmp_path / "quarantine").glob("*.jsonl"))
