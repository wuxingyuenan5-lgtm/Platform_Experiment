from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit as audit
from app.database_connection import connection


@pytest.fixture
def store():
    from app.database import initialize_database

    initialize_database()
    audit.ensure_alert_schema()


def test_freshness_requires_timezone_and_detects_stopped_and_future_data():
    now = datetime.now(UTC)
    for timestamp in [
        None,
        "2026-01-01",
        (now - timedelta(hours=3)).isoformat(),
        (now + timedelta(hours=1)).isoformat(),
    ]:
        assert audit.freshness("x", "x", "x", timestamp, 2, now)["status"] == "error"
    assert audit.freshness("x", "x", "x", now.isoformat(), 2, now)["status"] == "healthy"


def test_missing_crowding_turnover_and_absent_day_are_not_zero():
    payload = {
        "history": [
            {
                "date": "2026-09-22",
                "targets": {
                    str(n): {
                        "code": code,
                        "amount100m": 1,
                        "amountShareOfA": 0.1,
                        "turnoverPct": None if n == 0 else 2,
                    }
                    for n, code in enumerate(["801102", "801101", "801083", "801081"])
                },
            }
        ]
    }
    rows = audit.crowding_checks(payload, {"2026-09-22", "2026-09-23"})
    assert rows[0]["status"] == "error"
    assert rows[0]["evidence"]["invalidDates"] == ["2026-09-22"]
    assert rows[0]["evidence"]["missingDates"] == ["2026-09-23"]
    assert rows[1]["status"] == "error"


def test_a_share_archive_audit_keeps_instrument_identities_and_conflicts_visible(store):
    with connection() as db:
        for universe in ("all_a", "sh_sz_a"):
            db.execute(
                """INSERT INTO research_a_share_market_archive
                (universe_key,trade_date,amount_yuan,source_name,payload_json,
                 quality_status,imported_at) VALUES (?,?,?,?,?,'ready',?)""",
                (universe, "2026-10-09", "1", "fixture", "{}", "2026-10-09T08:00:00+00:00"),
            )
        for code in ("000300.SH", "801102.SWI", "BK0448", "BK1106"):
            db.execute(
                """INSERT INTO research_a_share_price_history
                (instrument_code,trade_date,source_name,definition_version,industry_level,
                 close,payload_json,quality_status,imported_at)
                VALUES (?,?,?,'fixture-v1','',?,'{}','ready',?)""",
                (code, "2026-10-09", "fixture", "1", "2026-10-09T08:00:00+00:00"),
            )
        assert audit.a_share_archive_check(db)["status"] == "healthy"
        db.execute(
            """INSERT INTO research_a_share_archive_conflicts
            (table_name,natural_key,existing_payload_json,incoming_payload_json,
             source_name,reason,observed_at) VALUES ('price','x','{}','{\"x\":1}',
             'fixture','natural_key_conflict','2026-10-09T08:00:00+00:00')"""
        )
        item = audit.a_share_archive_check(db)
        assert item["status"] == "warning"
        assert item["evidence"]["conflicts"] == 1


def test_alert_dedup_recovery_reopen_and_restart_read(store):
    now = datetime.now(UTC)
    item = audit.check("x", "test", "test", "error", "stopped")
    audit.persist_report([item], now)
    audit.persist_report([item], now + timedelta(seconds=1))
    report = audit.read_report()
    assert len(report["alerts"]) == 1
    assert report["alerts"][0]["occurrence_count"] == 2
    audit.persist_report([audit.check("x", "test", "test")], now + timedelta(seconds=2))
    assert audit.read_report()["alerts"][0]["status"] == "closed"
    audit.persist_report([item], now + timedelta(seconds=3))
    assert audit.read_report()["alerts"][0]["status"] == "open"


def test_auditor_stall_is_not_healthy(store):
    audit.persist_report([], datetime.now(UTC) - timedelta(minutes=20))
    assert audit.read_report()["monitorStale"]


def test_header_summary_keeps_counts_and_staleness_without_detailed_report(store):
    now = datetime.now(UTC) - timedelta(minutes=20)
    audit.persist_report([audit.check("x", "test", "test", "error", "stopped")], now)
    full = audit.read_report()
    small = audit.read_report(summary_only=True)
    assert small == {key: full[key] for key in ("checkedAt", "summary", "monitorStale", "issueCount")}
    assert small["issueCount"] == 1
    assert small["summary"]["error"] == 1 and small["monitorStale"] is True
    assert "checks" not in small and "alerts" not in small
    assert len(full["checks"]) == 1 and len(full["alerts"]) == 1


