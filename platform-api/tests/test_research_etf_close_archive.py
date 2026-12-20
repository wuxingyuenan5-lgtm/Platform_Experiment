"""Replaying an ETF close uses a single original receipt and no live requests."""

from datetime import UTC, datetime

import httpx
import pytest

from app import research_etf_native as native
from app import research_etf_observation as observation
from app.research_etf_audit import broad_etf_checks, minute_etf_check
from app.research_etf_cumulative import MINUTES
from app.research_local_data import read_local_json, write_local_json

DAY = "2024-11-05"
STAMP = "2024-11-05T08:10:00+00:00"
ETF = "sh510310"
OTHER = "sz159915"
PRIOR = {"date": "2024-11-04", "amount": "32000"}
HISTORY = f"history/research/etf-observation/{DAY}.json"


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: pytest.fail("archive replay must stay offline")
    )
    symbols = ("sh000300", ETF, OTHER)
    monkeypatch.setattr(observation, "LIVE_SYMBOLS", symbols)
    for symbol in symbols:
        write_local_json(native.ROOT + "market/" + symbol + ".json", {"rows": [PRIOR]})

    def save(*, fault=None):
        quotes = []
        for symbol in symbols:
            fields = [""] * 38
            fields[1:4] = ["沪深", symbol[2:], "3.03"]
            fields[30] = "20241105150000"
            fields[35:38] = ["3.03/100/30287", "100", "3"]
            if fault and symbol == ETF:
                fields[fault[0]] = fault[1]
            quotes.append(f'v_{symbol}="' + "~".join(fields) + '";')
        url = observation.QUOTE_SOURCE + ",".join(symbols)
        response = httpx.Response(
            200, request=httpx.Request("GET", url), content="\n".join(quotes).encode("gbk")
        )
        digest = observation._archive("quotes", response, STAMP)
        write_local_json(
            HISTORY, {"observationDate": DAY, "retrievedAt": STAMP, "quoteSha256": digest}
        )
        return digest

    return save


def test_replay_recovers_only_missing_close_preserving_exact_yuan_and_failure(archive):
    digest = archive()
    existing = {"rows": [PRIOR, {"date": DAY, "amount": "0"}]}
    write_local_json(native.ROOT + "market/" + OTHER + ".json", existing)
    assert native.repair_archived_basket_quotes(observation.LIVE_SYMBOLS, DAY) == {ETF}
    actual = native.read("market/" + ETF)
    assert actual["rows"][0] == PRIOR
    close = actual["rows"][1]
    assert close["amount"] == "30287" and close["volume"] == "10000"
    assert close["close"] == "3.03" and close["date"] == DAY
    assert close["sourceSha256"] == digest and close["retrievedAt"] == STAMP
    assert close["quoteObservedAt"] == "2024-11-05T15:00:00+08:00"
    assert native.read("market/" + OTHER) == existing
    assert native.read("market/sh000300") == {"rows": [PRIOR]}
    assert not native.repair_archived_basket_quotes([ETF], DAY)


@pytest.mark.parametrize(
    "fault",
    [
        (2, "510311"),
        (30, "20241105145959"),
        (30, "20241104150000"),
        (30, "20241105163000"),
        (35, "3.04/100/30287"),
        (35, "3.03/100/NaN"),
        (36, "101"),
        (37, "30287"),
    ],
)
def test_bad_member_does_not_override_prior_or_block_valid_peer(archive, fault):
    archive(fault=fault)
    assert native.repair_archived_basket_quotes([ETF, OTHER], DAY) == {OTHER}
    assert native.read("market/" + ETF) == {"rows": [PRIOR]}


@pytest.mark.parametrize("field", ["sourceUrl", "sha256", "body", "observedAt", "encoding"])
def test_tampered_quote_receipt_fails_closed(archive, field):
    digest = archive()
    path = f"raw/research/etf-observation/quotes/{digest}.json"
    write_local_json(path, {**read_local_json(path), field: "changed"})
    assert not native.repair_archived_basket_quotes([ETF], DAY)
    assert native.read("market/" + ETF) == {"rows": [PRIOR]}


