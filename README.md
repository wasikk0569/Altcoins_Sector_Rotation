# VECTOR — Alt Coins Behavioral Cluster Analysis

<img width="1870" height="872" alt="Screenshot 2026-12-08 061854" src="https://github.com/user-attachments/assets/8fce0ab0-5e4e-4cb2-94b1-462fea09ef27" />
<img width="1871" height="835" alt="Screenshot 2026-12-08 062328" src="https://github.com/user-attachments/assets/4d7e9e90-b18f-4716-ab4c-38891fd44d0d" />
<img width="1880" height="837" alt="Screenshot 2026-12-08 062355" src="https://github.com/user-attachments/assets/94e334f8-8194-41b2-8536-6091d8cbe7c5" />


VECTOR is a personal quantitative research project for exploring how the cryptocurrency market behaves, how groups of assets move together, and how market leadership changes over time.

## Why I started this project

I wanted to explore whether meaningful cryptocurrency sectors could be discovered directly from market data instead of relying on predefined categories such as DeFi, Layer 1, AI or meme coins. Assets with very different narratives can behave similarly, and those relationships are not necessarily constant over time.

The original idea was to predict sector rotation and future relative outperformance. As the research progressed, I decided to take a step back and focus on understanding the market first. Before building predictive models, I want to gain more experience in systematic trading, alpha research and backtesting, and develop a better understanding of what is actually worth predicting.

For now, the goal is to build a market intelligence tool that I can use for my own research, manual trading analysis and the development of new trading hypotheses.

## How it works

The project uses historical 1-hour Binance Spot market data for USDT pairs, including OHLCV, quote volume, trade count and taker-buy volume.

The analytical pipeline:

1. Constructs a dynamic asset universe using liquidity, trading history and data-quality filters.
2. Aggregates market data into 4-hour returns and estimates market factor exposures over rolling 90-day windows.
3. Removes broad market effects using factor regression. The current research baseline uses OLS with Bitcoin and a leave-one-out altcoin market factor.
4. Estimates residual return correlations using Ledoit–Wolf shrinkage and groups assets through hierarchical clustering with average linkage. The number of clusters is selected dynamically using silhouette scores and membership constraints.
5. Matches clusters across weekly snapshots using Jaccard similarity and the Hungarian algorithm, allowing behavioral sectors to retain persistent IDs as their memberships evolve.
6. Builds market and sector analytics on top of these clusters, with performance observations updated at a 4-hour frequency.

Cluster memberships are determined using information available at the time of each snapshot. Future observations are kept separate for evaluating whether the discovered relationships persist.

## Current features

| Module | Analytics | Status |
| --- | --- | --- |
| A — Market Overview | BTC and altcoin benchmarks, market breadth, volatility, dispersion, market correlations, PCA, volume and taker-buy imbalance | Implemented in notebooks |
| B — Behavioral Sector Explorer | Cluster memberships, persistent IDs, internal coherence, factor exposures, membership transitions and stability | Implemented in notebooks |
| C — Sector Performance & Relative Strength | Equal-weight sector indices, multi-horizon returns, benchmark-relative performance, residual performance and sector rankings | Notebook implementation prepared; validation pending |
| D — Sector Rotation | Relative strength momentum, leadership transitions, rotation maps and trading activity | Planned |
| E — Participation & Risk | Sector breadth, drawdowns, return dispersion and concentration | Planned |
| F — Asset Analytics | Within-sector performance, individual leaders and laggards, and peer-relative anomalies | Planned |

## VECTOR market intelligence application

The local React/FastAPI application brings together Market Overview, Behavioral Sector Explorer and Relative Performance using existing notebook exports. See the [application documentation](backend/README.md) for setup instructions, API contracts, dataset lineage and limitations.

The application does not modify research datasets or run prediction or trading models. The research notebooks remain the source of the quantitative methodology.

### Two ways of looking at sector performance

The project distinguishes between **dynamic sector indices**, which use memberships known at each historical date, and **current-basket performance**, which looks back at the recent returns of the members known at a selected snapshot. The latter is particularly useful for evaluating newly formed sectors that do not yet have a long index history.