def test_received_status_does_not_hide_stale_source():
    now = datetime.now(UTC)
    assert (
        audit.source_check(
            "mt5",
            {"status": "received", "lastRangeTickCount": 2, "lastReadAt": now.isoformat()},
            now,
        )["status"]
        == "healthy"
    )
    assert (
        audit.source_check(
            "bybit",
            {"status": "received", "lastReceivedAt": (now - timedelta(days=1)).isoformat()},
            now,
        )["status"]
        == "error"
    )
    assert audit.source_check("mt5", {"status": "empty_range"}, now)["status"] == "warning"
    assert (
        audit.source_check(
            "mt5:XAUUSD",
            {
                "status": "deferred",
                "reason": "research_yielded_to_account_operations",
                "lastReadAt": now.isoformat(),
            },
            now,
        )["status"]
        == "info"
    )
    assert (
        audit.source_check(
            "mt5:XAUUSD",
            {
                "status": "deferred",
                "reason": "research_yielded_to_account_operations",
                "lastReadAt": (now - timedelta(minutes=16)).isoformat(),
            },
            now,
        )["status"]
        == "error"
    )
    assert (
        audit.source_check(
            "history",
            {"status": "up_to_date", "lastReceivedAtMs": str(int(now.timestamp() * 1000))},
            now,
        )["status"]
        == "healthy"
    )


def test_absent_or_unverified_check_cannot_close_alert(store):
    now = datetime.now(UTC)
    audit.persist_report([audit.check("source.x", "x", "x", "error")], now)
    audit.persist_report([], now + timedelta(minutes=5))
    report = audit.read_report()
    assert report["checks"][0]["status"] == "warning"
    assert report["alerts"][0]["status"] == "open"
    assert report["alerts"][0]["occurrence_count"] == 1
    audit.persist_report([audit.check("source.x", "x", "x", "info")], now + timedelta(minutes=10))
    assert audit.read_report()["alerts"][0]["status"] == "open"


def test_daily_results_survive_light_scan(store):
    now = datetime.now(UTC)
    audit.persist_report([audit.check("database.integrity", "integrity", "db")], now)
    audit.persist_report([audit.check("x", "x", "db")], now + timedelta(minutes=5))
    retained = next(r for r in audit.read_report()["checks"] if r["key"] == "database.integrity")
    assert retained["checkedAt"] == now.isoformat()


def test_scan_error_is_visible_and_does_not_refresh_sources(store, monkeypatch):
    def broken(*args, **kwargs):
        raise ValueError("broken schema")

    monkeypatch.setattr(audit, "inspect_database", broken)
    monkeypatch.setattr(audit, "inspect_runtime", lambda now: [])
    monkeypatch.setattr(audit, "inspect_artifacts", lambda now: [])
    result = audit.run_audit()
    assert result["checks"][0]["status"] == "error"
    assert result["checks"][0]["key"] == "database.scan"


def test_http_internal_roles_only(store):
    from fastapi.testclient import TestClient

    from app.application import create_application
    from app.database import initialize_database
    from scripts.user_demo_seed import seed_demo_users

    initialize_database()
    accounts = seed_demo_users(password="data audit isolated password", prefix="audit")
    app = create_application()
    for role in ["ceo", "employee", "member"]:
        client = TestClient(app)
        account = next(row for row in accounts if row.role == role)
        response = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "http://127.0.0.1:4373"},
            json={"username": account.username, "password": "data audit isolated password"},
        )
        assert response.status_code == 200
        response = client.get("/api/v1/risk/data-audit")
        assert response.status_code == (403 if role == "member" else 200)
        storage = client.get("/api/v1/risk/data-audit/storage")
        assert storage.status_code == (200 if role == "ceo" else 403)
        if role == "ceo":
            assert storage.headers["cache-control"] == "no-store"
            assert "items" in storage.json()


def test_independent_calendar_finds_whole_missing_day(store):
    import json

    from app.database import initialize_database

    initialize_database()
    with connection() as db:
        db.execute(
            "INSERT INTO data_audit_calendar VALUES('CN',?,?,?)",
            (
                "2026-09-24T08:00:00+00:00",
                json.dumps(["2026-09-22", "2026-09-23", "2026-09-24", "2026-09-25"]),
                "isolated-calendar",
            ),
        )
        for day in ["2026-09-22", "2026-09-24"]:
            db.execute(
                "INSERT INTO research_a_share_history "
                "VALUES('market',?,'market','{}','fixture',?,NULL)",
                (day, day + "T08:00:00+00:00"),
            )
    checks = audit.inspect_database(datetime(2026, 9, 24, 9, tzinfo=UTC))
    row = next(c for c in checks if c["key"] == "calendar.gaps.market")
    assert row["evidence"]["missingDates"] == ["2026-09-23"]
    assert row["status"] == "error"


def test_financial_units_missingness_and_valid_empty_day():
    assert not audit.history_row_valid(
        "macro_fedwatch", "meeting", {"probabilities": {"hold": 4200}}
    )
    assert audit.history_row_valid(
        "macro_fedwatch", "meeting", {"probabilities": {"hold": 42, "cut": 58}}
    )
    assert not audit.history_row_valid(
        "market", "market", {"totalAmountYuan": 0, "up": 1, "down": 1, "flat": 0}
    )
    assert audit.history_row_valid("hot_stock", "__day__", {})


