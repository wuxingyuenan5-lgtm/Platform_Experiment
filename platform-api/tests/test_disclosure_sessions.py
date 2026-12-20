import gzip
import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from app import data_audit as audit
from app import data_audit_disclosure as disclosure
from app.data_audit_retired import notice_kind

NOW = datetime(2026, 12, 19, 7, tzinfo=UTC)
OBSERVED = "2026-12-17"
TARGET = "2026-12-18"
MARGIN = "cn_margin_financing_balance"
VOL = "cn_sse_realized_vol_20d"
JP = "jp_treasury_10y"
SPDR = "spdr_holdings"
IBIT = "ibit_premium_discount"
BITB = "bitb_premium_discount"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture(autouse=True)
def local_data(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))


def prepare(root, sid, now=NOW, *, age=5, source_status="ready", days=0, **updates):
    job, archive, source, unit, zone = disclosure._SESSION_SOURCES[sid]
    domain = "commodity" if job == "spdr" else "crypto" if sid in (IBIT, BITB) else "macro"
    observed = (datetime.fromisoformat(OBSERVED) - timedelta(days=days)).date().isoformat()
    stamp = (now - timedelta(minutes=age)).strftime("%Y%m%dT%H%M%S%fZ")
    public = root / "public/v1"
    folder = root / "raw/research" / archive
    folder.mkdir(parents=True, exist_ok=True)
    url = f"https://{disclosure._SESSION_HOSTS[job]}/data"
    margin = sid.startswith("cn_margin_")
    meta = dict(retrievedAt=stamp)
    if job == "cn_margin":
        url += f"?reportName={archive}&columns=ALL&pageNumber=1&sortTypes=-1"
        sources = [
            dict(
                source=job,
                status="stale",
                records=301,
                observationDate=observed,
                expectedObservationDate=TARGET,
            ),
            dict(source=VOL, status=source_status),
        ]
        write(public / "a-share/derivatives-refresh.json", dict(sources=sources))
        page = dict(success=True, code=0, result=dict(data=[{"date": observed}], pages=1))
        raw = json.dumps(page).encode()
        sha = hashlib.sha256(raw).hexdigest()
        meta.update(encoding="gzip", bytes=len(raw), sha256=sha)
        original = folder / "objects" / sha[:2] / (sha + ".json.gz")
        original.parent.mkdir(parents=True, exist_ok=True)
        original.write_bytes(gzip.compress(raw))
    else:
        write(
            public / "research-refresh.json",
            dict(retrievedAt=now.isoformat(), sources=[dict(source=job, status=source_status)]),
        )
        suffix = {"jp10y": ".csv", "spdr": ".xlsx"}.get(job, ".html")
        original = folder / (stamp + suffix)
        original.write_bytes(b"published source data")
    flags = ["choice_margin_history_prefix", "upstream_missing_latest_session"] if margin else []
    row = dict(
        seriesId=sid,
        source=source,
        sourceSeriesId="10Y" if sid == JP else None,
        observationDate=observed,
        frequency="daily_business_day",
        timezone=zone,
        latestValue=0,
        unit=unit,
        sourceUrl=url,
        qualityFlags=flags,
        retrievedAt=now.isoformat(),
        status="stale" if margin else "ready",
        isStale=margin,
        observations=[dict(date=observed, value=0)],
    )
    row.update(updates)
    meta["url"] = (
        "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
        if sid == JP
        else row["sourceUrl"]
    )
    write(folder / (stamp + ".metadata.json"), meta)
    write(public / domain / "series" / (sid + ".json"), row)
    return f"artifact.{domain}.{sid}", row, original


def inspect(case, now=NOW, **evidence):
    key, row, _ = case
    item = audit._series_check(key, row, now, [], None)
    item["evidence"].update(evidence)
    disclosure.classify_disclosure(item, row, disclosure.recent_receipts(now), now)
    return item


