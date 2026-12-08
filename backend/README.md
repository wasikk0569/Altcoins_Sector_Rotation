# VECTOR local analytical API

Run all commands from the repository root. No data downloads or research recalculations are performed by the application.

## Windows development

Terminal 1:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. API documentation: http://127.0.0.1:8000/docs. OpenAPI: http://127.0.0.1:8000/openapi.json. Stop each process with Ctrl+C. Both services bind to loopback; no authentication or cloud services are involved. Vite proxies `/api` to FastAPI.

Optional override before launching the backend:

```powershell
$env:VECTOR_DATA_ROOT = 'E:\Quant Finance\Crypto Sector Rotation\data\processed'
```

## Verification

```powershell
python -m pytest backend/tests tests -q
cd frontend
npm run build
```

The API tests use the actual processed exports read-only and skip if they are absent. They check exact-source values, UTC serialization, Monday boundaries, missing observations, expired snapshots, truncation of historical lifetimes, and matrix ordering. Frontend build includes strict TypeScript checking.

## Resources

| Resource | Purpose | Parameters |
|---|---|---|
| `/api/health` | Service and data-root status | — |
| `/api/metadata` | Observation calendar, snapshots, saved config, dataset availability | — |
| `/api/market` | Exact observation, bounded market history, weekly raw-return structure | `at`, `days` |
| `/api/sectors` | Current weekly sectors, pairs, transitions, historical stability, truncated observed lifetimes | `at`, `days` |
| `/api/sectors/{persistent_id}` | Members, factor exposures, identity history, membership audit | `at` |
| `/api/correlations` | Saved matrix, ordered by sector then asset | `at`, `kind=raw|residual` |
| `/api/performance` | Leaderboard, heatmap rows, selected histories and breadth | `at`, `days`, `horizon`, `metric`, `methodology`, `ids` |

`at` requires an ISO timestamp with UTC offset. `days` is 1–366. Horizons: `1d,3d,7d,14d,30d,90d`. Measures: `sector,rs_alt,rs_btc,residual,excess_alt,excess_btc`. Methodology: `basket` or `dynamic`. `ids` accepts up to 12 comma-separated persistent IDs. SQL values are parameterized; paths, measures and identifiers come from a server-side allowlist. An isolated DuckDB connection serves each query in UTC. No database server or shared mutable connection is used. TanStack Query caches client reads for 60 seconds; Refresh invalidates all selections. Each response contains `observed_at`, `snapshot`, `data` and `warnings`.

## Dataset dependencies and lineage

| Export | Producer / evidence |
|---|---|
| `analytics/market_history.parquet`, `market_structure.parquet` | `ModuleA.ipynb`; raw eligible ALT/BTC returns and weekly raw-return structure |
| `analytics/sector_structure_history.parquet`, `asset_structure_history.parquet`, `cluster_pair_history.parquet`, `cluster_snapshot_history.parquet`, both transition histories | `behavioral_sectors.ipynb` |
| `clustering/cluster_stability.parquet`, `correlations/as_of=*/ols_lw.parquet`, `raw_pearson.parquet`, memberships and identity history | `cluster_analysis.ipynb` rolling experiment/export |
| `analytics/sector_history.parquet`, `sector_basket_history.parquet` | `sector_performance.ipynb`; distinct dynamic/basket boundary conventions |
| `config.json` | Saved model settings: OLS, Ledoit–Wolf, average linkage, 90-day window, Monday snapshots |

The separate `btc_eth_neutralized/` experiment is never queried. The notebooks show the selected OLS experiment uses BTC and asset-specific leave-one-out ALT factors; the saved config alone does not identify those factor constituents. The API exposes a hash of the current config but the existing exports contain no immutable run ID or parent hashes. Consequently exact per-file lineage cannot be proven. A future research export should add an immutable manifest binding factor names, notebook version, config, timestamp conventions and source hashes. Existing results have not been overwritten or retroactively relabelled.

## Quantitative behavior and limits

Verified local export inventory: 2,184 market observations (2025-01-06 04:00 UTC through 2026-01-05 00:00 UTC), 52 weekly snapshots, 435 sector structure rows, 4,424 member structure rows, and 18,270 rows in each performance methodology. Counts are read dynamically by the app; these figures document the implementation verification only.

- Exported `market_history.open_time` is already availability/closing time despite its name. Sector `timestamp` also represents availability. No second 4h shift is applied.
- Dynamic observations use `(as_of, as_of + 7 days]`. Basket observations use `[as_of, as_of + 7 days)`. On Monday midnight a closing dynamic return can use the prior week's membership while the explorer shows the new snapshot. The table displays each return's actual membership snapshot.
- The final market observation can occur exactly when the last snapshot expires. The explorer then reports unavailable constituents; select the preceding 4h observation to inspect the last valid weekly snapshot. It never silently carries expired memberships forward.
- Full-lifetime summary statistics are not exposed as historical knowledge. Observed lifetimes are recomputed from structure rows at or before the selection, with active/initial-window censoring explained in the UI.
- Missing values are null, never zero or forward-filled. Missing observations cannot be used to calculate a synthetic index. Common-interval index comparison uses the latest contiguous overlap with finite values for every selected identity, rebased to 100.
- Retrospective baskets use selected-time constituents. They are never spliced into dynamic indices. Historical basket rankings reflect the basket known at each historical observation.
- Residual basket performance includes fitted in-sample residuals through its snapshot and frozen-model residuals afterwards. It is a diagnostic, not realized tradable alpha.
- Benchmark warm-up is absent before the first exported market observation; early basket ALT/BTC comparisons remain N/A even if absolute basket return exists. Correcting that requires extending benchmark export history in research, not substituting values in the app.
- Correlation heatmaps display coefficients. The sector heatmap displays block-average asset pair correlations, not sector portfolio correlations; diagonal excludes self-pairs.
- Data freshness uses analytical export coverage, never raw-data modification time. Refresh reloads files; notebook exports must be rerun to advance analytical dates.
- Current datasets contain all three modules. Missing supplementary datasets display an unavailable state with an export hint. Missing core calendar/structure prevents historical selection and shows an explicit error.
- Production build currently includes the ECharts bundle (~450 KB gzip), appropriate for local use; no remote fonts, chart servers or CDN are needed.

Application files are separate from ingestion and notebooks. Research datasets are opened read-only. Prediction, strategy optimization, automated execution and future modules D–F are not implemented.
