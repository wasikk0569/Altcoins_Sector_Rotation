import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Generic, Literal, TypeVar

import pandas as pd
import pyarrow.parquet as pq
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import repository as repo
from .schemas import DetailData, MarketData, MatrixData, PerformanceData, SectorData

app = FastAPI(
    title="VECTOR · Crypto Market Intelligence",
    version="1.0.0",
    description="Read-only analytical outputs. UTC availability timestamps; weekly structure and 4h performance.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


DataType = TypeVar("DataType")


class Result(BaseModel, Generic[DataType]):
    observed_at: datetime
    snapshot: datetime | None = None
    data: DataType
    warnings: list[str] = []


class Metadata(BaseModel):
    observations: list[datetime]
    snapshots: list[datetime]
    latest: datetime | None
    config: dict[str, Any]
    config_sha256: str | None
    datasets: list[dict[str, Any]]
    warnings: list[str]


def stamp(value: str | None):
    if value is None:
        frame = repo.query("market_history", columns="max(open_time) AS t")
        value = frame.iloc[0]["t"]
    try:
        t = pd.Timestamp(value)
        if pd.isna(t) or t.tzinfo is None:
            raise ValueError("UTC offset required")
        t = t.tz_convert("UTC")
        if t > pd.Timestamp.now(tz="UTC").floor("4h"):
            raise ValueError("Observation is not a closed interval")
        return t
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            422, "Use an available ISO timestamp with UTC offset, e.g. 2025-06-02T00:00:00Z."
        ) from exc


def snapshot(t):
    frame = repo.query("cluster_snapshot_history", "as_of <= ?", [t], columns="max(as_of) AS t")
    s = frame.iloc[0]["t"]
    if pd.isna(s) or t >= s + timedelta(days=7):
        return None
    return s


def bounded(t, days):
    return t - timedelta(days=days)


def optional(name, *args, warnings, **kwargs):
    try:
        return repo.records(repo.query(name, *args, **kwargs))
    except HTTPException as error:
        warnings.append(str(error.detail))
        return []


@app.get("/api/health")
def health():
    return {"status": "ok", "data_root": str(repo.ROOT), "read_only": True}


@app.get("/api/metadata", response_model=Metadata)
def metadata():
    config_path = repo.ROOT / "config.json"
    config = json.loads(config_path.read_text()) if config_path.exists() else {}
    observations = repo.query("market_history", columns="DISTINCT open_time", order="open_time")[
        "open_time"
    ].tolist()
    snapshots = repo.query("cluster_snapshot_history", columns="DISTINCT as_of", order="as_of")[
        "as_of"
    ].tolist()
    datasets = []
    for name, relative in repo.FILES.items():
        p = repo.ROOT / relative
        datasets.append(
            {
                "name": name,
                "available": p.exists(),
                "rows": pq.ParquetFile(p).metadata.num_rows if p.exists() else None,
            }
        )
    return Metadata(
        observations=observations,
        snapshots=snapshots,
        latest=max(observations) if observations else None,
        config=config,
        config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest()
        if config_path.exists()
        else None,
        datasets=datasets,
        warnings=[
            "Exports have no immutable run ID; lineage is supported by notebooks and saved config, not cryptographically bound per dataset.",
            "BTC/ETH-neutralized experiments are excluded. Exported availability timestamps are used without shifting.",
            "Early benchmark warm-up can be unavailable. Missing values remain N/A.",
        ],
    )


@app.get("/api/market", response_model=Result[MarketData])
def market(at: str | None = None, days: int = Query(90, ge=1, le=366)):
    t = stamp(at)
    s = snapshot(t)
    warnings = []
    latest = repo.query("market_history", "open_time = ?", [t])
    if latest.empty:
        raise HTTPException(
            404,
            "No market observation at this exact timestamp; choose an available 4h observation.",
        )
    history = repo.query(
        "market_history", "open_time BETWEEN ? AND ?", [bounded(t, days), t], order="open_time"
    )
    structure = optional(
        "market_structure",
        "as_of BETWEEN ? AND ?",
        [bounded(t, days), t],
        order="as_of",
        warnings=warnings,
    )
    if s is None:
        warnings.append("No unexpired weekly snapshot at this observation.")
    return Result(
        observed_at=t,
        snapshot=s,
        data={
            "current": repo.records(latest)[0],
            "history": repo.records(history),
            "structure": structure,
        },
        warnings=warnings,
    )


@app.get("/api/sectors", response_model=Result[SectorData])
def sectors(at: str | None = None, days: int = Query(366, ge=1, le=366)):
    t = stamp(at)
    s = snapshot(t)
    warnings = []
    data = {"sectors": [], "pairs": [], "summary": [], "transitions": [], "migrations": []}
    if s is not None:
        for key, name in [
            ("sectors", "sector_structure_history"),
            ("pairs", "cluster_pair_history"),
            ("summary", "cluster_snapshot_history"),
            ("transitions", "cluster_transition_history"),
            ("migrations", "asset_transition_history"),
        ]:
            data[key] = optional(name, "as_of = ?", [s], warnings=warnings)
    else:
        warnings.append(
            "Weekly snapshot expired or unavailable; current constituents are unavailable."
        )
    data["history"] = optional(
        "sector_structure_history",
        "as_of BETWEEN ? AND ?",
        [bounded(t, days), t],
        order="as_of, persistent_id",
        warnings=warnings,
    )
    data["stability"] = optional(
        "cluster_stability",
        "as_of BETWEEN ? AND ?",
        [bounded(t, days), t],
        order="as_of",
        warnings=warnings,
    )
    # Do not expose the full-lifetime summary at historical cutoffs.
    frame = repo.query(
        "sector_structure_history", "as_of <= ?", [t], columns="persistent_id, as_of"
    )
    data["lifetimes"] = repo.records(
        frame.groupby("persistent_id", as_index=False).agg(
            first_seen=("as_of", "min"),
            last_seen=("as_of", "max"),
            observed_weeks=("as_of", "count"),
        )
    )
    return Result(observed_at=t, snapshot=s, data=data, warnings=warnings)


