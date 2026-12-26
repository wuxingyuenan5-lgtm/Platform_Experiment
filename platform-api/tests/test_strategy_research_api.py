"""Real FastAPI/SQLite route calls against an isolated database, no venue network."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import Principal, require_principal
from app.config import get_settings
from app.database import initialize_database
from app.strategy_research_projection import project_next
from app.strategy_research_repository import publish as publish_archive
from app.strategy_research_routes import router


def publish(batch):
    result = publish_archive(batch)
    while project_next():
        pass
    return result


@pytest.fixture
def client(tmp_path):
    get_settings().strategy_research_path = str(tmp_path / "archive")
    get_settings().strategy_research_min_free_bytes = 0
    initialize_database()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[require_principal] = lambda: Principal("owner", ("admin",), "test")
    return TestClient(app)


def test_empty_data_and_scenario_without_fake_market(client):
    assert client.get("/api/v1/research/strategies/pairs/funding-btc/latest").json()["data"] is None
    t = datetime(2026, 9, 19, tzinfo=UTC)
    body = {
        "pairId": "funding-btc",
        "direction": "sell_spread",
        "quantity": "2",
        "entrySpread": "3.000000000000000001",
        "exitSpread": "1",
        "openedAt": t.isoformat(),
        "closedAt": (t + timedelta(minutes=1)).isoformat(),
        "costProfileId": "explicit",
        "tradingFees": "0",
        "additionalExecutionCost": "0",
        "fundingCoverage": "scenario",
        "swapCoverage": "not_applicable",
    }
    response = client.post("/api/v1/research/strategies/scenario", json=body)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["netPnl"] == "-4.000000000000000002"


def test_inventory_fees_keep_latest_realtime_specification_per_beijing_day(client):
    from app.strategy_inventory_fees import inventory_fee_observation, write_inventory_fees
    from app.strategy_research_database import connection

    now = datetime.now(UTC).replace(hour=10, minute=0, second=0, microsecond=0)
    event = {
        "ingestionMode": "realtime",
        "runtimeReceivedAt": now.isoformat(),
        "payload": {
            "symbol": "XAUUSD+", "server": "Bybit-Live-2",
            "specification": {"swap_long": "-66.91", "swap_short": "29.44",
                              "swap_mode": "1", "swap_rollover3days": "3"},
        },
    }
    latest = inventory_fee_observation(event)
    older = inventory_fee_observation({**event, "runtimeReceivedAt": (now - timedelta(hours=1)).isoformat()})
    historical = inventory_fee_observation({**event, "runtimeReceivedAt": (now - timedelta(days=60)).isoformat()})
    outside = inventory_fee_observation({**event, "runtimeReceivedAt": (now - timedelta(days=90)).isoformat()})
    assert inventory_fee_observation({**event, "ingestionMode": "backfill"}) is None
    with connection() as db:
        write_inventory_fees(db, [latest, older, historical, outside])
    data = client.get("/api/v1/research/strategies/cross-spread/inventory-fees").json()["data"]
    assert data["inventoryFees"] == [latest[1], historical[1]]
    full = client.get("/api/v1/research/strategies/cross-spread/inventory-fees?window=all").json()["data"]
    assert full["inventoryFees"] == [latest[1], historical[1], outside[1]]


def test_daily_basis_requires_a_matching_closed_day(client):
    import json

    from app.strategy_research_database import connection
    from app.strategy_research_projection import DAY_MS

    day = int(datetime.now(UTC).timestamp() * 1000) // DAY_MS * DAY_MS
    with connection() as db:
        db.executemany(
            "INSERT INTO research_strategy_projection VALUES ('funding_research_candle',?,?,?)",
            [
                (entity, at, json.dumps({"close": close}))
                for entity, at, close in (
                    ("BTCUSDT:spot:trade:D", day - DAY_MS, "103"),
                    ("BTCUSDT:linear:trade:5", day - DAY_MS, "100"),
                    ("BTCUSDT:spot:trade:5", day, "110"),
                    ("BTCUSDT:linear:trade:5", day - 300_000, "100"),
                )
            ],
        )
    response = client.get(
        "/api/v1/research/strategies/funding/analysis",
        params={"view": "basis", "symbol": "BTC", "window": "all", "resolution": "1d"},
    )
    assert response.json()["data"]["basis"] == [
        {"at": day - DAY_MS, "closeBasis": "3", "ratePct": "2.91262136"}
    ]
    assert response.json()["data"]["referenceSpotClose"] == "103"


def test_compact_borrow_profile_preserves_public_vip0_usdt_observation():
    from app.strategy_research_projection import compact_borrow_profile
    from app.strategy_research_routes import borrow_observations

    usdt = {"currency": "USDT", "hourlyBorrowRate": "0.00000123"}
    row = {
        "observedAt": "2026-01-01T12:00:00+00:00",
        "payload": {"result": {"vipCoinList": [
            {"vipLevel": "No VIP", "list": [usdt, {"currency": "BTC"}]},
            {"vipLevel": "VIP 1", "list": [usdt]},
        ]}},
    }
    compact = compact_borrow_profile(row)
    assert compact["payload"]["result"]["vipCoinList"] == [{"vipLevel": "No VIP", "list": [usdt]}]
    assert borrow_observations([row]) == borrow_observations([compact])


def test_funding_analysis_windows_pair_only_matching_prices_and_keep_borrow_missing(client):
    import json

    from app.strategy_research_database import connection
    from app.strategy_research_projection import DAY_MS, HOUR_MS

    url = "/api/v1/research/strategies/funding/analysis"
    groups = client.get(url).json()["data"]["groups"]
    assert [group["label"] for group in groups] == ["主流加密", "商品", "美股及ETF", "A股相关"]
    assert sum(len(group["symbols"]) for group in groups) == 17
    assert "PAXG" in {row["symbol"] for row in groups[1]["symbols"]}
    assert client.get(url, params={"symbol": "UNKNOWN"}).status_code == 422
    stamp = (int(datetime.now(UTC).timestamp() * 1000) // DAY_MS - 1) * DAY_MS
    with connection() as db:
        for kind, entity, at, value in (
            ("funding_research_candle", "ETHUSDT:spot:trade:60", stamp, "3001.25"),
            ("funding_research_candle", "ETHUSDT:linear:trade:60", stamp, "3000.00"),
            ("funding_research_candle", "ETHUSDT:linear:index:60", stamp, "3000.25"),
            ("funding_research_candle", "ETHUSDT:linear:trade:60", stamp + HOUR_MS, "3003"),
            ("funding_research_candle", "ETHUSDT:linear:trade:D", stamp - 100 * DAY_MS, "2500"),
            ("funding_settlement", "ETHUSDT", stamp - 95 * DAY_MS, "0.004"),
            ("funding_settlement", "ETHUSDT", stamp - 60 * DAY_MS, "-0.0005"),
            ("funding_settlement", "ETHUSDT", stamp - 15 * DAY_MS, "0.0003"),
            ("funding_settlement", "ETHUSDT", stamp - 3_600_000, "0"),
            ("funding_settlement", "ETHUSDT", stamp - 1_000, "0.0001"),
        ):
            if kind == "funding_research_candle":
                payload = {"close": value, "closeTimeMs": at}
            else:
                payload = {"payload": {"fundingRateTimestamp": at, "fundingRate": value}}
            db.execute(
                "INSERT INTO research_strategy_projection VALUES (?,?,?,?)",
                (kind, entity, at, json.dumps(payload)),
            )
        db.execute(
            "INSERT INTO research_strategy_projection VALUES (?,?,?,?)",
            ("funding_research_oi", "ETHUSDT", stamp,
             json.dumps({"timestamp": stamp, "openInterest": "42.5"})),
        )
    params = {"symbol": "ETH", "window": "7d"}
    trend = client.get(url, params={**params, "view": "trend"}).json()["data"]
    assert trend["funding"] == [[stamp - HOUR_MS, "0", 1], [stamp - 900_000, "0.0001", 1]]
    assert trend["stats"]["total"] == "0.0004"
    assert trend["price"] == [[stamp, "3000.00"], [stamp + HOUR_MS, "3003"]]
    assert trend["settlementPoints"] == [[stamp - HOUR_MS, "0"], [stamp - 1_000, "0.0001"]]
    assert trend["openInterest"] == [[stamp, "42.5"]]
    groups = client.get(url).json()["data"]["groups"]
    rates = {row["symbol"]: row for group in groups for row in group["symbols"]}
    assert rates["ETH"]["lastSettledAt"] == stamp - 1_000
    assert rates["ETH"]["lastSettledRate"] == rates["ETH"]["total7d"] == "0.0001"
    assert rates["ETH"]["total30d"] == "0.0004"
    assert rates["ETH"]["total90d"] == "-0.0001"
    assert rates["ETH"]["rate"] is None
    assert rates["BTC"]["total7d"] is None
    assert rates["BTC"]["total90d"] is None
    settlements = client.get(url, params={**params, "view": "settlements"}).json()["data"]
    assert settlements["funding"] == trend["funding"]
    assert "price" not in settlements
    eight_hour = client.get(url, params={**params, "view": "settlements", "resolution": "8h"}).json()["data"]
    assert eight_hour["funding"] == [[stamp - 8 * HOUR_MS, "0.0001", 2]]
    basis = client.get(url, params={**params, "view": "basis"}).json()["data"]
    assert basis["bucketMs"] == 900_000
    assert basis["basis"] == [
        {"at": stamp, "closeBasis": "1.25", "ratePct": "0.04164931"}
    ]
    assert basis["referenceSpotClose"] == "3001.25"
    for resolution, millis in [
        ("5m", 300_000),
        ("15m", 900_000),
        ("1h", HOUR_MS),
        ("4h", 4 * HOUR_MS),
        ("8h", 8 * HOUR_MS),
        ("1d", DAY_MS),
    ]:
        for view in ("trend", "basis", "borrow", "oi", "settlements"):
            data = client.get(
                url, params={**params, "view": view, "resolution": resolution}
            ).json()["data"]
            assert data["bucketMs"] == millis
    assert client.get(url, params={**params, "resolution": "1m"}).status_code == 422
    long = client.get(url, params={**params, "view": "trend", "window": "3y"}).json()["data"]
    assert long["price"][0][1] == "2500"
    assert client.get(url, params={**params, "view": "borrow"}).json()["data"]["borrow"] == []
    with connection() as db:
        for when, rate in (
            (stamp, "0"),
            (stamp + HOUR_MS, "0.000001"),
            (stamp - 10 * DAY_MS, "0.000003"),
            (stamp - 60 * DAY_MS, "0.000005"),
            (stamp - 95 * DAY_MS, "0.000009"),
        ):
            row = {
                "observedAt": datetime.fromtimestamp(when / 1000, UTC).isoformat(),
                "payload": {"result": {"vipCoinList": [
                    {"vipLevel": "No VIP", "list": [{"currency": "USDT", "hourlyBorrowRate": rate}]},
                ]}},
            }
            db.execute(
                "INSERT INTO research_strategy_projection VALUES (?,?,?,?)",
                ("borrow_profile", "Bybit", when, json.dumps(row)),
            )
    borrow = client.get(url, params={**params, "view": "borrow", "resolution": "1d"}).json()["data"]
    assert borrow["totals"] == {
        "7d": {"total": "0.000001", "observedHours": 2, "expectedHours": 168},
        "30d": {"total": "0.000004", "observedHours": 3, "expectedHours": 720},
        "90d": {"total": "0.000009", "observedHours": 4, "expectedHours": 2160},
    }
    no_spot = client.get(url, params={"symbol": "NVDA", "view": "basis"}).json()["data"]
    assert no_spot["basis"] == [] and no_spot["emptyReason"] == "no_spot_history"
    assert no_spot["referenceSpotClose"] is None


def test_funding_basis_all_series_are_returned_from_one_backend_route(client, monkeypatch):
    from app import strategy_research_routes as routes

    stamp = "1789776000000"
    btc_row = {
        "timeMs": stamp,
        "validDurationMs": 900000,
        "quality": [],
        "ohlc": {"midSpread": {"close": "1.25"}},
    }
    monkeypatch.setattr(
        routes,
        "read_projection",
        lambda kind, entity=None, *args, **kwargs: (
            [btc_row]
            if kind in {"spread_valid", "spread_all"}
            else (
                [dict(btc_row, ohlc={"midSpread": {"close": "2.5"}})]
                if kind == "funding_basis" and entity == "ETH"
                else []
            )
        ),
    )

    response = client.get(
        "/api/v1/research/strategies/pairs/funding-btc/series",
        params={
            "from": "2026-09-18T00:00:00Z",
            "to": "2026-09-19T00:00:00Z",
            "view": "valid",
            "resolution": "15m",
            "symbol": "ALL",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["basisSource"] == "backend_series_projection"
    assert data["symbols"] == ["XAUT", "BTC", "ETH", "CRCL", "MSTR"]
    assert set(data["seriesBySymbol"]) == set(data["symbols"])
    assert data["seriesBySymbol"]["BTC"][0]["ohlc"]["midSpread"]["close"] == "1.25"
    assert data["seriesBySymbol"]["ETH"][0]["ohlc"]["midSpread"]["close"] == "2.5"


def test_funding_basis_skips_large_linear_projection_when_spot_is_missing(monkeypatch):
    from app import strategy_research_routes as routes

    calls = []

    def fake_read_projection(kind, entity, *args, **kwargs):
        calls.append(entity)
        return []

    monkeypatch.setattr(routes, "read_projection", fake_read_projection)
    assert routes.funding_candle_basis_rows("XAUT", 0, 1, 900000) == []
    assert calls == ["XAUTUSDT:spot:trade"]


def test_private_scope_denied_to_public_research_reader(client):
    client.app.dependency_overrides[require_principal] = lambda: Principal(
        "viewer", ("viewer",), "test"
    )
    response = client.get("/api/v1/research/strategies/pairs/cross-gold/latest")
    assert response.status_code == 403
    assert len(client.get("/api/v1/research/strategies/catalog").json()["data"]["pairs"]) == 1


def test_get_does_not_migrate_or_backfill(client, monkeypatch):
    from app import database, runtime_transport

    monkeypatch.setattr(database, "initialize_database", lambda: pytest.fail("GET did DDL"))
    monkeypatch.setattr(
        runtime_transport, "get", lambda *a, **k: pytest.fail("GET fetched Runtime")
    )
    for url in ["catalog", "data-status", "funding/board", "pairs/funding-btc/latest"]:
        assert client.get("/api/v1/research/strategies/" + url).status_code == 200
    assert client.get("/api/v1/research/strategies/funding/board?venue=OKX").status_code == 422


def test_price_revision_requires_a_verified_overlap():
    from app.strategy_research_series import Deriver

    d = Deriver()
    bar = ["60000", "100", "105", "99", "102"]
    payload = dict(symbol="BTCUSDT", category="spot", priceType="trade", intervalMs="60000",
                   requestedFromMs="60000", response=dict(retCode=0, time=120100, result=dict(
                       list=[bar], symbol="BTCUSDT", category="spot")))
    event = dict(kind="price_history", stream="bybit:spot:BTCUSDT:trade:1m",
                 runtimeReceivedAt="2026-12-19T00:01:00+00:00", eventId="p:1", payload=payload)
    first = d.consume(event)[0]
    bar[4] = "104"
    assert d.consume(event)[0]["quality"] == ["history_revision"]
    payload["recheckThroughMs"] = "60000"
    assert d.consume(event)[0]["quality"] == ["history_revision"]
    payload["response"]["time"] = 180050
    assert d.consume(dict(event, quality=["source_window_invalid"]))[0]["quality"]
    fixed = d.consume(event)[0]
    assert not fixed["quality"] and fixed["replacesRevision"] == first["revision"]
    assert d.consume(event) == []


def test_observed_scan_only_fills_absent_indication(client):
    from app.strategy_research_projection import read_projection
    from app.strategy_research_routes import aggregate_funding_indications

    t = datetime.now(UTC).replace(second=0, microsecond=0)
    stamp = int(t.timestamp() * 1000)
    item = dict(symbol="BTCUSDT", fundingRate="0", nextFundingTime=str(stamp + 60000))
    scan = dict(kind="market_scan", stream="bybit:scan", eventId="c:1", quoteScope="public",
                runtimeReceivedAt=t.isoformat(), payload=dict(linearTickers={
                    "time": stamp, "retCode": 0, "result": {"list": [item]}}))
    ws = dict(kind="bybit_message", stream="bybit:linear:tickers.BTCUSDT", eventId="c:2",
              quoteScope="public", runtimeReceivedAt=(t + timedelta(seconds=1)).isoformat(),
              payload=dict(type="snapshot", topic="tickers.BTCUSDT",
                           data=dict(item, fundingRate=".01")))
    after = None
    for i, e in enumerate([scan, ws, dict(scan, eventId="c:3",
            runtimeReceivedAt=(t + timedelta(seconds=5)).isoformat()),
            dict(scan, eventId="c:4", runtimeReceivedAt=(t + timedelta(seconds=61)).isoformat())]):
        publish(dict(schemaVersion="market-events.v1", after=after, nextCursor=e["eventId"],
                     events=[e], capture={}))
        after = e["eventId"]
        points = aggregate_funding_indications(read_projection("funding_minute","BTCUSDT"), 60000)
        assert len(points) == 1
        assert points[0]["rate"] == ("0" if i == 0 else ".01")
        expected = "bybit_funding_scan" if i == 0 else "bybit_funding_indication"
        assert points[0]["source"] == expected


def test_expired_ws_at_settlement_does_not_hide_current_scan(client):
    from app.strategy_research_projection import read_projection
    from app.strategy_research_routes import aggregate_funding_indications

    t = datetime.now(UTC).replace(second=0, microsecond=0)
    stamp = int(t.timestamp() * 1000)
    current = dict(symbol="BTCUSDT", fundingRate="0", nextFundingTime=str(stamp + 60000))
    previous = dict(current, fundingRate=".001", nextFundingTime=str(stamp))
    scan = dict(kind="market_scan", stream="bybit:scan", eventId="q:1", quoteScope="public",
                runtimeReceivedAt=t.isoformat(), payload=dict(linearTickers={
                    "time": stamp, "retCode": 0, "result": {"list": [current]}}))
    expired = dict(kind="bybit_message", stream="bybit:linear:tickers.BTCUSDT", eventId="q:2",
                   quoteScope="public", runtimeReceivedAt=(t + timedelta(seconds=1)).isoformat(),
                   payload=dict(type="snapshot", topic="tickers.BTCUSDT", data=previous))
    publish(dict(schemaVersion="market-events.v1", after=None, nextCursor="q:2",
                 events=[scan, expired], capture={}))
    for kind in ("funding_minute", "funding_latest"):
        rows = read_projection(kind, "BTCUSDT")
        points = aggregate_funding_indications(rows, 60000)
        assert len(points) == 1
        assert points[0]["source"] == "bybit_funding_scan"
        assert points[0]["rate"] == "0"


def test_native_funding_settlement_revision_and_ticker_delta(client):
    from app.strategy_research_repository import read_rows
    from app.strategy_research_series import Deriver

    d = Deriver()
    base = {
        "kind": "bybit_message",
        "stream": "bybit:linear:tickers.BTCUSDT",
        "eventId": "s:1",
        "runtimeReceivedAt": "2026-09-19T00:00:00+00:00",
        "payload": {
            "type": "snapshot",
            "topic": "tickers.BTCUSDT",
            "data": {"symbol": "BTCUSDT", "fundingRate": ".1", "markPrice": "100"},
        },
    }
    d.consume(base)
    base["payload"] = {"type": "delta", "topic": "tickers.BTCUSDT", "data": {"markPrice": "101"}}
    assert d.consume(base)[0]["payload"]["fundingRate"] == ".1"
    e = dict(
        base,
        kind="funding_settlements",
        quoteScope="public",
        payload={
            "result": {
                "list": [{"symbol": "BTCUSDT", "fundingRate": ".1", "fundingRateTimestamp": "1"}]
            }
        },
    )
    assert len(d.consume(e)) == 1
    assert d.consume(e) == []
    e["payload"]["result"]["list"][0]["fundingRate"] = ".2"
    assert d.consume(e)[0]["quality"] == ["settlement_revision_conflict"]
    publish(
        {
            "schemaVersion": "market-events.v1",
            "after": None,
            "nextCursor": "one:1",
            "events": [e],
            "capture": {},
        }
    )
    assert read_rows(kind="funding_settlement")[0]["mark"] is None
    response = client.get("/api/v1/research/strategies/funding/board")
    assert response.status_code == 200, response.text
    assert response.json()["data"]["settlements"][0]["payload"]["fundingRate"] == ".2"


def test_history_filters_source_time_not_retrieval_time_and_keeps_old_parts(client, monkeypatch):
    from app import strategy_research_routes as routes

    stamp = "1789776000000"
    price = {
        "kind": "historical_candle",
        "stream": "bybit:linear:BTCUSDT:trade",
        "symbol": "BTCUSDT",
        "category": "linear",
        "priceType": "trade",
        "sourceTimeMs": stamp,
        "closeTimeMs": stamp,
        "intervalMs": "60000",
        "close": "123.456789012345678901",
        "receivedAt": "2026-09-20T10:00:00+00:00",
    }
    settled = {
        "stream": "bybit:linear:BTCUSDT",
        "payload": {"symbol": "BTCUSDT", "fundingRate": "0.0001", "fundingRateTimestamp": stamp},
        "receivedAt": "2026-09-20T10:00:00+00:00",
    }

    def read(kind, entity=None, *window, **kwargs):
        return (
            [price, dict(price), dict(price, intervalMs="900000", stream="old-overview")]
            if kind == "historical_candle"
            else [settled]
        )

    monkeypatch.setattr(
        routes, "price_coverage", lambda *a: {"count": 1, "start": stamp, "end": stamp}
    )
    monkeypatch.setattr(routes, "read_projection", read)
    response = client.get(
        "/api/v1/research/strategies/pairs/funding-btc/history",
        params={"from": "2026-09-18T00:00:00Z", "to": "2026-09-20T00:00:00Z"},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert len(data["prices"]) == 1 and len(data["settlements"]) == 1
    assert data["prices"][0]["close"] == price["close"]
    assert data["historyResolution"] == "1h"
    assert data["fundingResolution"] == "1h"
    assert data["sourcePriceCount"] == 1


def test_history_long_window_samples_display_without_rounding_source(client, monkeypatch):
    from app import strategy_research_routes as routes

    start = datetime(2026, 9, 1, tzinfo=UTC)
    stamp = int(start.timestamp() * 1000)
    rows = [
        {
            "symbol": "BTCUSDT",
            "category": "linear",
            "priceType": "trade",
            "stream": "one",
            "intervalMs": "60000",
            "sourceTimeMs": str(stamp + i * 60000),
            "closeTimeMs": str(stamp + (i + 1) * 60000),
            "close": "123.456789012345678901",
            "receivedAt": "2026-09-20T00:00:00Z",
        }
        for i in range(30)
    ]
    monkeypatch.setattr(
        routes,
        "read_projection",
        lambda kind, *args, **kwargs: rows if kind == "historical_candle" else [],
    )
    monkeypatch.setattr(
        routes,
        "price_coverage",
        lambda *a: {"count": 30, "start": str(stamp), "end": str(stamp + 30 * 60000)},
    )
    result = client.get(
        "/api/v1/research/strategies/pairs/funding-btc/history",
        params={"from": start.isoformat(), "to": (start + timedelta(days=30)).isoformat()},
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert data["sourcePriceCount"] == 30 and len(data["prices"]) == 2
    assert [r["closeTimeMs"] for r in data["prices"]] == [
        rows[14]["closeTimeMs"],
        rows[29]["closeTimeMs"],
    ]
    assert data["prices"][0]["close"] == rows[14]["close"]


def test_history_merges_indicated_and_settled_funding_at_requested_resolution(client, monkeypatch):
    from app import strategy_research_routes as routes

    base = datetime(2026, 9, 19, tzinfo=UTC)
    price = {
        "symbol": "BTCUSDT",
        "category": "linear",
        "priceType": "trade",
        "stream": "bybit:linear:BTCUSDT:trade",
        "intervalMs": "60000",
        "sourceTimeMs": str(int(base.timestamp() * 1000)),
        "closeTimeMs": str(int((base + timedelta(minutes=1)).timestamp() * 1000)),
        "close": "81234.123456789012345678",
        "receivedAt": base.isoformat(),
    }
    indications = [
        {
            "receivedAt": (base + timedelta(minutes=5)).isoformat(),
            "payload": {"symbol": "BTCUSDT", "fundingRate": "0.0001"},
        },
        {
            "receivedAt": (base + timedelta(minutes=55)).isoformat(),
            "payload": {"symbol": "BTCUSDT", "fundingRate": "0.0002"},
        },
    ]
    settlement = {
        "receivedAt": base.isoformat(),
        "payload": {
            "symbol": "BTCUSDT",
            "fundingRate": "0.0003",
            "fundingRateTimestamp": str(int((base + timedelta(minutes=30)).timestamp() * 1000)),
        },
    }

    def read(kind, entity=None, *window, **kwargs):
        if kind == "historical_candle":
            return [price]
        if kind == "funding_minute":
            return indications
        if kind == "funding_settlement":
            return [settlement]
        return []

    monkeypatch.setattr(routes, "read_projection", read)
    monkeypatch.setattr(
        routes,
        "price_coverage",
        lambda *args: {"count": 1, "start": price["closeTimeMs"], "end": price["closeTimeMs"]},
    )
    result = client.get(
        "/api/v1/research/strategies/pairs/funding-btc/history",
        params={
            "from": base.isoformat(),
            "to": (base + timedelta(hours=1)).isoformat(),
            "symbol": "BTC",
            "resolution": "1h",
        },
    )
    assert result.status_code == 200, result.text
    data = result.json()["data"]
    assert data["fundingResolution"] == "1h"
    assert len(data["fundingIndications"]) == 1
    assert {item["name"] for item in data["chartSeries"]} >= {
        "指标资金费率（%）",
        "已结算资金费率（%）",
    }


def test_market_scan_projects_once_without_pair_expansion(client):
    from app.strategy_research_projection import read_projection
    from app.strategy_research_series import Deriver

    stamp = int(datetime.now(UTC).timestamp() * 1000)
    items = [dict(symbol=sym, fundingRate="0", nextFundingTime=str(stamp + 60000))
             for sym in ("BTCUSDT", "ETHUSDT")]
    event = dict(kind="market_scan", stream="bybit:scan", eventId="x:1", quoteScope="public",
                 runtimeReceivedAt=datetime.fromtimestamp(stamp/1000, UTC).isoformat(),
                 payload=dict(samplingIntervalMs=60000, linearTickers={
                     "time": stamp, "retCode": 0, "result": {"list": items}}))
    assert Deriver().consume(event) == []
    publish(dict(schemaVersion="market-events.v1", after=None, nextCursor="x:1",
                 events=[event], capture={}))
    assert read_projection("funding_minute","BTCUSDT")[0]["sourceResolution"] == "60s_scan"
    assert read_projection("funding_latest","ETHUSDT")[0]["payload"]["fundingRate"] == "0"


@pytest.mark.parametrize("minutes", [1, 5])
def test_review_repairs_price_and_recomputes_same_minute_basis(client, minutes):
    from app.strategy_research_projection import read_projection

    width = str(minutes * 60000)

    def price(seq, category, close, review=False):
        payload = dict(symbol="BTCUSDT", category=category, priceType="trade", intervalMs=width,
                       requestedFromMs="0", requestedThroughMs=width, response=dict(
                           retCode=0, time=86500000, result=dict(symbol="BTCUSDT", category=category,
                               list=[[width,"100","110","99",close]])))
        if review:
            payload["reviewDay"] = 0
        return dict(kind="price_history", stream=f"bybit:{category}:BTCUSDT:trade:{minutes}m",
                    runtimeReceivedAt=datetime.now(UTC).isoformat(), eventId=f"p:{seq}",
                    payload=payload, quoteScope="public")
    for i, event in enumerate([price(1,"spot","108"),price(2,"linear","103"),
                               price(3,"spot","104",True)]):
        publish(dict(schemaVersion="market-events.v1", after=f"p:{i}" if i else None,
                     nextCursor=event["eventId"], events=[event], capture={}))
    basis = read_projection("funding_basis","BTC")
    assert len(basis)==1 and basis[0]["ohlc"]["midSpread"]["close"] == "1"
    assert basis[0]["validDurationMs"] == int(width)


def test_paired_five_minute_close_without_leg_quotes(client):
    from app.strategy_research_projection import read_projection

    observed = 1799999999000
    pair = "cross-gold"
    event = dict(
        kind="spread_minute", stream=pair, quoteScope="fixed_account_worker",
        ingestionMode="live", eventId="a:1",
        runtimeReceivedAt=datetime.now(UTC).isoformat(),
        payload=dict(entity=pair, intervalMs=300000, bucketStartMs=observed // 300000 * 300000,
                     lastObservedMs=observed, lastQuality=[], quality=[],
                     values={"midSpread": dict(open="7", high="9", low="5", close="8")}),
    )
    publish(dict(schemaVersion="market-events.v1", after=None, nextCursor="a:1",
                 events=[event], capture={}))
    assert read_projection("quote_minute", "mt5:XAUUSD") == []
    assert read_projection("spread_minute", pair)[0]["values"]["midSpread"]["high"] == "9"
    latest = read_projection("spread_latest", pair)[0]
    assert latest["midSpread"] == "8" and "left" not in latest and "right" not in latest
    for kind in ("spread_all", "spread_valid"):
        point = read_projection(kind, pair)[0]
        assert point["samplingIntervalMs"] == 300000
        assert point["timeMs"] == str(observed) and point["validDurationMs"] == 0
