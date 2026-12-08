"""Documented core metrics with forward-compatible notebook export fields."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ExportRow(BaseModel):
    model_config = ConfigDict(extra="allow")


class MarketRow(ExportRow):
    open_time: datetime
    as_of: datetime | None = None
    n_assets: int | None = None
    breadth: float | None = None
    return_coverage: float | None = None
    volume_coverage: float | None = None
    btc_4h: float | None = None
    alt_4h: float | None = None


class StructureRow(ExportRow):
    as_of: datetime
    persistent_id: str
    n_assets: int
    residual_intra_corr: float | None = None
    separation_gap: float | None = None


class MemberRow(ExportRow):
    as_of: datetime
    persistent_id: str
    symbol: str
    peer_corr: float | None = None


class PerformanceRow(ExportRow):
    timestamp: datetime
    as_of: datetime
    persistent_id: str
    selected_rank: float | None = None


class MarketData(BaseModel):
    current: MarketRow
    history: list[MarketRow]
    structure: list[dict[str, Any]]


class SectorData(BaseModel):
    sectors: list[StructureRow]
    pairs: list[dict[str, Any]]
    summary: list[dict[str, Any]]
    transitions: list[dict[str, Any]]
    migrations: list[dict[str, Any]]
    history: list[StructureRow]
    stability: list[dict[str, Any]]
    lifetimes: list[dict[str, Any]]


class DetailData(BaseModel):
    history: list[StructureRow]
    members: list[MemberRow]
    transitions: list[dict[str, Any]]


class PerformanceData(BaseModel):
    leaderboard: list[PerformanceRow]
    history: list[PerformanceRow]
    breadth_history: list[dict[str, Any]]
    metric_column: str
    methodology: str
    selected: list[str]
    leadership_breadth: float | None
    ranked_count: int


class MatrixData(BaseModel):
    labels: list[str]
    clusters: list[str]
    values: list[list[float | None]]
    kind: str