def test_older_observation_requires_explicit_matching_receipt(archive):
    digest = archive()
    write_local_json(HISTORY, {"observationDate": DAY, "retrievedAt": STAMP})
    assert not native.repair_archived_basket_quotes([ETF], DAY)
    assert not native.repair_archived_basket_quotes([ETF], DAY, quote_sha256="../bad")
    assert native.repair_archived_basket_quotes([ETF], DAY, quote_sha256=digest) == {ETF}


def test_manual_repair_rebuilds_broad_data_and_preserves_primary_failure(archive):
    digest = archive()
    code = ETF[2:]
    now = datetime(2024, 11, 5, 9, tzinfo=UTC)
    state = {
        "catalog": [{"code": code, "name": "ETF", "symbol": ETF, "category": "沪深300"}],
        "sessions": [PRIOR["date"], DAY],
        "failures": [{"source": ETF, "error": "disconnected"}],
    }
    quality = {"catalogCodes": [code], "members": [{"code": code, "turnoverReady": False}]}
    shares = {day: {code: "100"} for day in state["sessions"]}
    write_local_json(native.ROOT + "shares.json", {"days": shares})
    write_local_json(
        native.ROOT + "funds/" + code + ".json", {"rows": [{"date": DAY, "flowYi": "0"}]}
    )
    result = native.maintain_broad_inputs("refresh", state, quality, now)
    assert "1 / 1" in result["message"]
    rows = broad_etf_checks(native.read("broad-quality"), now, state["sessions"])
    assert rows[-1]["status"] == "healthy"
    member = rows[1]
    assert member["status"] == "warning"
    assert member["evidence"]["sourceError"] == "disconnected"
    assert member["evidence"]["sourceSha256"] == digest
    assert member["evidence"]["sourceUrl"].startswith(native.TENCENT_DAILY_QUOTE)
    assert "push2his.eastmoney.com" in member["evidence"]["issueName"]


@pytest.fixture
def closed_basket(archive):
    digest = archive()
    members, coverage, klines = [], {}, {}
    url = native.TENCENT_DAILY_QUOTE + ",".join(observation.LIVE_SYMBOLS)
    for symbol in observation.LIVE_SYMBOLS:
        coverage[symbol] = {
            "date": DAY,
            "through": "15:00",
            "missingTimes": [],
            "sourceUrl": observation.MINUTE_SOURCE,
            "covered": 238,
            "expected": 238,
        }
        klines[symbol] = [
            {"day": f"{DAY} {slot}:00", "amount": "100", "close": "3.03"}
            for slot in MINUTES
            if slot not in {"14:58", "14:59"}
        ]
        klines[symbol][-1]["amount"] = "6587"  # 237 × 100 + 6,587 = 30,287 CNY
        if symbol != observation.LIVE_SYMBOLS[0]:
            members.append(
                {
                    "code": symbol[2:],
                    "name": symbol,
                    "sourceDate": DAY,
                    "expectedDate": DAY,
                    "turnoverReady": True,
                    "flowReady": True,
                    "sourceSha256": digest,
                    "sourceUrl": url,
                    "primarySourceUrl": native.DAILY_MARKET,
                    "sourceRetrievedAt": STAMP,
                    "sourceError": "disconnected",
                }
            )
    broad = {
        "updatedAt": STAMP,
        "sourceDate": DAY,
        "catalogCodes": [m["code"] for m in members],
        "members": members,
    }
    live = {
        "status": "stale",
        "error": "RemoteProtocolError",
        "observationDate": DAY,
        "observationTime": DAY + " 15:00:00",
        "minuteCoverage": coverage,
        "retrievedAt": STAMP,
        "attemptedAt": "2024-11-05T08:20:00Z",
        "data": {"klines": klines},
    }
    return broad, live, datetime(2024, 11, 5, 9, tzinfo=UTC)


