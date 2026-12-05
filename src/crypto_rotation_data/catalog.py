"""SQLite state and provenance catalogue for a local data lake."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


class Catalog:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "state" / "catalog.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS source_objects (
                    object_key TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    period_start TEXT,
                    period_end TEXT,
                    expected_sha256 TEXT,
                    actual_sha256 TEXT,
                    status TEXT NOT NULL,
                    rows_ingested INTEGER,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error TEXT,
                    discovered_at TEXT NOT NULL,
                    ingested_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_source_symbol_period
                    ON source_objects(symbol, period_start);
                CREATE TABLE IF NOT EXISTS partitions (
                    symbol TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    path TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    min_open_time TEXT NOT NULL,
                    max_open_time TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    written_at TEXT NOT NULL,
                    PRIMARY KEY(symbol, year, month)
                );
                CREATE TABLE IF NOT EXISTS symbol_events (
                    symbol TEXT NOT NULL,
                    event_type TEXT NOT NULL CHECK(event_type IN ('listing', 'delisting')),
                    effective_at TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    verified_at TEXT NOT NULL,
                    note TEXT,
                    PRIMARY KEY(symbol, event_type, effective_at, source_url)
                );
                CREATE TABLE IF NOT EXISTS current_symbols (
                    observed_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    status TEXT,
                    base_asset TEXT,
                    quote_asset TEXT,
                    raw_json TEXT NOT NULL,
                    PRIMARY KEY(observed_at, symbol)
                );
                """
            )

    def upsert_source(
        self,
        *,
        object_key: str,
        url: str,
        symbol: str,
        source_kind: str,
        period_start: str | None,
        period_end: str | None,
        status: str = "discovered",
    ) -> None:
        now = datetime.now().astimezone().isoformat()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO source_objects
                    (object_key, url, symbol, source_kind, period_start, period_end, status, discovered_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(object_key) DO UPDATE SET
                    url=excluded.url, symbol=excluded.symbol, source_kind=excluded.source_kind,
                    period_start=excluded.period_start, period_end=excluded.period_end
                """,
                (object_key, url, symbol, source_kind, period_start, period_end, status, now),
            )

    def source_status(self, object_key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT status FROM source_objects WHERE object_key = ?", (object_key,)
            ).fetchone()
        return None if row is None else str(row["status"])

    def mark_source(
        self,
        object_key: str,
        status: str,
        *,
        actual_sha256: str | None = None,
        expected_sha256: str | None = None,
        rows_ingested: int | None = None,
        error: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE source_objects SET status=?, actual_sha256=COALESCE(?, actual_sha256),
                    expected_sha256=COALESCE(?, expected_sha256),
                    rows_ingested=COALESCE(?, rows_ingested), error=?, attempts=attempts + 1,
                    ingested_at=CASE WHEN ? = 'ingested' THEN ? ELSE ingested_at END
                WHERE object_key=?
                """,
                (
                    status,
                    actual_sha256,
                    expected_sha256,
                    rows_ingested,
                    error,
                    status,
                    datetime.now().astimezone().isoformat(),
                    object_key,
                ),
            )

    def record_partition(
        self,
        symbol: str,
        year: int,
        month: int,
        path: Path,
        row_count: int,
        min_open_time: str,
        max_open_time: str,
        content_sha256: str,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO partitions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, year, month) DO UPDATE SET
                    path=excluded.path, row_count=excluded.row_count,
                    min_open_time=excluded.min_open_time, max_open_time=excluded.max_open_time,
                    content_sha256=excluded.content_sha256, written_at=excluded.written_at
                """,
                (
                    symbol,
                    year,
                    month,
                    str(path),
                    row_count,
                    min_open_time,
                    max_open_time,
                    content_sha256,
                    datetime.now().astimezone().isoformat(),
                ),
            )

    def all_partitions(self) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(
                "SELECT * FROM partitions ORDER BY symbol, year, month"
            ).fetchall()

    def refresh_symbol_metadata(self, output_path: Path) -> None:
        """Export conservative coverage metadata without inventing event dates."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        with self.connect() as conn:
            rows = conn.execute(
                """
                WITH candle_coverage AS (
                    SELECT symbol, MIN(min_open_time) AS first_archive_candle,
                        MAX(max_open_time) AS last_archive_candle
                    FROM partitions GROUP BY symbol
                ), ranked_archive_objects AS (
                    SELECT symbol, object_key,
                        ROW_NUMBER() OVER (
                            PARTITION BY symbol ORDER BY period_start ASC, object_key ASC
                        ) AS first_rank,
                        ROW_NUMBER() OVER (
                            PARTITION BY symbol ORDER BY period_end DESC, object_key DESC
                        ) AS last_rank
                    FROM source_objects
                    WHERE source_kind IN ('archive_monthly', 'archive_daily')
                        AND status = 'ingested'
                ), object_coverage AS (
                    SELECT symbol,
                        MAX(CASE WHEN first_rank = 1 THEN object_key END) AS first_archive_object,
                        MAX(CASE WHEN last_rank = 1 THEN object_key END) AS last_archive_object
                    FROM ranked_archive_objects
                    GROUP BY symbol
                ), events AS (
                    SELECT symbol,
                        MAX(CASE WHEN event_type='listing' THEN effective_at END) AS verified_listing_at,
                        MAX(CASE WHEN event_type='delisting' THEN effective_at END) AS verified_delisting_at
                    FROM symbol_events GROUP BY symbol
                )
                SELECT c.symbol, c.first_archive_candle, c.last_archive_candle,
                    o.first_archive_object, o.last_archive_object,
                    e.verified_listing_at, e.verified_delisting_at
                FROM candle_coverage c
                LEFT JOIN object_coverage o USING(symbol)
                LEFT JOIN events e USING(symbol)
                ORDER BY c.symbol
                """
            ).fetchall()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pylist([dict(row) for row in rows])
        pq.write_table(table, output_path, compression="zstd")

    def import_events(self, csv_rows: list[dict[str, str]]) -> int:
        required = {"symbol", "event_type", "effective_at", "source_url", "verified_at"}
        if not csv_rows or not required.issubset(csv_rows[0]):
            raise ValueError(f"Event CSV must contain: {', '.join(sorted(required))}")
        count = 0
        with self.connect() as conn:
            for row in csv_rows:
                if row["event_type"] not in {"listing", "delisting"} or not row["source_url"]:
                    raise ValueError(f"Invalid reviewed event: {row}")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO symbol_events VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["symbol"].upper(),
                        row["event_type"],
                        row["effective_at"],
                        row["source_url"],
                        row["verified_at"],
                        row.get("note"),
                    ),
                )
                count += 1
        return count