These are separate analytical views, not interchangeable return series.

## Repository structure

```text
data/
├── market/                 # Raw Binance Spot market data
├── metadata/
├── processed/
│   ├── analytics/          # Market and sector analytical outputs
│   ├── clustering/         # Memberships, identities and correlations
│   ├── factors/            # Factor estimates and residual returns
│   └── market/             # Processed market data
├── reports/
├── sources/
└── state/
src/
└── crypto_rotation_data/   # Data collection and processing package
tests/
backend/                    # FastAPI application and setup documentation
```

This is a simplified view of the repository. Research experiments and application code are kept separate from the raw market data.

## Data collection — Binance Spot

The project started with a deliberately narrow data collection component: a provenance-preserving collector for Binance **Spot USDT** one-hour candles. The collector itself does not filter assets, create clusters, train models or trade. Those responsibilities belong to separate research or future application layers.

### Install

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

### Commands

```powershell
# List every USDT symbol represented in Binance's historical archive, including
# archive-only inactive symbols, and write the observed symbol inventory.
crypto-rotation-data inventory --data-dir data

# Download all available 1-hour archive files from 1 January 2021 to now.
# The initial full build can take considerable time and disk space.
crypto-rotation-data backfill --data-dir data --from 2021-01-01

# Collect new archive files, snapshot current exchange metadata and fill only
# recently closed hours that have not yet reached the archive.
crypto-rotation-data update --data-dir data

# Check stored monthly Parquet files for malformed candles, duplicate times
# and missing-hour warnings. This never modifies or fills market data.
crypto-rotation-data validate --data-dir data

# Export observed archive coverage and only verified listing/delisting events.
# First and last archive candles are not treated as event dates.
crypto-rotation-data export-metadata --data-dir data
```

The default data root is `data/`, which is intentionally ignored by Git. Parsed candles are stored at:

```text
data/market/binance/spot/klines_1h/symbol=<SYMBOL>/year=<YYYY>/month=<MM>/data.parquet
```

Compressed source files, checksums, an SQLite ingestion manifest, raw exchange-info snapshots and validation reports are stored alongside the dataset.

### Bias and provenance rules

- The symbol inventory is discovered from the public archive, not only the current exchange API, so inactive and delisted archive symbols are retained.
- `first_archive_candle` and `last_archive_candle` describe observed coverage only. They are never labelled as listing or delisting dates.
- Current `exchangeInfo` snapshots are useful current metadata, but must not be used as historical eligibility in a future backtest.
- Verified listing/delisting events can be loaded from a reviewed CSV ledger using `import-events`. Each event must carry an official source URL and verification time.
- Gaps are reported, never forward-filled or synthesized.

Binance documents the public archive format and its change to microsecond Spot timestamps beginning in 2025 in the [Binance public data repository](https://github.com/binance/binance-public-data).

## Working with the project

The research workflow is built around Python, Jupyter, NumPy, pandas, SciPy, scikit-learn and Parquet. Run the data preparation and clustering notebooks first, followed by persistent identity tracking and the analytical notebooks for Modules A, B and C. Intermediate results are saved under `data/processed/` so that downstream modules can reuse them without repeating the full research pipeline.

When changing the universe filters, factor model or clustering configuration, regenerate dependent analytical outputs to avoid mixing incompatible experiments.

## Roadmap

**Version 1 — Market intelligence:** Finish the remaining descriptive analytics, validate the underlying calculations and extend the dashboard as new modules become available.

**Version 2 — Predictive sector rotation:** Revisit sector outperformance prediction, machine learning and systematic trading strategies after further research into alpha and strategy development.

Version 1 is intended to be useful on its own, regardless of whether the predictive system is ever built.

## Limitations

Behavioral clusters are statistical groups, not permanent economic sectors. Their memberships can change, and some identities survive for only a short period. Positive in-sample cluster separation does not guarantee future coherence. Volume and taker-buy imbalance describe trading activity and pressure, not direct capital inflows. The sector indices are descriptive, theoretical equal-weight benchmarks rather than cost-adjusted trading strategies.

This is an ongoing personal research project, not a trading signal service or a claim of demonstrated profitability.