@pytest.mark.parametrize(
    "sid", [JP, MARGIN, "cn_margin_buy_share", VOL, SPDR, "spdr_holdings_change", IBIT, BITB]
)
def test_one_pending_session_has_explicit_estimate_and_keeps_actual_zero(tmp_path, sid):
    case = prepare(tmp_path, sid)
    before = json.dumps(case[1])
    item = inspect(case)
    assert item["status"] == "info" and notice_kind(item) == "披露时差"
    assert item["evidence"]["sourceDate"] == OBSERVED
    assert item["evidence"]["pendingSession"] == TARGET
    assert item["evidence"]["sourceCheckedAt"] == (NOW - timedelta(minutes=5)).isoformat()
    assert "近期采集记录估计" in item["message"]
    assert json.dumps(case[1]) == before
    assert inspect(prepare(tmp_path, sid, days=1))["status"] == "warning"


@pytest.mark.parametrize(
    "sid,deadline",
    [
        (MARGIN, "2026-12-21T12:30:00+08:00"),
        (JP, "2026-12-21T12:30:00+08:00"),
        (SPDR, "2026-12-21T12:30:00+08:00"),
        (IBIT, "2026-12-20T06:30:00+08:00"),
        (BITB, "2026-12-22T00:00:00+08:00"),
    ],
)
def test_fresh_receipt_cannot_extend_session_deadline(tmp_path, sid, deadline):
    end = datetime.fromisoformat(deadline).astimezone(UTC)
    before = end - timedelta(seconds=1)
    item = inspect(prepare(tmp_path, sid, before), before)
    assert item["status"] == "info" and item["evidence"]["estimatedThrough"] == deadline
    assert inspect(prepare(tmp_path, sid, end), end)["status"] == "warning"


def test_receipt_must_follow_native_close_and_expire_after_twelve_hours(tmp_path):
    close = datetime(2026, 12, 18, 21, tzinfo=UTC)
    before_close = prepare(tmp_path, SPDR, close + timedelta(minutes=4))
    assert inspect(before_close)["status"] == "warning"
    at_close = prepare(tmp_path, SPDR, close + timedelta(minutes=5))
    assert inspect(at_close)["status"] == "info"
    assert inspect(at_close, close + timedelta(hours=12, seconds=1))["status"] == "warning"


@pytest.mark.parametrize("sid", [MARGIN, VOL, IBIT, JP])
def test_missing_raw_or_dashboard_mismatch_preserves_warning(tmp_path, sid):
    case = prepare(tmp_path, sid)
    case[1]["latestValue"] = 12
    case[1]["observations"][-1]["value"] = 12
    assert inspect(case)["status"] == "warning"
    case = prepare(tmp_path, sid)
    case[2].write_bytes(b"")
    assert inspect(case)["status"] == "warning"
    case[2].unlink()
    assert inspect(case)["status"] == "warning"


@pytest.mark.parametrize(
    "patch",
    [
        dict(status="error"),
        dict(error="incomplete"),
        dict(records=0),
        dict(expectedObservationDate="2026-12-19"),
        dict(observationDate="2026-12-16"),
    ],
)
def test_margin_requires_successful_table_for_exact_period(tmp_path, patch):
    case = prepare(tmp_path, MARGIN)
    path = tmp_path / "public/v1/a-share/derivatives-refresh.json"
    report = json.loads(path.read_text())
    report["sources"][0].update(patch)
    write(path, report)
    assert inspect(case)["status"] == "warning"


def test_producer_errors_conflicts_and_invalid_receipts_never_qualify(tmp_path):
    case = prepare(tmp_path, VOL)
    for flag in (
        "upstreamFailed",
        "waitingForInputs",
        "reviewPending",
        "dateConflict",
        "valueConflict",
    ):
        assert inspect(case, **{flag: True})["status"] == "warning"
    case[2].write_bytes(gzip.compress(b"{}"))
    assert inspect(case)["status"] == "warning"
    for sid, options in [
        (VOL, dict(source_status="error")),
        (BITB, dict(source_status="failed")),
        (JP, dict(sourceSeriesId="2Y")),
        (SPDR, dict(sourceUrl="https://example.invalid")),
        (MARGIN, dict(qualityFlags=["upstream_missing_latest_session", "upstream_refresh_failed"])),
        (VOL, dict(qualityFlags=["upstream_cache_stale"])),
        (IBIT, dict(age=721)),
        (IBIT, dict(retrievedAt=(NOW + timedelta(seconds=1)).isoformat())),
        (SPDR, dict(age=61)),
        (BITB, dict(age=-1)),
        (JP, dict(unit="ratio")),
    ]:
        assert inspect(prepare(tmp_path, sid, **options))["status"] == "warning"
