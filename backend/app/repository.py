"""Read-only Parquet access. Dataset names and SQL identifiers are server-owned."""

import json
import os
from pathlib import Path

import duckdb
from fastapi import HTTPException

ROOT = Path(
    os.environ.get("VECTOR_DATA_ROOT", Path(__file__).resolve().parents[2] / "data/processed")
).resolve()
FILES = {
    name: f"analytics/{name}.parquet"
    for name in (
        "market_history",
        "market_structure",
        "sector_history",
        "sector_basket_history",
        "sector_structure_history",
        "asset_structure_history",
        "cluster_pair_history",
        "cluster_snapshot_history",
        "asset_transition_history",
        "cluster_transition_history",
    )
}
FILES["cluster_stability"] = "clustering/cluster_stability.parquet"


def query(name, where="TRUE", params=(), columns="*", order=""):
    path = ROOT / FILES[name]
    if not path.is_file():
        notebook = (
            "ModuleA.ipynb"
            if name.startswith("market")
            else (
                "sector_performance.ipynb"
                if name in ("sector_history", "sector_basket_history")
                else "behavioral_sectors.ipynb"
            )
        )
        raise HTTPException(503, f"Missing {FILES[name]}. Generate the export in {notebook}.")
    with duckdb.connect(":memory:") as con:
        con.execute("SET TimeZone='UTC'")
        return con.execute(
            f"SELECT {columns} FROM read_parquet(?) WHERE {where}"
            + (f" ORDER BY {order}" if order else ""),
            [str(path), *params],
        ).fetchdf()


def records(frame):
    # pandas serialization converts NaN/NaT to null, retaining UTC and nested arrays.
    return json.loads(frame.to_json(orient="records", date_format="iso"))
