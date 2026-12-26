from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit as audit
from app.database_connection import connection


@pytest.fixture
def store():
    from app.database import initialize_database

    initialize_database()
    audit.ensure_alert_schema()


def test_paused_account_retires_sync_alert_without_claiming_recovery(store):
    now = datetime.now(UTC)
    account = "account_mt5_short_term_a"
    key = "account." + account
    with connection() as db:
        db.execute(
            "INSERT INTO account_sync_status(account_id,status,error_code,updated_at) "
            "VALUES (?, 'credential_unavailable', 'mt5_authorization_failed', ?)",
            (account, now.isoformat()),
        )

    def observe():
        item = next(check for check in audit.inspect_database(now) if check["key"] == key)
        audit.persist_report([item], now)
        return item["status"]

    assert observe() == "error"
    with connection() as db:
        db.execute("UPDATE accounts SET status='paused' WHERE id=?", (account,))
    assert observe() == "info"
    with connection() as db:
        row = db.execute(
            "SELECT status,resolution_reason FROM operational_alerts WHERE subject_id=?", (key,)
        ).fetchone()
        assert row["status"] == "closed" and "暂停" in row["resolution_reason"]
        db.execute("UPDATE accounts SET status='active' WHERE id=?", (account,))
    assert observe() == "error"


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


def test_market_audit_distinguishes_live_quote_and_missing_close():
    crypto = dict(
        id="crypto-a",
        name="crypto-a",
        symbol="A-USD",
        observationDate="2026-12-20",
        qualityFlags=["latest_utc_daily_close_missing"],
    )
    evidence, message = audit._affected_market_row(crypto, "2026-12-20T08:01:00+08:00")
    assert evidence["missingCloseDate"] == "2026-12-19"
    assert "A-USD" in message and "2026-12-19" in message
    row = dict(
        name="IMOEX",
        priceKind="intraday",
        observationDate="2026-11-23",
        qualityFlags=["official_history_closes"],
        history=[{"date": "2026-11-20"}],
    )
    evidence, message = audit._affected_market_row(row, None)
    assert evidence["lastCloseDate"] == "2026-11-20"
    assert "2026-11-23" in message and "2026-11-20" in message


def test_alert_dedup_recovery_reopen_and_restart_read(store):
    now = datetime.now(UTC)
    item = audit.check("x", "test", "test", "error", "stopped")
    audit.persist_report([item], now)
    audit.persist_report([item], now + timedelta(seconds=1))
    report = audit.read_report()
    assert len(report["alerts"]) == 1
    assert report["alerts"][0]["occurrence_count"] == 2
    assert report["checks"][0]["evidence"]["unresolvedSince"] == now.isoformat()
    audit.persist_report([audit.check("x", "test", "test")], now + timedelta(seconds=2))
    assert audit.read_report()["alerts"][0]["status"] == "closed"
    audit.persist_report([item], now + timedelta(seconds=3))
    assert audit.read_report()["alerts"][0]["status"] == "open"
    assert audit.read_report()["checks"][0]["evidence"]["unresolvedSince"] == (
        now + timedelta(seconds=3)
    ).isoformat()


def test_auditor_stall_is_not_healthy(store):
    audit.persist_report([], datetime.now(UTC) - timedelta(minutes=20))
    assert audit.read_report()["monitorStale"]


def test_disclosure_retires_only_old_timeout_for_verified_balance(store):
    now = datetime.now(UTC)
    day = "2026-12-06"
    stamp = "2026-12-06T04:00:00+00:00"
    ev = dict(frequency="disclosure_balance", sourceDate=day, lastSuccessAt=stamp)
    audit.persist_report([audit.check("x", "x", "x", "error", deadlineHours=48, **ev)], now)
    item = audit.check(
        "x", "x", "x", "info", **ev, source="CoinGecko", dashboardGroups=["treasuryHoldingsHistory"]
    )
    older = {**item, "evidence": {**item["evidence"], "sourceDate": "2026-12-05"}}
    audit.persist_report([older], now + timedelta(seconds=1))
    assert audit.read_report()["alerts"][0]["status"] == "open"
    audit.persist_report([item], now + timedelta(seconds=2))
    alert = audit.read_report()["alerts"][0]
    assert alert["status"] == "closed" and "披露日" in alert["resolution_reason"]
    audit.persist_report(
        [audit.check("x", "x", "x", "warning", reason="value_conflict", **ev)],
        now + timedelta(seconds=3),
    )
    audit.persist_report([item], now + timedelta(seconds=4))
    assert audit.read_report()["alerts"][0]["status"] == "open"


def test_event_recovery_requires_later_success_and_same_source():
    import json

    evidence = dict(frequency="meeting", sourceDate="2026-12-09", source="events")
    previous = json.dumps(
        dict(**evidence, retrievedAt="2026-12-12T10:00:00Z", reason="source_stale")
    )
    item = audit.check("x", "x", "x", "info", **evidence, lastSuccessAt="2026-12-12T10:00:00Z")
    assert not audit.information_resolution(item, previous)
    item["evidence"]["lastSuccessAt"] = "2026-12-14T10:00:00Z"
    assert audit.information_resolution(item, previous)
    item["evidence"]["source"] = "another"
    assert not audit.information_resolution(item, previous)
    assert not audit.information_resolution(item, "bad json")


