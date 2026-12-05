from __future__ import annotations

from datetime import UTC, datetime

import pyarrow.parquet as pq

from crypto_rotation_data.catalog import Catalog


def test_metadata_orders_archive_objects_by_period_not_path_name(tmp_path) -> None:
    catalog = Catalog(tmp_path)
    catalog.upsert_source(
        object_key="data/spot/monthly/klines/TESTUSDT/1h/TESTUSDT-1h-2021-01.zip",
        url="https://example.test/monthly",
        symbol="TESTUSDT",
        source_kind="archive_monthly",
        period_start="2021-01-01T00:00:00+00:00",
        period_end="2021-01-31T23:59:59+00:00",
    )
    catalog.mark_source("data/spot/monthly/klines/TESTUSDT/1h/TESTUSDT-1h-2021-01.zip", "ingested")
    catalog.upsert_source(
        object_key="data/spot/daily/klines/TESTUSDT/1h/TESTUSDT-1h-2026-11-19.zip",
        url="https://example.test/daily",
        symbol="TESTUSDT",
        source_kind="archive_daily",
        period_start="2026-11-19T00:00:00+00:00",
        period_end="2026-11-19T23:59:59+00:00",
    )
    catalog.mark_source("data/spot/daily/klines/TESTUSDT/1h/TESTUSDT-1h-2026-11-19.zip", "ingested")
    catalog.record_partition(
        "TESTUSDT", 2021, 1, tmp_path / "one.parquet", 1,
        datetime(2021, 1, 1, tzinfo=UTC).isoformat(),
        datetime(2021, 1, 1, tzinfo=UTC).isoformat(), "one",
    )
    output = tmp_path / "coverage.parquet"
    catalog.refresh_symbol_metadata(output)
    row = pq.ParquetFile(output).read().to_pylist()[0]
    assert row["first_archive_object"].endswith("2021-01.zip")
    assert row["last_archive_object"].endswith("2026-11-19.zip")
