from __future__ import annotations

from datetime import UTC, datetime

import pyarrow as pa
import pyarrow.parquet as pq

from crypto_rotation_data.ingest import SCHEMA, _row_from_values
from crypto_rotation_data.validation import validate_partition


def test_validator_reports_gap_without_marking_it_as_error(tmp_path) -> None:
    base = 1_704_067_200_000
    first = _row_from_values(
        [str(base), "10", "11", "9", "10", "1", str(base + 3_599_999), "10", "1", "0.5", "5"],
        "TESTUSDT", "x", "x", datetime.now(UTC),
    )
    later = _row_from_values(
        [str(base + 7_200_000), "10", "11", "9", "10", "1", str(base + 10_799_999), "10", "1", "0.5", "5"],
        "TESTUSDT", "x", "x", datetime.now(UTC),
    )
    path = tmp_path / "data.parquet"
    pq.write_table(pa.Table.from_pylist([first, later], schema=SCHEMA), path)
    result = validate_partition(path)
    assert not result["errors"]
    assert result["warnings"][0]["kind"] == "missing_hourly_candles"
    assert result["warnings"][0]["count"] == 1
