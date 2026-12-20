import gzip
import hashlib
import json
import sqlite3
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit_mt5 as mt5
from app import data_audit_mt5_repository as repository
from app.data_audit import source_check

NOW = datetime(2026, 12, 19, 7, tzinfo=UTC)
LAST = "2026-12-18T21:57:03Z"
STAMP = NOW.isoformat()


@pytest.fixture
def closed(monkeypatch):
    row = {
        "status": "available",
        "venue_status": "available",
        "market": "closed",
        "right_venue_code": "mt5",
        "venue": "mt5",
        "right_symbol": "XAUUSD+",
        "symbol": "XAUUSD+",
        "zone": "Bybit/MT5",
        "observed_at": STAMP,
        "created_at": STAMP,
        "venue_time": STAMP,
        "snapshot_time": STAMP,
        "native_time": "2026-12-18T23:56:59Z",
        "can_open": "false",
        "can_close": "false",
        "can_exit": "false",
        "block": "mt5_market_closed",
        "exit_block": "mt5_market_closed",
    }
    monkeypatch.setattr(mt5, "latest_mt5_session", lambda: row)
    sources = {
        "mt5": {"status": "waiting_utc_reference"},
        "mt5:XAUUSD": {"status": "waiting_native_clock"},
        "mt5:clock": {"status": "calibrating", "lastReceivedAt": STAMP, "evidence": None},
        "mt5:recovery": {"status": "range_scanned", "target": "2026-12-18T21:56:24Z"},
        "bybit:clock": {
            "status": "interval_measured",
            "lastReceivedAt": STAMP,
            "methodVersion": "bybit-clock-interval.v1",
            "collectorSessionId": "a",
            "eventId": "a:1",
            "maxAgeNs": "120000000000",
        },
    }
    capture = {
        "status": "collecting",
        "sessionId": "a",
        "lastDurableAt": STAMP,
        "dropped": 0,
        "recoveryGaps": [],
        "error": None,
        "sources": sources,
        "clockCalibration": {"mt5": "unverified", "bybit": {"eventId": "a:1"}},
    }
    return row, capture


def _check(capture):
    rows = [source_check(k, v, NOW) for k, v in capture["sources"].items()]
    mt5.classify_mt5_session(rows, capture, NOW)
    return {item["key"]: item for item in rows}


def test_mt5_closure_requires_a_live_independently_verified_session(closed):
    row, capture = closed
    result = _check(capture)
    for key in ("source.mt5", "source.mt5:XAUUSD", "source.mt5:clock"):
        assert result[key]["status"] == "info"
        assert result[key]["evidence"]["reason"] == "mt5_market_closed"
    assert "source.mt5:clock_query" not in result
    for key, bad in (
        ("market", "open"),
        ("market", "unknown"),
        ("market", "buffer"),
        ("venue", "other"),
        ("symbol", "XAUUSD.s"),
        ("zone", "UTC"),
        ("venue_status", "unavailable"),
        ("venue_time", LAST),
        ("can_open", "true"),
        ("block", "mt5_session_boundary_guard"),
        ("exit_block", "quote_stale"),
    ):
        previous, row[key] = row[key], bad
        assert _check(capture)["source.mt5"]["status"] == "warning"
        row[key] = previous
    for key, patch in (
        ("bybit:clock", {"eventId": "different"}),
        ("bybit:clock", {"lastReceivedAt": LAST}),
        ("mt5:clock", {"lastReceivedAt": LAST}),
        ("mt5", {"marketStatus": "open"}),
        ("mt5:XAUUSD", {"status": "gap"}),
        ("mt5:clock_query", {"status": "error"}),
        ("mt5:clock_query", {"status": "empty_range"}),
    ):
        broken = deepcopy(capture)
        broken["sources"].setdefault(key, {}).update(patch)
        assert _check(broken)["source.mt5"]["status"] == "warning"
    for patch in ({"error": "down"}, {"dropped": 1}, {"lastDurableAt": LAST}):
        assert _check(capture | patch)["source.mt5"]["status"] == "warning"


def test_query_only_retains_a_verified_success_and_reopens_without_confirmation(closed):
    row, capture = closed
    live = deepcopy(capture)
    live["sources"]["mt5:clock_query"] = {"status": "received", "lastReceivedAt": STAMP}
    assert _check(live)["source.mt5:clock_query"]["status"] == "healthy"
    prior = source_check("mt5:clock_query", {"status": "received", "lastReceivedAt": LAST}, NOW)
    prior["evidence"]["reviewPending"] = True
    current = _check(capture)
    info = mt5.retained_mt5_query(prior, current, NOW)
    assert info["status"] == "info" and info["evidence"]["lastSuccessAt"] == LAST
    assert "reviewPending" not in info["evidence"]
    for change in (
        {"sourceStatus": "empty_range"},
        {"sourceStatus": "error"},
        {"sourceStatus": "gap"},
        {"lastSuccessAt": "2026-12-18T21:15:00Z"},
        {"reason": "clock_error"},
    ):
        broken = dict(prior, evidence=prior["evidence"] | change)
        assert mt5.retained_mt5_query(broken, current, NOW) is None
    row["market"] = "open"
    for absent in ({}, _check(capture)):
        warning = mt5.retained_mt5_query(info, absent, NOW)
        assert warning["status"] == "warning" and warning["evidence"]["reviewPending"]
    assert mt5.retained_mt5_query(info, current, NOW + timedelta(minutes=5))["status"] == "warning"


