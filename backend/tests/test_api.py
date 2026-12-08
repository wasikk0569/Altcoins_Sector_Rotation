"""Integration checks against read-only, real notebook exports."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import repository as repo
from backend.app.main import app

client = TestClient(app)
pytestmark = pytest.mark.skipif(
    not (repo.ROOT / "analytics/market_history.parquet").exists(),
    reason="Local research exports required",
)


def test_market_matches_parquet_and_never_looks_forward():
    frame = repo.query("market_history", order="open_time")
    original = frame.iloc[len(frame) // 2]
    t = original.open_time.isoformat()
    result = client.get("/api/market", params={"at": t}).json()
    assert result["data"]["current"]["btc_7d"] == pytest.approx(original.btc_7d)
    assert all(
        pd.Timestamp(r["open_time"]) <= original.open_time for r in result["data"]["history"]
    )


def test_monday_boundary_methods_have_different_memberships():
    snapshots = repo.query("cluster_snapshot_history", order="as_of")
    monday = snapshots.iloc[10].as_of
    dynamic = client.get(
        "/api/performance", params={"at": monday.isoformat(), "methodology": "dynamic"}
    ).json()["data"]["leaderboard"]
    basket = client.get(
        "/api/performance", params={"at": monday.isoformat(), "methodology": "basket"}
    ).json()["data"]["leaderboard"]
    assert dynamic and basket
    assert all(pd.Timestamp(r["as_of"]) == monday - pd.Timedelta(days=7) for r in dynamic)
    assert all(pd.Timestamp(r["as_of"]) == monday for r in basket)


def test_lifetimes_and_members_do_not_leak_future():
    first = repo.query("cluster_snapshot_history", order="as_of").iloc[0].as_of
    data = client.get("/api/sectors", params={"at": first.isoformat()}).json()["data"]
    assert all(r["observed_weeks"] == 1 for r in data["lifetimes"])
    pid = data["sectors"][0]["persistent_id"]
    detail = client.get(f"/api/sectors/{pid}", params={"at": first.isoformat()}).json()["data"]
    assert all(pd.Timestamp(r["as_of"]) == first for r in detail["members"])
    assert detail["transitions"] == []


def test_expired_snapshot_is_unavailable():
    last = repo.query("cluster_snapshot_history", order="as_of").iloc[-1].as_of
    result = client.get(
        "/api/sectors", params={"at": (last + pd.Timedelta(days=7)).isoformat()}
    ).json()
    assert result["snapshot"] is None
    assert result["data"]["sectors"] == []


def test_missing_observation_not_forward_filled():
    assert client.get("/api/market", params={"at": "2025-06-02T01:00:00Z"}).status_code == 404
    assert client.get("/api/market", params={"at": "2025-06-02"}).status_code == 422
    assert client.get("/api/performance", params={"horizon": "2d"}).status_code == 422


def test_performance_values_and_relative_strength_match():
    t = repo.query("sector_basket_history", columns="max(timestamp) AS t").iloc[0].t
    result = client.get("/api/performance", params={"at": t.isoformat()}).json()["data"]
    for row in result["leaderboard"]:
        expected = repo.query(
            "sector_basket_history",
            "timestamp = ? AND persistent_id = ?",
            [t, row["persistent_id"]],
        ).iloc[0]
        if pd.notna(expected.rs_alt_7d):
            assert row["rs_alt_7d"] == pytest.approx(expected.rs_alt_7d)
            assert row["rs_alt_7d"] == pytest.approx(
                (1 + expected.sector_7d) / (1 + expected.alt_7d) - 1
            )


def test_matrix_matches_original_and_order():
    t = repo.query("cluster_snapshot_history", order="as_of").iloc[5].as_of
    result = client.get("/api/correlations", params={"at": t.isoformat()}).json()["data"]
    original = pd.read_parquet(
        repo.ROOT / f"clustering/correlations/as_of={t.date()}/ols_lw.parquet"
    )
    a, b = result["labels"][:2]
    assert result["values"][0][1] == pytest.approx(original.loc[a, b])


def test_missing_file_has_actionable_error(monkeypatch, tmp_path):
    monkeypatch.setattr(repo, "ROOT", tmp_path)
    response = client.get("/api/market", params={"at": "2025-06-02T00:00:00Z"})
    assert response.status_code == 503
    assert "ipynb" in response.json()["detail"]


def test_metadata_is_utc():
    response = client.get("/api/metadata").json()
    assert pd.Timestamp(response["latest"]).utcoffset().total_seconds() == 0
    assert all(pd.Timestamp(t).hour % 4 == 0 for t in response["observations"])
