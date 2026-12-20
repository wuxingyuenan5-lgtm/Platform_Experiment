import pytest

from app import research_cycles as cycles
from app.research_provider_errors import ResearchProviderError


def test_native_observations_and_partial_sources_are_preserved(monkeypatch):
    doc = {
        **cycles.BTC_SPOT,
        "label": "native",
        "status": "stale",
        "isStale": True,
        "observations": [
            {"date": "2024-01-01", "value": "1.234567"},
            {"date": "2024-02-01", "value": None},
        ],
    }
    calls = []
    monkeypatch.setattr(cycles, "read_local_json", lambda path: calls.append(path) or doc)
    assets = []
    monkeypatch.setattr(cycles, "read_seasonality", lambda asset: assets.append(asset) or doc)
    result = cycles.read_cycles()
    assert result["indicators"]["usGrowth"] is doc
    assert result["assets"]["btc-usdt"] is doc
    assert "btc-usd" not in result["assets"]
    assert assets.count("btc") == 1
    assert all(path.startswith("public/v1/macro/series/") for path in calls)
    assert len(result["assets"]) == 4


def test_btc_uses_the_shared_spot_archive_and_never_substitutes_legacy_usd(tmp_path, monkeypatch):
    from app.research_local_data import write_local_json
    from app.research_seasonality import read_seasonality

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(
        cycles,
        "read_seasonality",
        lambda key: read_seasonality(key) if key == "btc" else {"observations": []},
    )
    write_local_json(
        "public/v1/crypto/series/btc_blockchain_market_price.json",
        {"observations": [{"date": "2026-12-09", "value": 900}]},
    )
    missing = cycles.read_cycles()["assets"]["btc-usdt"]
    assert missing["status"] == "error" and missing["observations"] == []
    spot = {
        "seriesId": "binance_btc_spot",
        "sourceSeriesId": "BTCUSDT",
        "source": "binance_public_api",
        "frequency": "daily",
        "timezone": "UTC",
        "methodologyVersion": "binance_spot_daily_close_v1",
        "currency": "USDT",
        "status": "ready",
        "observationDate": "2026-12-18",
        "observations": [{"date": "2026-12-18", "value": "45741.63"}],
    }
    write_local_json("public/v1/crypto/series/binance_btc_spot.json", spot)
    assert cycles.read_cycles()["assets"]["btc-usdt"] == read_seasonality("btc") == spot
    write_local_json("public/v1/crypto/series/binance_btc_spot.json", spot | {"currency": "USD"})
    mismatch = cycles.read_cycles()["assets"]["btc-usdt"]
    assert mismatch["errorCode"] == "btc_spot_series_mismatch" and not mismatch["observations"]


def test_missing_input_is_visible_not_zero_filled(monkeypatch):
    def read(path):
        if "us_cpi_yoy" in path:
            raise ResearchProviderError("local_data_not_found:test")
        return {"observations": [], "status": "no_data"}

    monkeypatch.setattr(cycles, "read_local_json", read)
    monkeypatch.setattr(cycles, "read_seasonality", lambda asset: {"observations": []})
    result = cycles.read_cycles()
    assert result["indicators"]["usInflation"]["status"] == "error"
    assert result["indicators"]["usInflation"]["observations"] == []


def test_unexpected_corruption_is_not_disguised_as_missing(monkeypatch):
    monkeypatch.setattr(cycles, "read_local_json", lambda path: {"observations": []})

    def broken(asset):
        raise ValueError("instrument_mismatch")

    monkeypatch.setattr(cycles, "read_seasonality", broken)
    with pytest.raises(ValueError, match="instrument_mismatch"):
        cycles.read_cycles()


def test_read_route_keeps_permission_and_never_collects(monkeypatch):
    import httpx
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.auth import Principal, require_principal
    from app.research_routes import router

    monkeypatch.setattr(httpx, "Client", lambda **kw: pytest.fail("unexpected upstream"))
    monkeypatch.setattr(cycles, "read_cycles", lambda: {"assets": {}, "indicators": {}})
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    assert client.get("/api/v1/research/cycles").status_code == 401
    app.dependency_overrides[require_principal] = lambda: Principal("test", ("admin",), "session")
    result = client.get("/api/v1/research/cycles")
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    app.dependency_overrides[require_principal] = lambda: Principal("test", (), "session")
    assert client.get("/api/v1/research/cycles").status_code == 403