def test_retired_stream_requires_live_replacement_keeps_decision_and_can_reopen(store):
    now = datetime.now(UTC)
    obsolete = "source.bybit:spot:orderbook.50.BTCUSDT"
    current = obsolete.replace(".50.", ".1.")
    original = audit.check(obsolete, "old", "策略行情", "warning")
    audit.persist_report([original], now)
    audit.persist_report(
        [audit.check(current, "live", "策略行情", "warning")], now + timedelta(seconds=1)
    )
    rows = {r["key"]: r for r in audit.read_report()["checks"]}
    assert rows[obsolete]["evidence"]["reviewPending"]
    active = audit.check(current, "live", "策略行情", sourceStatus="received")
    audit.persist_report([active], now + timedelta(seconds=2))
    audit.persist_report([active], now + timedelta(seconds=3))
    rows = {r["key"]: r for r in audit.read_report()["checks"]}
    assert rows[obsolete]["status"] == "info"
    assert rows[obsolete]["checkedAt"] == (now + timedelta(seconds=2)).isoformat()
    assert rows[obsolete]["evidence"]["currentCheck"] == current
    assert all(a["status"] == "closed" for a in audit.read_report()["alerts"])
    audit.persist_report([original, active], now + timedelta(seconds=4))
    assert audit.read_report()["summary"]["warning"] == 1


def test_discontinued_archive_requires_original_file_date_value_and_flag(monkeypatch):
    from app import data_audit_retired as retired

    sid = "eth_reserve_cm" + "a" * 23
    old = audit.check(
        "artifact.crypto." + sid, sid, "研究文件库", "warning", sourceDate="2026-08-27"
    )
    checks = {
        "artifact.crypto": {"status": "healthy"},
        "artifact.crypto.eth_reserve_coinstats_test": {
            "evidence": {"source": "CoinStats", "dashboardGroups": ["ethReserves"]}
        },
    }
    doc = dict(
        seriesId=sid,
        source="Strategic ETH Reserve",
        observationDate="2026-08-27",
        observations=[dict(date="2026-08-27", value=0)],
        qualityFlags=["source_discontinued"],
    )
    monkeypatch.setattr(retired, "read_local_json", lambda _: doc)
    assert retired.retirement(old, checks)
    for name, value in (
        ("seriesId", "different"),
        ("observationDate", "2026-08-28"),
        ("qualityFlags", []),
        ("observations", [{"date": "2026-08-27", "value": None}]),
    ):
        with monkeypatch.context() as m:
            m.setitem(doc, name, value)
            assert retired.retirement(old, checks) is None
    assert retired.retirement(old, {}) is None
    assert retired.retirement(old, {**checks, old["key"]: old}) is None


def test_wgc_missing_disclosure_distinguishes_zero_from_null():
    now = datetime(2026, 12, 19, tzinfo=UTC)
    row = dict(
        seriesId="wgc_reserves_example",
        source="World Gold Council / IMF IFS",
        status="no_data",
        observationDate="2026-09-30",
        frequency="quarterly",
        qualityFlags=["source_value_missing"],
        observations=[dict(date="2026-06-30", value=0), dict(date="2026-09-30", value=None)],
    )
    checked = audit._series_check("x", row, now, [], None)
    assert checked["status"] == "warning"
    assert checked["evidence"]["lastValidDate"] == "2026-06-30"
    assert checked["evidence"]["issueKey"] == "wgc.reserves.2026-09-30"
    row["observations"][-1]["value"] = 0
    assert "issueKey" not in audit._series_check("x", row, now, [], None)["evidence"]


@pytest.mark.parametrize(
    "adapters,expected",
    [
        ([], "error"),
        ([None], "error"),
        ([{"adapter": "x", "operational": "false"}], "error"),
        (
            [{"adapter": "x", "accountStatuses": [{"accountId": "a", "operational": False}]}],
            "healthy",
        ),
    ],
)
def test_runtime_capabilities_checks_transport_separately_from_accounts(
    monkeypatch, adapters, expected
):
    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"adapters": adapters, "status": "disabled"}

    monkeypatch.setattr(audit.runtime_transport, "get", lambda *args, **kwargs: Reply())
    rows = {r["key"]: r for r in audit.inspect_runtime(datetime.now(UTC))}
    assert rows["runtime.capabilities"]["status"] == expected
    if expected == "healthy":
        assert rows["runtime.adapter.account.a"]["status"] == "error"


def test_header_summary_keeps_counts_and_staleness_without_detailed_report(store):
    now = datetime.now(UTC) - timedelta(minutes=20)
    audit.persist_report([audit.check("x", "test", "test", "error", "stopped")], now)
    full = audit.read_report()
    small = audit.read_report(summary_only=True)
    assert small == {
        key: full[key] for key in ("checkedAt", "summary", "monitorStale", "issueCount",
                                    "highestIssuePriority", "highestIssueCount")
    }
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
    row = {
        "seriesId": "wgc_etf_weekly_global",
        "frequency": "weekly",
        "status": "ready",
        "observationDate": "2026-11-27",
        "retrievedAt": now.isoformat(),
    }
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


def test_strategy_cadence_audit_separates_hourly_and_daily():
    now = datetime.now(UTC)
    def status(source, minutes):
        entry = {"status": "received", "lastReceivedAt": (now-timedelta(minutes=minutes)).isoformat()}
        return audit.source_check(source, entry, now)["status"]
    assert status("bybit:scan", 16) == "error"
    assert status("bybit:rates:BTCUSDT", 61) == "healthy"
    assert status("bybit:borrow", 121) == "error"
    assert status("history:spot:BTCUSDT:trade:1d", 1500) == "healthy"
    assert status("bybit:daily_review", 1561) == "error"
