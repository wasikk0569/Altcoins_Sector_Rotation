# Crypto Sector Rotation — data collection

This repository contains the first, deliberately narrow component of a crypto-sector
rotation research stack: a provenance-preserving collector for Binance **Spot USDT**
one-hour candles. It does not filter assets, create clusters, train models, or trade.

## Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Commands

```powershell
# List every USDT symbol represented in Binance's historical archive. It writes
# the archive-observed symbol inventory, including archive-only inactive symbols.
crypto-rotation-data inventory --data-dir data

# Download all available 1-hour archive files from 1 January 2021 to now.
# This is the initial full data build and can take considerable time and disk space.
crypto-rotation-data backfill --data-dir data --from 2021-01-01

# Incrementally collect new archive files, snapshot current exchange metadata,
# and fill only the most recently closed hours that have not reached the archive yet.
crypto-rotation-data update --data-dir data

# Check every stored monthly Parquet file for malformed candles, duplicate times,
# and missing-hour warnings. It never modifies or fills market data.
crypto-rotation-data validate --data-dir data

# Write a research metadata table with observed archive coverage and only verified
# listing/delisting events; archive first/last candles are not treated as event dates.
crypto-rotation-data export-metadata --data-dir data
```

The default data root is `data/`; it is intentionally ignored by Git. Parsed candles
are stored at `market/binance/spot/klines_1h/symbol=<SYMBOL>/year=<YYYY>/month=<MM>/data.parquet`.
Compressed source files, checksums, an SQLite ingestion manifest, raw exchange-info
snapshots, and validation reports live beside the dataset.

## Bias and provenance rules

- The universe is discovered from the public archive, not only the current exchange
  API, so inactive/delisted archive symbols are retained.
- `first_archive_candle` and `last_archive_candle` describe observed coverage only.
  They are never labelled listing/delisting dates.
- Current `exchangeInfo` snapshots are useful current metadata, but must not be used
  as historical eligibility in a future backtest.
- Verified listing/delisting events can be loaded from a reviewed CSV ledger with
  `import-events`; the event must carry an official source URL and verification time.
- Gaps are reported, never forward-filled or synthesized.

Binance documents the public archive format and its change to microsecond Spot
timestamps beginning in 2025 at https://github.com/binance/binance-public-data.
