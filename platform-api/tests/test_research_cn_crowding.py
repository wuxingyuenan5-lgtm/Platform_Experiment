from decimal import Decimal
from datetime import UTC, date, datetime, timedelta
import asyncio
import json
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.research_cn_crowding import (
    parse_flow,
    parse_industry_weekly,
    parse_turnover,
    report_count,
    seasonal_reports,
)


def test_public_industry_weekly_share_units_and_missing_values():
    rows = [
        {
            "date": "2026-10-30",
            "amountCongestion": "0.12",
            "turnoverRateF": "2.5",
            "indexClose": "1234.5",
        },
        {"date": "2026-11-05", "indexClose": "1200"},
    ]
    result = parse_industry_weekly({"data": rows})
    assert result[0]["amount"] == Decimal(12)
    assert result[0]["turnover"] == Decimal("2.5")
    assert result[1]["amount"] is None
    with pytest.raises(ValueError, match="industry_share"):
        parse_industry_weekly({"data": [{**rows[0], "amountCongestion": "12"}]})


def test_industry_weekly_preserves_and_retries_only_failed_industries(monkeypatch, tmp_path):
    from app import research_cn_crowding as crowding
    from app.research_equity_sources import publish_artifact

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    catalogue = [{"code": f"{801010 + i * 10}.SI", "name": str(i)} for i in range(31)]
    failed = catalogue[-2]["code"]
    recovered = catalogue[-1]["code"]
    publish_artifact("cn-monitor", {"sources": {"industry": {"data": catalogue}}})
    previous = [{"date": "2021-12-31", "amount": "8"}]
    publish_artifact("cn-crowding-industry", {
        "data": [{**catalogue[-2], "history": previous}],
    })
    points = [
        {"date": (date(2022, 1, 7) + timedelta(weeks=i)).isoformat(), "amountCongestion": "0.12"}
        for i in range(104)
    ]
    cache = tmp_path / "raw/equity/crowding_industry_cache" / datetime.now(UTC).astimezone(
        ZoneInfo("Asia/Shanghai")
    ).date().isoformat()
    cache.mkdir(parents=True)
    for item in catalogue[:-2]:
        (cache / (item["code"] + ".json")).write_text(json.dumps({"data": points}))

    requests = []
    fail_current = True

    def transport(request):
        if request.url.path.startswith("/stockdata/"):
            return httpx.Response(200, text='<meta name="_csrf" content="test">')
        code = request.url.params["industryCode"]
        requests.append(code)
        if code == failed and fail_current:
            return httpx.Response(503)
        return httpx.Response(200, json={"data": points})

    client = httpx.AsyncClient
    monkeypatch.setattr(crowding.httpx, "AsyncClient", lambda **_: client(
        transport=httpx.MockTransport(transport),
    ))

    async def no_wait(_):
        return None

    monkeypatch.setattr(crowding, "asyncio", SimpleNamespace(sleep=no_wait))
    partial = asyncio.run(crowding.collect_industry_crowding(force=True))
    assert requests == [failed, recovered]
    assert partial["status"] == "partial"
    assert len(partial["data"]) == 31
    assert partial["failedIndustries"] == {failed: "http_503"}
    assert partial["data"][-2]["history"] == previous
    assert partial["data"][-1]["history"][-1]["date"] == points[-1]["date"]

    fail_current = False
    ready = asyncio.run(crowding.collect_industry_crowding(force=True))
    assert requests == [failed, recovered, failed]
    assert ready["status"] == "ready"
    assert len(ready["data"][-2]["history"]) == 105


def test_turnover_preserves_gaps_and_rejects_duplicate_dates():
    rows = [
        {"tradeDate": "2026-01-05", "turnover1d": "0", "hs300Close": "4000"},
        {"tradeDate": "2026-01-06", "hs300Close": "4010"},
    ]
    result = parse_turnover({"data": rows})
    assert result[0]["value"] == Decimal(0)
    assert result[1]["value"] is None
    with pytest.raises(ValueError, match="duplicate"):
        parse_turnover({"data": rows + rows[:1]})


def test_fundflow_converts_yuan_without_losing_sign_or_decimals():
    line = ",".join(["2026-01-05", "-123456789.12"] + ["0"] * 13)
    assert parse_flow({"data": {"klines": [line]}})[0]["value"] == Decimal("-1.2345678912")
    with pytest.raises(ValueError, match="schema"):
        parse_flow({"data": {"klines": ["2026-01-05,1"]}})


def test_rating_count_uses_verified_total_not_returned_page_size():
    raw = {"hits": 719, "data": [{"emRatingCode": "007", "publishDate": "2026-10-30 00:00:00"}]}
    assert report_count(raw, "007", "2026-10-26", "2026-11-01") == 719
    with pytest.raises(ValueError, match="filter"):
        report_count(raw, "006", "2026-10-26", "2026-11-01")
    with pytest.raises(ValueError, match="empty"):
        report_count({"hits": 719, "data": []}, "007", "2026-10-26", "2026-11-01")
    assert report_count({"hits": 0, "data": []}, "007", "2026-10-26", "2026-11-01") == 0


def test_seasonality_requires_three_matching_iso_weeks_and_excludes_partial():
    rows = [
        {"date": day, "count": count, "partial": False}
        for day, count in [
            ("2021-01-10", 30),
            ("2022-01-09", 60),
            ("2023-01-08", 90),
            ("2024-01-07", 100),
        ]
    ]
    result = seasonal_reports(rows)
    assert result[2]["value"] is None
    assert Decimal(result[3]["baseline"]) == 60
    assert Decimal(result[3]["value"]) == 40
    rows[0]["partial"] = True
    assert seasonal_reports(rows)[3]["value"] is None
    assert seasonal_reports([{"date": "2027-01-03", "count": 10}])[0]["value"] is None
