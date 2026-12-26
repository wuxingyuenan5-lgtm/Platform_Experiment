from datetime import date, timedelta

import httpx
import pytest

from app import research_limit_prices as prices
from app.research_limit_intraday import get_limit_minutes
from app.research_provider_errors import ResearchProviderError


def test_eastmoney_kline_window_units_and_session():
    end = date(2026, 12, 8)
    data = [
        [str(end - timedelta(days=n)), "5.1", "5.2", "5.5", "5", "34", "17680", "1.5", "1.23"]
        for n in reversed(range(180))
    ]
    rows = prices._daily_rows(data, end.isoformat())
    assert len(rows) == 120
    assert (rows[0]["ma60"], rows[-1]["volume"], rows[-1]["amount"], rows[-1]["pct"]) == (
        5.2,
        34,
        17680,
        1.23,
    )
    assert prices._daily_rows(data[:-1], end.isoformat()) == []
    with pytest.raises(ValueError):
        prices._daily_rows(data, "2026-12-07")


def test_fetch_day_requires_eastmoney_forward_adjustment_and_matching_identity(monkeypatch, tmp_path):
    from app.research_etf_native import DAILY_MARKET

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    request_count = 0

    async def quote(self, url, *, params):
        nonlocal request_count
        request_count += 1
        assert url == DAILY_MARKET
        assert params["secid"] == "0.002045"
        assert params["klt"] == "101" and params["fqt"] == "1"
        assert params["end"] == "20261221"
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={"data": {
                "market": 0, "code": "000573" if request_count == 1 else "002045",
                "klines": ["2026-12-21,14.01,14.81,14.81,14.00,100,148100,6,10.03,1.35,2"],
            }},
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", quote)
    with pytest.raises(ResearchProviderError):
        prices.get_limit_prices("2026-12-21", "002045")
    result = prices.get_limit_prices("2026-12-21", "002045")
    assert (result["source"], result["adjustment"]) == ("东方财富", "forward")
    assert result["rows"][-1]["close"] == 14.81
    assert prices.get_limit_prices("2026-12-21", "002045") == result
    assert request_count == 2


def test_minute_date_and_column_order():
    lines = ["2026-12-07 15:00,5,5,5,5,330,165000,5", "2026-12-08 09:30,5.1,5.2,5.2,5,20,10200,5.1"]
    assert prices._minute_rows(lines, "2026-12-08") == [
        dict(time="09:30", price=5.2, volume=20, average=5.1)
    ]
    assert prices._minute_rows(lines, "2026-12-09") == []
    with pytest.raises(ValueError):
        prices._minute_rows(lines * 2, "2026-12-08")


def test_failed_daily_chart_keeps_dated_minute_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    calls = []

    async def fetch(day, code, kind):
        calls.append(kind)
        if kind == "day":
            raise httpx.RemoteProtocolError("no response")
        return dict(date=day, code=code, rows=[dict(price=5.2)] if day == "2026-12-08" else [])

    monkeypatch.setattr(prices, "_fetch_chart", fetch)
    args = ("2026-12-08", "600001")
    data = get_limit_minutes(*args)
    with pytest.raises(ResearchProviderError):
        prices.get_limit_prices(*args)
    assert get_limit_minutes(*args) == data
    for _ in range(2):
        assert not get_limit_minutes("2026-12-07", args[1])["rows"]
    assert calls == ["min", "day", "min", "min"]