def test_latest_session_does_not_skip_a_newer_non_closed_snapshot(tmp_path, monkeypatch):
    from app import database_connection

    path = tmp_path / "test.sqlite"
    monkeypatch.setattr(database_connection, "database_path", lambda: path)
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE market_spread_snapshots (strategy_key, observed_at, created_at, "
        "right_venue_code, right_symbol, status, payload_json)"
    )
    for stamp, market in ((LAST, "closed"), (STAMP, "open")):
        db.execute(
            "INSERT INTO market_spread_snapshots VALUES ('cross_venue_spread',?,?,"
            "'mt5','XAUUSD+','available',?)",
            (stamp, stamp, json.dumps({"mt5": {"marketStatus": market, "openAllowed": True}})),
        )
    db.commit()
    db.close()
    session = repository.latest_mt5_session()
    assert session["market"] == "open" and session["can_open"] == "true"
    assert "payload_json" not in session


def test_friday_daily_close_requires_matching_native_archive_and_real_closure(
    closed,
    tmp_path,
    monkeypatch,
):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    row, capture = closed
    retrieved = "2026-12-19T04:24:23.560710+00:00"
    source = "MT5 · Bybit-Live-2 · XAUUSD+"
    series = {
        "seriesId": "xauusd_daily_close",
        "source": source,
        "status": "ready",
        "unit": "USD/oz",
        "frequency": "daily_business_day",
        "timezone": "UTC",
        "observationDate": "2026-12-17",
        "retrievedAt": retrieved,
        "latestValue": "100",
        "qualityFlags": ["native_mt5_D1_close", "forming_bar_excluded", "bar_open_date_UTC"],
        "observations": [],
    }
    bars = {
        "schemaVersion": "mt5-daily-bars.v1",
        "timeframe": "D1",
        "symbol": "XAUUSD+",
        "server": "Bybit-Live-2",
        "closedOnly": True,
        "startPosition": 1,
        "rows": [],
    }
    for day in (4, 7, 8, 9, 10, 11, 14, 15, 16, 17):
        stamp = datetime(2026, 12, day, tzinfo=UTC)
        bars["rows"].append(dict(time=int(stamp.timestamp()), open=99, high=101, low=98, close=100))
        series["observations"].append({"date": stamp.date().isoformat(), "value": "100"})
    report = {"retrievedAt": STAMP, "sources": [{"source": "xauusd", "status": "ready"}]}
    monkeypatch.setattr(mt5, "read_local_json", lambda p: report if "refresh" in p else series)
    root = tmp_path / "raw/research/xauusd_daily_close"
    stamp = "20261219T042423545638Z"

    def archive():
        data = json.dumps(bars).encode()
        digest = hashlib.sha256(data).hexdigest()
        path = root / "objects" / digest[:2] / (digest + ".json.gz")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(data))
        (root / (stamp + ".metadata.json")).write_text(
            json.dumps(
                dict(
                    retrievedAt=stamp,
                    sha256=digest,
                    encoding="gzip",
                    bytes=len(data),
                    url="http://127.0.0.1:8100/v1/market-data/xauusd-daily?count=10",
                )
            )
        )
        return path

    def inspect(**updates):
        ev = dict(
            source=source,
            sourceDate="2026-12-17",
            expectedDate="2026-12-18",
            lastSuccessAt=retrieved,
            retrievedAt=retrieved,
            closedOnly=True,
            reason="past_due",
            frequency="daily_business_day",
        )
        item = dict(
            key="artifact.commodity.xauusd_daily_close", status="warning", evidence=ev | updates
        )
        mt5.classify_mt5_daily([*_check(capture).values(), item], NOW)
        return item

    assert inspect()["status"] == "warning"
    path = archive()
    assert inspect()["evidence"]["reason"] == "mt5_closed_bar_pending"
    assert inspect(sourceDate="2026-12-16")["status"] == "warning"
    assert inspect(expectedDate="2026-12-17")["status"] == "warning"
    assert inspect(source="other")["status"] == "warning"
    assert inspect(closedOnly=False)["status"] == "warning"
    row["market"] = "open"
    assert inspect()["status"] == "warning"
    row["market"] = "closed"
    path.write_bytes(gzip.compress(b"wrong"))
    assert inspect()["status"] == "warning"
    bars["rows"][-1]["close"] = 99
    archive()
    assert inspect()["status"] == "warning"
    bars["rows"][-1]["close"] = 100
    bars["startPosition"] = 0
    archive()
    assert inspect()["status"] == "warning"
