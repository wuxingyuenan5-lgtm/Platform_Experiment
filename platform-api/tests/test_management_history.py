import sqlite3
from datetime import UTC, datetime

import pytest

from app.database import connection, initialize_database
from app.management_history import (
    advance_history,
    history_connection,
    history_for_projection,
    history_revisions,
    prepare_store,
    store,
)


def seed_rate(db, account, at, rate):
    db.execute(
        "INSERT OR REPLACE INTO account_valuation_rates (account_id,currency,as_of,usd_rate) "
        "VALUES (?,'BTC',?,?)", (account, at, rate),
    )


def test_private_json_roundtrip_and_mixed_history():
    from app.management_history import _write_rows

    initialize_database()
    prepare_store()
    value = '{"venue":"test","note":"' + "回放" * 500 + '","equity":"1.200"}'
    with store() as db:
        _write_rows(db, "account_risk_snapshots", [("a", "t", "USD", "1.200", "s", "1", value)])
        _write_rows(db, "market_spread_snapshots", [("s", "k", "i", "t", value)])
        db.execute("INSERT INTO market_spread_snapshots VALUES('x','k','i','u','{}')")
        assert (
            db.execute("SELECT typeof(payload_json) FROM account_risk_snapshots").fetchone()[0]
            == "blob"
        )
    with history_for_projection(), history_connection() as db:
        assert db.execute("SELECT payload_json FROM account_risk_snapshots").fetchone()[0] == value
        assert (
            db.execute(
                "SELECT json_extract(payload_json,'$.equity') "
                "FROM market_spread_snapshots WHERE id='s'"
            ).fetchone()[0]
            == "1.200"
        )
        assert (
            db.execute("SELECT payload_json FROM market_spread_snapshots WHERE id='x'").fetchone()[
                0
            ]
            == "{}"
        )
        with pytest.raises(sqlite3.OperationalError):
            db.execute("UPDATE main.account_risk_snapshots SET equity='0'")


def test_backfill_replay_resumes_and_catches_replacement_and_deletion():
    initialize_database()
    with connection() as db:
        account = db.execute("SELECT id FROM accounts LIMIT 1").fetchone()[0]
        seed_rate(db, account, "2026-11-01T00:00:00Z", "70000.0001")
        seed_rate(db, account, "2026-11-02T00:00:00Z", "71000.0002")
        seed_rate(db, account, "2026-11-03T00:00:00Z", "72000.0003")
    prepare_store()
    assert advance_history(batch_size=1).phase == "backfill"
    with connection() as db:
        seed_rate(db, account, "2026-11-01T00:00:00Z", "80000.0004")
        db.execute("DELETE FROM account_valuation_rates WHERE as_of='2026-11-02T00:00:00Z'")
        seed_rate(db, account, "2026-11-04T00:00:00Z", "83000.0005")
    prepare_store()
    for _ in range(10):
        if advance_history(batch_size=1).phase == "ready":
            break
    else:
        pytest.fail("history did not converge")

    with history_for_projection(), history_connection() as db:
        assert [tuple(row) for row in db.execute(
            "SELECT as_of,usd_rate FROM account_valuation_rates ORDER BY as_of"
        )] == [
            ("2026-11-01T00:00:00Z", "80000.0004"),
            ("2026-11-03T00:00:00Z", "72000.0003"),
            ("2026-11-04T00:00:00Z", "83000.0005"),
        ]
        with pytest.raises(sqlite3.OperationalError):
            db.execute("UPDATE account_valuation_rates SET usd_rate='0'")
    with store(read_only=True) as db:
        cursor = db.execute("SELECT cursor FROM management_history_state").fetchone()[0]
    assert advance_history().advanced is False
    with store(read_only=True) as db:
        assert db.execute("SELECT cursor FROM management_history_state").fetchone()[0] == cursor


def test_backfill_keeps_legacy_publication_when_source_is_busy():
    from app.schemas import StrategyPnlResponse
    from app.strategy_management_projection import read_projection

    initialize_database()
    key = "strategy_short_term_w_instance_default"
    now = datetime.now(UTC).isoformat()
    payload = StrategyPnlResponse(
        strategyInstanceId=key, dataQualityState="complete", currency="USD",
        realizedPnl=None, tradingPnl=None, fees=None,
    )
    with connection() as db:
        db.execute(
            "INSERT INTO strategy_management_projection VALUES (?, '', 'pnl', ?, ?, ?, NULL, NULL)",
            (key, payload.model_dump_json(by_alias=True), now, now),
        )
    prepare_store()
    with connection() as db:
        db.execute("BEGIN EXCLUSIVE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            advance_history()
        result = read_projection(key)
    assert result == payload


def test_restored_source_is_detected_before_publishing():
    initialize_database()
    prepare_store()
    with connection() as db:
        db.execute("UPDATE management_history_source SET generation='restored'")
    with pytest.raises(RuntimeError, match="restored or replaced"):
        advance_history()


def test_cross_revision_marks_only_the_affected_reporting_days():
    initialize_database()
    first = "2026-11-25T15:59:00Z"
    second = "2026-11-25T16:01:00Z"
    with connection() as db:
        db.execute(
            "INSERT INTO market_spread_snapshots (id,strategy_key,strategy_instance_id,"
            "left_venue_code,left_symbol,right_venue_code,right_symbol,status,payload_json,"
            "observed_at,created_at) VALUES ('event','cross_venue_spread','cross',"
            "'bybit','XAUTUSDT','mt5','XAUUSD','available','{}',?,?)",
            (first, first),
        )
    prepare_store()
    assert advance_history().phase == "ready"
    with history_for_projection():
        assert history_revisions()[1] == {}
    with connection() as db:
        db.execute(
            "UPDATE market_spread_snapshots SET observed_at=? WHERE id='event'", (second,)
        )
    assert advance_history().phase == "ready"
    with history_for_projection(), history_connection() as db:
        assert db.execute("SELECT observed_at FROM market_spread_snapshots").fetchone()[0] == second
        assert set(history_revisions()[1]) == {("cross", "2026-11-25"), ("cross", "2026-11-26")}
