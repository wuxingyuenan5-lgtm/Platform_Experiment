from decimal import Decimal

import httpx
import pytest

from app import research_etf_observation as etf


def primary():
    # Provider combines an omitted interval into the next bar.
    return [
        {"day": "2026-11-06 09:31:00", "close": "1.1", "amount": "3"},
        {"day": "2026-11-06 09:33:00", "close": "1.1", "amount": "10"},
    ]


def supplement(code="512050", market=1, day="2026-11-06"):
    return {
        "data": {
            "code": code,
            "market": market,
            "trends": [
                f"{day} {slot},0,1.1,0,0,0,{amount},0"
                for slot, amount in [("09:30", "1"), ("09:31", "2"), ("09:32", "4"), ("09:33", "6")]
            ],
        }
    }


def test_recovery_selects_a_complete_original_series_without_double_counting(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))

    def transport(request):
        return httpx.Response(
            200, json=primary() if request.url.host == "quotes.sina.cn" else supplement()
        )

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        symbol, rows, checked = etf.collect_minutes(client, "sh512050", "2026-11-06T01:34:00+00:00")
    assert symbol == "sh512050" and checked["recovered"]
    assert checked["primaryMissingTimes"] == ["09:32"] and checked["missingTimes"] == []
    assert rows[0]["amount"] == "3" and rows[-1]["amount"] == "6"
    assert sum((Decimal(r["amount"]) for r in rows), Decimal(0)) == 13
    assert len(list((tmp_path / "raw/research/etf-observation/sh512050").glob("*.json"))) == 2


@pytest.mark.parametrize(
    "fault", ["identity", "market", "date", "incomplete", "duplicate", "timeout"]
)
def test_failed_recovery_retains_known_bars_and_auditable_gaps(tmp_path, monkeypatch, fault):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))

    def transport(request):
        if request.url.host == "quotes.sina.cn":
            return httpx.Response(200, json=primary())
        if fault == "timeout":
            raise httpx.ReadTimeout("fixture timeout", request=request)
        body = supplement()
        if fault == "identity":
            body["data"]["code"] = "510300"
        if fault == "market":
            body["data"]["market"] = 0
        if fault == "date":
            body = supplement(day="2026-11-05")
        if fault == "incomplete":
            body["data"]["trends"].pop(2)
        if fault == "duplicate":
            body["data"]["trends"].append(body["data"]["trends"][-1])
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        _, rows, checked = etf.collect_minutes(client, "sh512050", "2026-11-06T01:34:00+00:00")
    assert rows == primary() and checked["recovered"] is False
    assert checked["missingTimes"] == ["09:32"] and checked.get("recoveryError")


def test_complete_primary_is_reused_without_extra_requests(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    calls = []

    def transport(request):
        calls.append(str(request.url))
        return httpx.Response(200, json=primary()[:1])

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        _, rows, checked = etf.collect_minutes(client, "sh512050", "2026-11-06T01:32:00+00:00")
    assert len(calls) == 1 and rows == primary()[:1] and checked["missingTimes"] == []


def test_opening_gap_is_detected_and_auction_absence_is_not_invented_zero():
    from app.research_etf_cumulative import MINUTES

    rows = [{"day": f"2026-11-06 {t}:00"} for t in MINUTES if t not in {"09:31", "14:58", "14:59"}]
    assert etf.minute_coverage(rows)["missingTimes"] == ["09:31"]


@pytest.mark.parametrize("symbol", ["sh510180", "sh512050"])
def test_trends_disconnect_uses_one_closed_cumulative_session(tmp_path, monkeypatch, symbol):
    from app.research_etf_cumulative import SLOTS
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))

    def transport(request):
        if request.url.host == "quotes.sina.cn":
            return httpx.Response(200, json=primary())
        if request.url.host == "push2his.eastmoney.com":
            raise httpx.RemoteProtocolError("closed", request=request)
        assert request.url.params["code"] == symbol
        items = ["0930 1 1 1"] + [f"{t.replace(':', '')} 1.2 5 {3+i*2}.01"
                                  for i, t in enumerate(SLOTS)] + ["1530 2 3 99999"]
        return httpx.Response(200, json={"data": {symbol: {"data": [
            {"date": "20261106", "data": items}]}}})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client:
        _, bars, check = etf.collect_minutes(client, symbol, "2026-11-06T05:10:02+00:00")
        assert check["intervalMinutes"] == 5 and check["recovered"]
        assert bars[0]["amount"] == "3.01" and len(bars) == 25
        assert bars[-1] == {"day": "2026-11-06 13:05:00", "close": "1.2", "amount": "2.00"}
        _, bars, check = etf.collect_minutes(client, symbol, "2026-11-06T08:30:00+00:00")
        assert len(bars) == 48 and check["through"] == "15:00"
        assert sum(Decimal(b["amount"]) for b in bars) == Decimal("97.01")


@pytest.mark.parametrize("items", [
    ["0935 2 3 100", "0940 2 3 99"], ["0940 2 3 100"],
    ["0935 2 3 100", "0935 2 3 101", "0940 2 3 102"],
])
def test_incomplete_or_decreasing_tencent_cash_cannot_replace_session(items):
    def transport(request):
        return httpx.Response(200, json={"data": {"sh510180": {"data": [
            {"date": "20261106", "data": items}]}}})

    with httpx.Client(transport=httpx.MockTransport(transport)) as client, pytest.raises(ValueError):
        etf._tencent_bars(client, "sh510180", "2026-11-06T01:41:00+00:00")


def test_complete_five_minute_buckets_preserve_auction_and_missing_slots():
    from app.research_etf_audit import _closed_amount
    from app.research_etf_cumulative import MINUTES

    day = "2026-12-21"
    rows = [{"day": f"{day} {s}:00", "close":"4.123", "amount":"1.001"} for s in MINUTES
            if s not in {"14:58", "14:59"}]
    checks = {"sh510300":dict(etf.minute_coverage(rows),sourceUrl="sina")}
    bars = etf.compact_session({"sh510300":rows},checks)
    assert len(bars["sh510300"]) == 48
    assert bars["sh510300"][24]["day"].endswith("13:05:00")
    assert bars["sh510300"][-1]["amount"] == "3.003"
    assert _closed_amount({"data":{"klines":bars}, "minuteCoverage":checks},
                          "sh510300",day) == Decimal("238.238")
    rows.pop(2)
    checks = {"sh510300":etf.minute_coverage(rows)}
    bars = etf.compact_session({"sh510300":rows},checks)
    assert checks["sh510300"]["missingTimes"] == ["09:35"]
    assert len(bars["sh510300"]) == 47
