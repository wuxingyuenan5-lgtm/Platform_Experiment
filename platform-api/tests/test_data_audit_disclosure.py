import json
from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit as audit
from app import data_audit_disclosure as disclosure
from app.data_audit_retired import information_resolution, notice_kind

NOW = datetime(2026, 12, 19, 7, tzinfo=UTC)
MONTH = dict(
    seriesId="us_new_home_supply",
    source="fred",
    sourceSeriesId="MSACSR",
    frequency="monthly",
    observationDate="2026-10-01",
    status="ready",
    latestValue=0,
)


def inspect(row=MONTH, job="MSACSR", now=NOW, age=0, **ev):
    item = audit._series_check("artifact.macro." + row["seriesId"], row, now, [], None)
    item["evidence"].update(ev)
    receipts = {("research-refresh", job): (now - timedelta(hours=age)).isoformat()} if job else {}
    disclosure.classify_disclosure(item, row, receipts, now)
    return item


def test_only_recent_successful_source_qualifies(monkeypatch):
    source = dict(source="MSACSR", status="ready")
    report = dict(retrievedAt=NOW.isoformat(), sources=[source], status="partial")
    monkeypatch.setattr(
        disclosure, "read_local_json", lambda path: report if "research-refresh" in path else {}
    )
    key = ("research-refresh", "MSACSR")
    assert disclosure.recent_receipts(NOW)[key] == NOW.isoformat()
    assert key not in disclosure.recent_receipts(NOW + timedelta(hours=49))
    assert key not in disclosure.recent_receipts(NOW - timedelta(hours=1))
    report["sources"].append(dict(source="MSACSR", status="failed"))
    assert disclosure.recent_receipts(NOW)[key] is None
    report["sources"].pop(0)
    assert disclosure.recent_receipts(NOW)[key] is None


def test_monthly_window_never_overrides_conflicts_or_missing_evidence():
    assert notice_kind(inspect()) == "披露时差"
    assert inspect(now=datetime(2027, 1, 1, tzinfo=UTC))["status"] == "warning"
    for item in (
        inspect(age=49),
        inspect(age=-1),
        inspect(job=None),
        inspect(dateConflict=True),
        inspect(valueConflict=True),
        inspect(reviewPending=True),
        inspect({**MONTH, "latestValue": None}),
        inspect({**MONTH, "isStale": True}),
        inspect({**MONTH, "sourceSeriesId": "OTHER"}),
        inspect({**MONTH, "qualityFlags": ["upstream_refresh_failed"]}),
        inspect({**MONTH, "status": "no_data"}),
    ):
        assert item["status"] == "warning"
        assert notice_kind(item) is None


def test_wgc_requires_current_explicit_source_null():
    row = dict(
        seriesId="wgc_reserves_png",
        source="World Gold Council / IMF IFS",
        status="no_data",
        observationDate="2026-09-30",
        frequency="quarterly",
        qualityFlags=["source_value_missing", "country_reporting_lags"],
        observations=[dict(date="2026-06-30", value=0), dict(date="2026-09-30", value=None)],
    )
    item = inspect(row, "wgc_reserves")
    assert notice_kind(item) == "来源待报"
    assert item["evidence"]["lastValidDate"] == "2026-06-30"
    assert inspect(row, "wgc_reserves", now=NOW + timedelta(days=42))["status"] in {
        "warning",
        "error",
    }
    assert inspect(row, job=None)["status"] == "warning"
    row["observations"][-1]["value"] = 0
    assert inspect(row, "wgc_reserves")["status"] == "warning"


def test_cme_report_and_business_dates_must_match():
    row = dict(
        seriesId="comex_gold_registered",
        source="CME Group",
        status="ready",
        latestValue=12,
        observationDate="2026-12-17",
        frequency="daily_business_day",
        asOf="2026-12-18",
        qualityFlags=["report_date:2026-12-18"],
    )
    assert notice_kind(inspect(row, "comex_gold")) == "披露时差"
    assert inspect({**row, "qualityFlags": []}, "comex_gold")["status"] == "warning"
    assert inspect({**row, "observationDate": "2026-12-16"}, "comex_gold")["status"] == "warning"


@pytest.mark.parametrize(
    "changed", [dict(source="other"), dict(sourceSeriesId="other"), dict(sourceDate="2026-11-01")]
)
def test_notice_cannot_retire_different_or_newer_alert(changed):
    assert information_resolution(inspect(), json.dumps(changed)) is None


def test_notices_close_old_warning_with_reason_and_reopen_on_failed_collection():
    from app.database import initialize_database

    initialize_database()
    audit.ensure_alert_schema()
    now = datetime.now(UTC)
    audit.persist_report([inspect(job=None)], now)
    assert audit.read_report()["issueCount"] == 1
    audit.persist_report([inspect()], now + timedelta(seconds=1))
    report = audit.read_report()
    assert report["issueCount"] == 0 and report["summary"]["info"] == 1
    assert report["checks"][0]["evidence"]["noticeKind"] == "披露时差"
    assert report["alerts"][0]["status"] == "closed"
    assert report["alerts"][0]["resolution_reason"] == "转为提示 · 披露时差"
    audit.persist_report([inspect(age=49)], now + timedelta(seconds=2))
    assert audit.read_report()["alerts"][0]["status"] == "open"