def test_verified_alternate_close_compares_each_minute_sum_to_one_raw_receipt(
    closed_basket, monkeypatch
):
    from app import research_etf_audit as audit

    broad, live, now = closed_basket
    paths = []

    def read(path):
        paths.append(path)
        return read_local_json(path)

    monkeypatch.setattr(audit, "read_local_json", read)
    live["data"]["klines"][ETF][-1]["amount"] = "6617.287"  # exactly 0.1% higher
    live["data"]["klines"][OTHER][-1]["amount"] = "6617.288"
    checks = broad_etf_checks(broad, now, [DAY], minutes=live)
    assert len(paths) == 1
    first, second = checks[1:3]
    assert first["status"] == "info"
    assert first["evidence"]["reason"] == "verified_alternate_close"
    assert first["evidence"]["sourceError"] == "disconnected"
    assert first["evidence"]["dailyAmountYuan"] == "30287"
    assert first["evidence"]["minuteAmountYuan"] == "30317.287"
    assert second["status"] == "warning"
    assert second["evidence"]["reason"] == "daily_minute_turnover_mismatch"
    assert "issueKey" not in second["evidence"]
    live["data"]["klines"][OTHER][-1]["amount"] = "6587"
    checked = broad_etf_checks(broad, now, [DAY], minutes=live)
    assert checked[2]["status"] == "info"
    assert checked[2]["evidence"]["issueKey"] == first["evidence"]["issueKey"]
    assert checked[2]["evidence"]["issueName"] == first["evidence"]["issueName"]


@pytest.mark.parametrize(
    "fault", ["receipt", "late", "sha", "close", "amount", "slot", "flow", "date", "missing"]
)
def test_unverified_alternate_source_never_becomes_info(closed_basket, fault):
    broad, live, now = closed_basket
    first = broad["members"][0]
    if fault == "receipt":
        path = f"raw/research/etf-observation/quotes/{first['sourceSha256']}.json"
        write_local_json(path, {**read_local_json(path), "body": "changed"})
    elif fault == "late":
        live["retrievedAt"] = "2024-11-05T08:12:00Z"
    elif fault == "sha":
        first["sourceSha256"] = None
    elif fault == "close":
        live["data"]["klines"][ETF][-1]["close"] = "3.04"
    elif fault == "amount":
        live["data"]["klines"][ETF][1]["amount"] = "NaN"
    elif fault == "slot":
        live["data"]["klines"][ETF].pop(5)
    elif fault == "flow":
        first["flowReady"] = False
    elif fault == "date":
        first["sourceDate"] = "2024-11-04"
    else:
        live = None
    assert broad_etf_checks(broad, now, [DAY], minutes=live)[1]["status"] == "warning"


def test_retained_complete_close_requires_an_off_hours_transport_failure(closed_basket):
    _, live, now = closed_basket
    item = minute_etf_check(live, now, [DAY])
    assert item["status"] == "info" and item["evidence"]["reason"] == "verified_closed_minutes"
    assert item["evidence"]["lastAttemptAt"] == live["attemptedAt"]
    assert item["evidence"]["sourceError"] == live["error"]
    next_day = datetime(2024, 11, 6, 2, tzinfo=UTC)
    assert minute_etf_check(live, next_day, [DAY, "2024-11-06"])["status"] == "warning"
    for overrides in (
        {"error": "ValueError"},
        {"attemptedAt": None},
        {"attemptedAt": "2024-11-05T09:01:00Z"},
        {"retrievedAt": "2024-11-05T06:58:00Z", "attemptedAt": "2024-11-05T06:59:00Z"},
        {"observationTime": DAY + " 14:57:00"},
    ):
        assert minute_etf_check({**live, **overrides}, now, [DAY])["status"] == "warning"
    live["data"]["klines"][ETF].pop(2)
    assert minute_etf_check(live, now, [DAY])["status"] == "warning"
