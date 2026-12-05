"""Command-line interface for archive-first collection."""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .archive import BinanceClient
from .ingest import DataLake, closed_hour, objects_for_backfill
from .validation import validate_data_lake


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use ISO date YYYY-MM-DD") from error


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="crypto-rotation-data")
    root.add_argument("--data-dir", type=Path, default=Path("data"))
    commands = root.add_subparsers(dest="command", required=True)
    subcommands: list[argparse.ArgumentParser] = []
    inventory = commands.add_parser("inventory", help="Discover archive symbols without downloading candles")
    subcommands.append(inventory)
    backfill = commands.add_parser("backfill", help="Download public archive candles")
    subcommands.append(backfill)
    backfill.add_argument("--from", dest="start", type=parse_date, default=date(2021, 1, 1))
    backfill.add_argument("--to", dest="end", type=parse_date, default=None)
    update = commands.add_parser("update", help="Refresh current metadata and latest closed candles")
    subcommands.append(update)
    update.add_argument("--from", dest="start", type=parse_date, default=date(2021, 1, 1))
    validate = commands.add_parser("validate", help="Validate existing Parquet partitions")
    subcommands.append(validate)
    export_metadata = commands.add_parser(
        "export-metadata", help="Export conservative coverage metadata"
    )
    subcommands.append(export_metadata)
    events = commands.add_parser("import-events", help="Import reviewed official listing/delisting events")
    subcommands.append(events)
    events.add_argument("csv_path", type=Path)
    # Permit the intuitive `command --data-dir path` form while retaining the
    # conventional `--data-dir path command` form.
    for subcommand in subcommands:
        subcommand.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS)
    return root


def _write_inventory(data_dir: Path, symbols: list[str]) -> Path:
    output = data_dir / "metadata" / "archive_symbol_inventory.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["symbol", "discovered_at", "source"])
        writer.writeheader()
        seen_at = datetime.now(UTC).isoformat()
        writer.writerows({"symbol": symbol, "discovered_at": seen_at, "source": "binance_archive"} for symbol in symbols)
    return output


def run_inventory(data_dir: Path, client: BinanceClient) -> int:
    symbols = client.discover_symbols()
    output = _write_inventory(data_dir, symbols)
    print(f"Discovered {len(symbols)} archive USDT symbols: {output}")
    return 0


def run_backfill(data_dir: Path, client: BinanceClient, start: date, end: date) -> int:
    if end < start:
        raise ValueError("--to must be on or after --from")
    lake = DataLake(data_dir)
    symbols = client.discover_symbols()
    _write_inventory(data_dir, symbols)
    object_count = row_count = 0
    for obj in objects_for_backfill(client, symbols, start, end):
        object_count += 1
        row_count += lake.ingest_archive_object(client, obj)
        if object_count % 100 == 0:
            print(f"Processed {object_count} source objects; added {row_count} unique candles")
    metadata = lake.export_metadata()
    print(f"Processed {object_count} archive objects; added {row_count} candles; metadata: {metadata}")
    return 0


def run_update(data_dir: Path, client: BinanceClient, start: date) -> int:
    lake = DataLake(data_dir)
    # A short archive refresh captures newly published daily/monthly files before API fallback.
    archive_end = (datetime.now(UTC) - timedelta(days=1)).date()
    run_backfill(data_dir, client, start, archive_end)
    active_symbols = lake.snapshot_exchange_info(client.exchange_info())
    last_closed = closed_hour()
    added = 0
    for index, symbol in enumerate(active_symbols, start=1):
        previous = lake.latest_open_time(symbol)
        api_start = max(
            datetime.combine(start, datetime.min.time(), tzinfo=UTC),
            (previous + timedelta(hours=1)) if previous else datetime.combine(start, datetime.min.time(), tzinfo=UTC),
        )
        if api_start <= last_closed:
            values = client.klines(symbol, api_start, last_closed)
            added += lake.ingest_api_rows(symbol, values, f"{api_start:%Y%m%d}-{last_closed:%Y%m%d}")
        if index % 100 == 0:
            print(f"Updated {index}/{len(active_symbols)} active symbols; added {added} candles")
    metadata = lake.export_metadata()
    print(f"Updated {len(active_symbols)} active symbols; added {added} API candles; metadata: {metadata}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "validate":
        summary, output = validate_data_lake(args.data_dir)
        print(f"Validation report: {output} ({summary['error_count']} errors, {summary['warning_count']} warnings)")
        return 2 if summary["error_count"] else 0
    lake = DataLake(args.data_dir)
    if args.command == "export-metadata":
        print(lake.export_metadata())
        return 0
    if args.command == "import-events":
        count = lake.import_events(args.csv_path)
        print(f"Imported {count} reviewed events; metadata: {lake.export_metadata()}")
        return 0
    client = BinanceClient()
    try:
        if args.command == "inventory":
            return run_inventory(args.data_dir, client)
        if args.command == "backfill":
            return run_backfill(args.data_dir, client, args.start, args.end or date.today())
        if args.command == "update":
            return run_update(args.data_dir, client, args.start)
        raise AssertionError(f"Unhandled command {args.command}")
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