@app.get("/api/sectors/{persistent_id}", response_model=Result[DetailData])
def sector_detail(persistent_id: str, at: str | None = None):
    t = stamp(at)
    s = snapshot(t)
    warnings = []
    history = repo.query(
        "sector_structure_history",
        "persistent_id = ? AND as_of <= ?",
        [persistent_id, t],
        order="as_of",
    )
    if history.empty:
        raise HTTPException(404, "Sector identity was not observed by this timestamp.")
    members = (
        optional(
            "asset_structure_history",
            "persistent_id = ? AND as_of = ?",
            [persistent_id, s],
            order="coherence_rank, symbol",
            warnings=warnings,
        )
        if s is not None
        else []
    )
    transitions = optional(
        "cluster_transition_history",
        "persistent_id = ? AND as_of <= ?",
        [persistent_id, t],
        order="as_of",
        warnings=warnings,
    )
    return Result(
        observed_at=t,
        snapshot=s,
        data={"history": repo.records(history), "members": members, "transitions": transitions},
        warnings=warnings,
    )


@app.get("/api/correlations", response_model=Result[MatrixData])
def correlations(at: str | None = None, kind: Literal["residual", "raw"] = "residual"):
    t = stamp(at)
    s = snapshot(t)
    if s is None:
        raise HTTPException(404, "No unexpired correlation snapshot.")
    filename = "ols_lw.parquet" if kind == "residual" else "raw_pearson.parquet"
    path = repo.ROOT / "clustering/correlations" / f"as_of={s.date()}" / filename
    if not path.exists():
        raise HTTPException(
            503, "Missing correlation export; regenerate cluster_analysis.ipynb outputs."
        )
    matrix = pd.read_parquet(path)
    members = repo.query("asset_structure_history", "as_of = ?", [s], order="persistent_id, symbol")
    labels = members["symbol"].tolist()
    matrix = matrix.reindex(index=labels, columns=labels)
    return Result(
        observed_at=t,
        snapshot=s,
        data={
            "labels": labels,
            "clusters": members["persistent_id"].tolist(),
            "values": json.loads(matrix.to_json(orient="values")),
            "kind": kind,
        },
    )


Horizon = Literal["1d", "3d", "7d", "14d", "30d", "90d"]
Metric = Literal["sector", "rs_alt", "rs_btc", "residual", "excess_alt", "excess_btc"]
Method = Literal["basket", "dynamic"]


@app.get("/api/performance", response_model=Result[PerformanceData])
def performance(
    at: str | None = None,
    horizon: Horizon = "7d",
    metric: Metric = "rs_alt",
    methodology: Method = "basket",
    ids: str = "",
    days: int = Query(90, ge=1, le=366),
):
    t = stamp(at)
    warnings = []
    s = snapshot(t)
    name = "sector_basket_history" if methodology == "basket" else "sector_history"
    boundary = (
        "timestamp >= as_of AND timestamp < as_of + INTERVAL 7 DAY"
        if methodology == "basket"
        else "timestamp > as_of AND timestamp <= as_of + INTERVAL 7 DAY"
    )
    current = repo.query(name, f"timestamp = ? AND {boundary}", [t])
    col = f"{metric}_{horizon}"
    current = current.sort_values(col, ascending=False, na_position="last")
    current["selected_rank"] = current[col].rank(ascending=False, method="min")
    selected = list(dict.fromkeys(filter(None, ids.split(","))))[:12]
    if not selected:
        selected = current["persistent_id"].head(4).tolist()
    columns = list(
        dict.fromkeys(
            [
                "timestamp",
                "as_of",
                "persistent_id",
                col,
                f"sector_{horizon}",
                f"alt_{horizon}",
                f"btc_{horizon}",
            ]
        )
    )
    if methodology == "dynamic":
        columns += [
            "sector_index",
            "alt_index",
            "btc_index",
            "rs_alt_index",
            "rs_btc_index",
            "residual_index",
        ]
    # Fetch all contemporaneous peers for correct historical ranks, then limit response to selections.
    history = repo.query(
        name,
        f"timestamp BETWEEN ? AND ? AND {boundary}",
        [bounded(t, days), t],
        columns=", ".join(columns),
        order="timestamp, persistent_id",
    )
    history["selected_rank"] = history.groupby("timestamp")[col].rank(ascending=False, method="min")
    breadth = (
        history.groupby("timestamp")[col]
        .agg(lambda v: float((v.dropna() > 0).mean()) if len(v.dropna()) else float("nan"))
        .reset_index(name="breadth")
    )
    history = history[history["persistent_id"].isin(selected)]
    valid = current[col].dropna()
    if current.empty:
        warnings.append("No performance observation for this methodology at this exact timestamp.")
    if metric == "residual":
        warnings.append(
            "Factor-adjusted diagnostic. Retrospective fitted residuals are not tradable performance or evidence of alpha."
        )
    return Result(
        observed_at=t,
        snapshot=s,
        data={
            "leaderboard": repo.records(current),
            "history": repo.records(history),
            "breadth_history": repo.records(breadth),
            "metric_column": col,
            "methodology": methodology,
            "selected": selected,
            "leadership_breadth": float((valid > 0).mean()) if len(valid) else None,
            "ranked_count": len(valid),
        },
        warnings=warnings,
    )