def test_history_inventory_seeks_boundaries_without_archive_scan():
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.execute(
        "CREATE TABLE research_a_share_history (dataset TEXT, observed_at TEXT, "
        "fetched_at TEXT, entity_code TEXT, PRIMARY KEY(dataset,observed_at,entity_code))"
    )
    db.execute(
        "CREATE INDEX audit_cover ON research_a_share_history (dataset, observed_at, fetched_at)"
    )
    db.executemany(
        "INSERT INTO research_a_share_history VALUES (?,?,?,?)",
        [
            ("intraday", f"2026-10-{1 + i // 1000:02d}T{i % 1000:04d}", "old", str(i))
            for i in range(20000)
        ]
        + [("new_dataset", "2026-10-29", "latest", "x")],
    )
    # A full COUNT/GROUP BY would exceed this VM budget. Boundary seeks must
    # still discover unknown datasets and preserve actual date/fetch endpoints.
    steps = 0

    def budget():
        nonlocal steps
        steps += 1
        return int(steps > 100)

    db.set_progress_handler(budget, 100)
    result = audit.history_inventory(db)
    assert set(result) == {"intraday", "new_dataset"}
    assert result["intraday"]["start"] == "2026-10-01T0000"
    assert result["intraday"]["end"] == "2026-10-20T0999"
    assert result["new_dataset"]["fetched"] == "latest"
    assert "rows" not in result["intraday"]
    db.close()


def test_weekly_released_daily_fx_uses_publication_tolerance(monkeypatch):
    from app import research_local_data

    now = datetime(2026, 11, 2, 17, tzinfo=UTC)
    row = {
        "seriesId": "eurusd",
        "label": "EUR/USD",
        "frequency": "daily_weekly_release",
        "retrievedAt": "2026-10-27T03:04:13Z",
        "observationDate": "2026-10-23",
        "status": "ready",
    }
    monkeypatch.setattr(
        research_local_data, "read_local_json", lambda _: {"groups": {"majorFx": [row]}}
    )
    checks = audit.inspect_artifacts(now)
    fx = [c for c in checks if c["key"] == "artifact.macro.eurusd"][0]
    assert fx["status"] == "healthy"
    late = [
        c
        for c in audit.inspect_artifacts(datetime(2026, 11, 7, 17, tzinfo=UTC))
        if c["key"] == fx["key"]
    ][0]
    assert late["status"] == "warning"
    row["isStale"] = True
    assert [c for c in audit.inspect_artifacts(now) if c["key"] == fx["key"]][0][
        "status"
    ] == "warning"
    row["retrievedAt"] = "2026-10-01T00:00:00Z"
    assert [c for c in audit.inspect_artifacts(now) if c["key"] == fx["key"]][0][
        "status"
    ] == "error"


def test_retrieving_an_old_week_again_does_not_clear_observation_lag():
    now = datetime(2026, 12, 12, 10, tzinfo=UTC)
    row = {"seriesId": "wgc_etf_weekly_global", "frequency": "weekly", "status": "ready",
           "observationDate": "2026-11-27", "retrievedAt": now.isoformat()}
    check = audit.observation_freshness("example", row, now, [])
    assert check["status"] == "warning"
    assert check["evidence"]["sourceDate"] == "2026-11-27"
    row["observationDate"] = "2026-12-04"
    assert audit.observation_freshness("example", row, now, [])["status"] == "healthy"


def test_recent_field_sample_continues_through_same_date_batches(monkeypatch):
    import sqlite3
    from contextlib import contextmanager

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE research_a_share_history (id INTEGER PRIMARY KEY, dataset TEXT,"
        " observed_at TEXT, entity_code TEXT, payload_json TEXT)"
    )
    db.executemany(
        "INSERT INTO research_a_share_history VALUES (?, 'market', '2026-11-25', ?, '{}')",
        ((value, str(value)) for value in range(100)),
    )

    @contextmanager
    def read(**_):
        yield db

    monkeypatch.setattr(audit, "read_only_connection", read)
    monkeypatch.setattr(audit, "history_row_valid", lambda _d, key, _p: key != "10")
    market = next(iter(audit._recent_field_checks()))
    assert market["status"] == "error"
    assert market["evidence"]["checked"] == 100
    assert market["evidence"]["complete"] is True
    assert market["evidence"]["samples"] == [{"date": "2026-11-25", "entity": "10"}]
    db.close()


def test_startup_audit_preserves_persisted_cadence(store):
    now = datetime.now(UTC)
    assert audit._startup_audit_delay(now) == 15
    with connection() as db:
        db.execute(
            "INSERT INTO data_audit_runs (checked_at,report_json) VALUES (?, '{}')",
            ((now - timedelta(seconds=45)).isoformat(),),
        )
    assert audit._startup_audit_delay(now) == 255
    assert audit._startup_audit_delay(now + timedelta(minutes=5)) == 15
