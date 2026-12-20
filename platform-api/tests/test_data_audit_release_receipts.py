import gzip
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit_fred as fred
from app import data_audit_m2 as m2
from app.data_audit_quality import group_choice_quota

NOW = datetime(2026, 12, 19, 7, tzinfo=UTC)


def overdue(day, expected):
    return dict(
        status="warning", evidence=dict(reason="past_due", sourceDate=day, expectedDate=expected)
    )


@pytest.fixture
def treasury(tmp_path, monkeypatch):
    monkeypatch.setattr(fred, "hedge_board_data_root", lambda: tmp_path)
    code = "DGS3MO"
    folder = tmp_path / f"raw/research/fred_table_{code}"
    body = b"validated table content"
    digest = hashlib.sha256(body).hexdigest()
    path = folder / "objects" / digest[:2] / (digest + ".html.gz")
    path.parent.mkdir(parents=True)
    path.write_bytes(gzip.compress(body))
    url = f"https://fred.stlouisfed.org/data/{code}"
    stamp = NOW - timedelta(hours=2)
    day = "2026-12-17"
    meta = dict(
        retrievedAt=stamp.isoformat(),
        seriesId=code,
        url=url,
        encoding="gzip",
        bytes=len(body),
        sha256=digest,
        observationDate=day,
        latestValue=4.4,
        lastUpdated="2026-12-18 3:16 PM CST",
    )
    (folder / stamp.strftime("%Y%m%dT%H%M%S%fZ.metadata.json")).write_text(json.dumps(meta))
    row = dict(
        seriesId="us_treasury_3m",
        source="fred",
        status="ready",
        frequency="daily_business_day",
        sourceSeriesId=code,
        sourceUrl=url,
        latestValue=4.4,
        observationDate=day,
        observations=[dict(date=day, value=4.4)],
    )
    return row, path


def test_verified_fred_release_checks_source_date_hash_and_real_value(treasury):
    row, path = treasury

    def status(now=NOW, expected="2026-12-18", **overrides):
        item = overdue(row["observationDate"], expected)
        fred.classify_fred(item, {**row, **overrides}, now)
        return item["status"]

    assert status() == "info"
    assert status(expected="2026-12-21") == "warning"
    assert status(now=NOW + timedelta(days=1)) == "warning"
    assert status(latestValue=0) == "warning"
    assert status(sourceSeriesId="DGS10") == "warning"
    assert status(isStale=True) == "warning"
    path.write_bytes(gzip.compress(b"unverified table"))
    assert status() == "warning"
    path.write_bytes(b"bad")
    assert status() == "warning"


def test_joints_cannot_hide_a_failed_input(treasury, monkeypatch):
    row, _ = treasury
    second = {
        **row,
        "seriesId": "us_treasury_2y",
        "observationDate": "2026-12-18",
        "observations": [dict(date="2026-12-18", value=4.4)],
    }
    monkeypatch.setattr(fred, "read_local_json", lambda p: second if "_2y" in p else row)
    spread = {
        **row,
        "seriesId": "ust_2y_3m_pct",
        "source": "derived",
        "qualityFlags": [
            "exact_observation_date_join_no_fill",
            "input:us_treasury_3m",
            "input:us_treasury_2y",
        ],
    }
    for state, expected in (("ready", "info"), ("degraded", "warning")):
        item = overdue(row["observationDate"], "2026-12-18")
        second["status"] = state
        fred.classify_fred(item, spread, NOW)
        assert item["status"] == expected


def test_verified_common_month_requires_every_input_and_no_newer_failure(monkeypatch):
    doc = dict(
        status="ready",
        checkedAt=NOW.isoformat(),
        commonThrough="2026-10-01",
        inputs={k: "2026-10" for k in m2._REGIONS},
        series={k: 10 for k in m2._SERIES},
    )
    batch = {"completedAt": None}
    monkeypatch.setattr(m2, "read_local_json", lambda p: doc if p.startswith("public") else batch)
    assert m2.m2_receipt(NOW) == doc
    assert m2.m2_receipt(NOW + timedelta(hours=49)) is None
    row = dict(
        seriesId="global_m2_proxy",
        methodologyVersion="global_m2_five_region_monthly_fx_v1",
        status="ready",
        frequency="monthly",
        source="methodology_proxy",
        latestValue=10,
    )
    for value, expected in ((10, "info"), (9, "warning")):
        item = overdue("2026-10-01", "2026-11-04")
        m2.classify_m2(item, {**row, "latestValue": value}, doc)
        assert item["status"] == expected
    doc["inputs"]["us"] = "2026-09"
    assert m2.m2_receipt(NOW) is None
    doc["inputs"]["us"] = "2026-10"
    batch.update(
        completedAt=(NOW + timedelta(seconds=1)).isoformat(),
        steps=[dict(command="refresh-global-m2", exitCode=1)],
    )
    assert m2.m2_receipt(NOW + timedelta(seconds=2)) is None


def test_quota_group_keeps_the_individual_warnings_and_unrelated_failures():
    quota = dict(
        key="research.producer.choice-edb-refresh",
        status="warning",
        evidence=dict(quotaStopDay="2026-12-19", errorCode="10001029", checkedAt=NOW.isoformat()),
    )
    job = dict(
        key="research.producer.research-refresh",
        status="warning",
        evidence=dict(
            failedSources=[
                dict(source="article_choice", error="Choice EDB 10001029"),
                dict(source="unrelated"),
            ]
        ),
    )
    row = dict(
        key="artifact.macro.in_manufacturing_pmi",
        status="warning",
        evidence=dict(source="Choice EDB", upstreamFailed=True, collectionJob="article_choice"),
    )
    other = {**row, "evidence": {**row["evidence"], "valueConflict": True}}
    checks = [quota, job, row, other]
    group_choice_quota(checks, NOW + timedelta(hours=10))
    assert all("issueKey" not in c["evidence"] for c in checks)
    group_choice_quota(checks, NOW)
    assert row["evidence"]["issueKey"] == quota["evidence"]["issueKey"]
    assert "issueKey" not in job["evidence"] and "issueKey" not in other["evidence"]
    assert all(c["status"] == "warning" for c in checks)


def test_weekly_quota_evidence_decays_at_beijing_monday():
    from app.data_audit_quality import group_choice_quota
    from datetime import datetime
    def check(day):
        item = dict(key="research.producer.choice-edb-refresh", status="warning",
                    evidence=dict(errorCode="10001029", quotaStopDay="2026-12-16",
                                  quotaResetDate="2026-12-21", checkedAt="2026-12-16T04:25:41+00:00"))
        group_choice_quota([item], datetime.fromisoformat(day))
        return item
    assert "2026-12-21" in check("2026-12-20T15:59:59+00:00")["message"]
    assert "issueKey" not in check("2026-12-20T16:00:00+00:00")["evidence"]
