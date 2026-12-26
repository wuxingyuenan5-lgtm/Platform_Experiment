import time

import pytest

from app.market_spool import MarketSpool
from app.research_minute import MinuteHistory


def test_ack_reclaims_only_older_sealed_segments_and_retains_anchor(tmp_path):
    spool = MarketSpool(tmp_path, min_free_bytes=0, segment_bytes=1)
    spool.start()
    try:
        for i in range(5):
            seq = spool.capture("fixture", "fixture", "public", {"i": i})
            deadline = time.monotonic() + 3
            while spool.durable_sequence < seq and time.monotonic() < deadline:
                time.sleep(0.01)
        batch = spool.read(limit=5000)
        cursor = batch["nextCursor"]
        older = [name for name in spool.durable if name < cursor.split(":")[0]]
        assert older
        with pytest.raises(ValueError):
            spool.acknowledge("../escape:0", "a" * 64)
        spool.acknowledge(cursor, "a" * 64)
        assert all(not (tmp_path / name).exists() for name in older)
        assert (tmp_path / cursor.split(":")[0]).exists()
        assert (tmp_path / spool._name).exists()
        assert spool.read(cursor)["events"] == []
        spool.acknowledge(cursor, "a" * 64)  # response lost: retry is safe
        assert spool.reclaimed_bytes > 0
    finally:
        spool.close()
    reopened = MarketSpool(tmp_path, min_free_bytes=0)
    reopened.start()
    try:
        assert all(row["kind"] == "quality" for row in reopened.read(cursor)["events"])
    finally:
        reopened.close()


def test_missing_ack_anchor_can_resume_with_visible_gap(tmp_path):
    spool = MarketSpool(tmp_path, min_free_bytes=0, segment_bytes=1)
    spool.start()
    try:
        deadline = time.monotonic() + 3
        while not spool.durable and time.monotonic() < deadline:
            time.sleep(0.01)
        cursor = spool.read()["nextCursor"]
        spool.acknowledge(cursor, "a" * 64)
        sequence = spool.capture("fixture", "fixture", "public", {"value": 7})
        while spool.durable_sequence < sequence and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        spool.close()
    old_part = cursor.rsplit(":", 1)[0]
    (tmp_path / old_part).rename(tmp_path / "saved-anchor")
    reopened = MarketSpool(tmp_path, min_free_bytes=0)
    reopened.start()
    try:
        batch = reopened.read(cursor)
        assert batch["events"][0]["quality"] == ["capture_gap"]
        assert batch["events"][0]["payload"]["priorCursor"] == cursor
        assert batch["events"][1]["payload"] == {"value": 7}
        assert batch["nextCursor"] != cursor
        with pytest.raises(ValueError):
            reopened.read(old_part + ":0")
        with pytest.raises(ValueError):
            reopened.acknowledge(cursor, "a" * 64)
    finally:
        reopened.close()


def test_minute_ohlc_uses_every_update_and_never_subtracts_leg_extrema():
    history = MinuteHistory()
    history.observe("bybit:linear:BTCUSDT", 61000, 61000, "100.000000000001", "101")
    history.observe("bybit:spot:BTCUSDT", 61010, 61010, "90", "91")
    history.observe("bybit:linear:BTCUSDT", 62000, 62000, "120", "121")
    history.observe("bybit:spot:BTCUSDT", 63000, 63000, "110", "111")
    rows = []
    history.flush(301999, lambda row: rows.append(row))
    assert rows == []
    history.flush(302000, lambda row: rows.append(row))
    assert all(r["kind"] == "spread_minute" for r in rows)
    spread = next(r for r in rows if r["kind"] == "spread_minute")
    assert spread["values"]["sellSpread"]["low"] == "-31"
    assert spread["values"]["buySpread"]["close"] == "-9"
    assert spread["basisDefinition"] == "funding-spot-minus-perpetual.v1"
    assert spread["count"] == 3
    assert spread["intervalMs"] == 300000
    assert "collector_partial_bucket" in spread["quality"]
    history.flush(602000, lambda row: rows.append(row))
    assert len(rows) == 1  # no independent quotes or empty windows


def test_invalid_quote_does_not_persist_or_form_spread():
    history = MinuteHistory()
    history.observe("mt5:XAUUSD", 61000, 61000, "nan", "2")
    rows = []
    history.flush(302000, lambda row: rows.append(row))
    assert rows == [] and "mt5:XAUUSD" not in history.latest


def test_spread_close_flags_wide_quotes_and_excludes_stale_or_previous_buckets():
    history = MinuteHistory()
    history.observe("mt5:XAUUSD", 299990, 299990, "101", "102")
    history.observe("bybit:linear:XAUTUSDT", 300010, 300010, "100", "101")
    history.observe("mt5:XAUUSD", 303000, 303000, "101", "102")
    assert not history.buckets
    history.observe("bybit:linear:XAUTUSDT", 303100, 303100, "100", "106")
    rows = []
    history.flush(602000, rows.append)
    assert len(rows) == 1 and rows[0]["lastQuality"] == ["wide_spread"]
