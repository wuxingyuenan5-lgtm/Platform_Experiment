from datetime import UTC, datetime

import httpx
import pytest

from app import strategy_cross_spread_history as history
from app import strategy_research_repository as repository
from app.database import initialize_database
from app.strategy_cross_spread_sessions import utc_open
from app.strategy_inventory_fees import inventory_fee_history, write_inventory_fees
from app.strategy_research_database import connection


def test_closed_bars_recheck_overlap_and_recover_internal_gap(monkeypatch):
    initialize_database()
    start = int(datetime(2026, 12, 10, 10, tzinfo=UTC).timestamp())
    bars = [
        history.broker_candle(history.SERVER, t, utc_open(t), "3456.70")
        for t in range(start, start + 1200, 300)
    ]
    now = bars[-1][2]
    assert history.fetch_closed_bars(now) == []
    history.insert_closed_bars([bars[0], bars[2]])
    data = dict(
        server=history.SERVER,
        symbol="XAUUSD+",
        timeframe="M5",
        startPosition=1,
        closedOnly=True,
        rows=[{"time": b[3]["nativeOpenTime"], "close": "3456.70"} for b in reversed(bars)],
    )

    def get(url, *, params, timeout):
        assert url.endswith("/v1/market-data/xauusd-intraday")
        assert params["timeframe"] == "M5" and params["position"] == "1"
        return httpx.Response(200, json=data, request=httpx.Request("GET", url))

    monkeypatch.setattr(history.runtime_transport, "get", get)
    missing = history.fetch_closed_bars(now)
    assert missing == [bars[1], bars[3]]
    assert history.insert_closed_bars(missing) == 2
    assert history.insert_closed_bars(missing) == 0
    assert history.fetch_closed_bars(now + 300_000) == []
    for key, value in [
        ("server", "Bybit-Live-1"),
        ("closedOnly", False),
        ("symbol", "XAUUSD.s"),
        ("rows", data["rows"][1:]),
        ("rows", [dict(data["rows"][0], close="3000")]),
        ("rows", [dict(data["rows"][0], time=start + 1800)]),
        ("rows", [dict(data["rows"][0], close="NaN")]),
    ]:
        previous, data[key] = data[key], value
        with pytest.raises(ValueError):
            history.fetch_closed_bars(now + 300_000)
        data[key] = previous


def test_closed_bars_reject_unsafe_writes_before_insert(monkeypatch):
    initialize_database()
    native = int(datetime(2026, 12, 10, 10, tzinfo=UTC).timestamp())
    bar = history.broker_candle(history.SERVER, native, utc_open(native), "3456.70")

    def reject(db):
        raise RuntimeError("durability check")

    monkeypatch.setattr(repository, "assert_sqlite_safe", reject)
    with pytest.raises(RuntimeError, match="durability check"):
        history.insert_closed_bars([bar])
    assert repository.latest_mt5_close_ms() is None


def test_fee_enrichment_commits_only_with_the_projector_transaction():
    initialize_database()
    stamp = int(datetime(2026, 12, 9, 16, tzinfo=UTC).timestamp() * 1000)
    base = {
        "observedAt": "2026-12-09T21:50:00.000000+00:00",
        "long": "-66.9100",
        "short": "29.44",
        "mode": 1,
        "rolloverDay": 3,
    }
    enriched = {**base, "settlesAt": stamp + 6 * 3_600_000}
    with connection() as db:
        write_inventory_fees(db, [(stamp, base)])
    with pytest.raises(RuntimeError, match="cursor failure"):
        with connection() as db:
            write_inventory_fees(db, [(stamp, enriched)])
            raise RuntimeError("cursor failure")
    assert inventory_fee_history(stamp) == [base]
    with connection() as db:
        write_inventory_fees(db, [(stamp, enriched), (stamp, base)])
    assert inventory_fee_history(stamp) == [enriched]
    assert inventory_fee_history(stamp + 1) == []
