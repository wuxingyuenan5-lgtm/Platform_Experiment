import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest

from app import management_history_repository as repository
from app.database import connection, initialize_database
from app.management_history import (
    advance_history,
    history_connection,
    history_for_projection,
    history_revisions,
    prepare_store,
    prune_applied_changes,
    store,
)


def seed_rate(db, account, at, rate):
    db.execute(
        "INSERT OR REPLACE INTO account_valuation_rates (account_id,currency,as_of,usd_rate) "
        "VALUES (?,'BTC',?,?)", (account, at, rate),
    )


def test_private_json_roundtrip_and_mixed_history():
    from app.management_history_repository import _write_rows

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
    with pytest.raises(RuntimeError, match="restored or replaced"):
        prune_applied_changes()


def test_concurrent_preparation_keeps_one_private_store_and_read_scope(monkeypatch):
    initialize_database()
    with connection() as source:
        mode = source.execute("PRAGMA journal_mode").fetchone()[0]
    gate = Barrier(2, timeout=10)
    original = repository.read_initial_snapshot

    def read_snapshot():
        snapshot = original()
        gate.wait()
        return snapshot

    monkeypatch.setattr(repository, "read_initial_snapshot", read_snapshot)
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(prepare_store) for _ in range(2)]
        for task in tasks:
            task.result(timeout=15)
    source_path = history_revisions()[0]
    with history_for_projection(), history_connection() as view:
        assert history_revisions()[0] != source_path
        assert view.execute("SELECT count(*) FROM management_history_state").fetchone()[0] == 1
        assert view.execute("PRAGMA query_only").fetchone()[0] == 1
        assert [r[1] for r in view.execute("PRAGMA database_list")] == ["main", "temp"]
    assert history_revisions()[0] == source_path
    with history_connection() as source:
        assert source.execute("PRAGMA journal_mode").fetchone()[0] == mode
        assert source.execute("PRAGMA query_only").fetchone()[0] == 1


def test_failed_replay_rolls_back_rows_and_cursor_together():
    initialize_database()
    prepare_store()
    assert advance_history().phase == "ready"
    state, _ = repository.read_progress()
    with connection() as source:
        account = source.execute("SELECT id FROM accounts LIMIT 1").fetchone()[0]
        seed_rate(source, account, "2026-12-01T01:00:00Z", "88888.123400")
    with store() as db:
        db.execute(
            "CREATE TRIGGER stop_cursor BEFORE UPDATE OF cursor ON management_history_state "
            "BEGIN SELECT RAISE(ABORT, 'reject cursor'); END"
        )
    with pytest.raises(sqlite3.IntegrityError, match="reject cursor"):
        advance_history()
    assert repository.read_progress()[0]["cursor"] == state["cursor"]
    with store() as db:
        assert db.execute("SELECT count(*) FROM account_valuation_rates").fetchone()[0] == 0
        db.execute("DROP TRIGGER stop_cursor")
    assert advance_history().phase == "ready"
    with store(read_only=True) as db:
        assert db.execute("SELECT usd_rate FROM account_valuation_rates").fetchone()[0] == (
            "88888.123400"
        )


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
