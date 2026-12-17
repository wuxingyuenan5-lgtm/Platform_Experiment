from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app import research_provider_market_detail as market_detail
from app.research_provider_errors import ResearchProviderError
from app.research_provider_market_detail import MarketDetailProvider

pytestmark = pytest.mark.unit


def test_table_projection_preserves_quotes_sources_and_full_snapshot():
    snapshot = market_detail.MarketDetailResponse.model_validate(_payload())
    snapshot.rows[0].spark_90d = [Decimal("1.2300"), Decimal("1.2400")]
    snapshot.rows[0].spark_360d = [Decimal("1.1400"), Decimal("1.2400")]
    snapshot.rows[0].history = [{"date": "2026-08-31", "value": "1.2400"}]
    full = snapshot.model_dump(mode="json")
    table = snapshot.for_table()
    expected = snapshot.model_dump(mode="json")
    expected["rows"][0]["history"] = []
    assert table.model_dump(mode="json") == expected
    assert snapshot.model_dump(mode="json") == full
    assert table.rows[0] is not snapshot.rows[0]


def test_spark_360d_requires_calendar_coverage_and_keeps_only_observed_dates():
    start = date(2025, 1, 1)
    points = [
        ((start + timedelta(days=offset)).isoformat(), Decimal(offset))
        for offset in range(0, 401, 2)
    ]
    assert market_detail._market_row("test", points).spark_360d == [
        Decimal(offset) for offset in range(42, 401, 2)
    ]
    assert market_detail._market_row("test", points[-150:]).spark_360d == []


def test_market_detail_route_keeps_full_history_by_default_and_projects_table(monkeypatch):
    from fastapi import Response

    from app import research_routes

    snapshot = market_detail.MarketDetailResponse.model_validate(_payload())
    snapshot.rows[0].history = [{"date": "2026-08-31", "value": "1.2400"}]

    async def get(_):
        return snapshot

    monkeypatch.setattr(research_routes._market_detail_provider, "get", get)

    async def run():
        full = await research_routes.market_detail("macro", Response(), None, True)
        table = await research_routes.market_detail("macro", Response(), None, False)
        assert full.rows[0].history == snapshot.rows[0].history
        assert table.rows[0].history == []
        assert table.rows[0].close == full.rows[0].close

    asyncio.run(run())


def test_yahoo_open_bar_preserves_quote_time_but_excludes_it_from_comparison(monkeypatch):
    from datetime import UTC, datetime, timedelta

    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    timestamps = [int((today - timedelta(days=n)).timestamp()) for n in (2, 1, 0)]
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": timestamps,
                    "meta": {
                        "exchangeTimezoneName": "UTC",
                        "currency": "USD",
                        "instrumentType": "CRYPTOCURRENCY",
                        "regularMarketTime": timestamps[-1] + 60,
                    },
                    "indicators": {"quote": [{"close": [10, 11, 99]}]},
                }
            ]
        }
    }
    monkeypatch.setattr(
        market_detail.httpx, "AsyncClient", lambda **kwargs: _Client(payload, **kwargs)
    )
    result = asyncio.run(
        MarketDetailProvider(timeout_seconds=1, user_agent="test")._get_live_market_detail("crypto")
    )
    btc = next(row for row in result.rows if row.id == "crypto-btc-row")
    assert btc.close == 99 and btc.price_kind == "intraday"
    assert btc.currency == "USD" and "T00:01:00" in btc.as_of
    assert [point["value"] for point in btc.history] == ["10", "11"]
    assert "unfinished_daily_bar" in btc.quality_flags


@pytest.mark.parametrize("minute_offset, native_prior", [(0, None), (0, 12), (-60, 12), (60, 12)])
def test_crypto_daily_gap_only_uses_exact_completed_utc_minute(
    monkeypatch, minute_offset, native_prior
):
    from datetime import UTC, datetime

    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    end = int(midnight.timestamp())
    missing_day = (midnight.date() - timedelta(days=1)).isoformat()
    prior_day = (midnight.date() - timedelta(days=2)).isoformat()
    date_before_prior = (midnight.date() - timedelta(days=3)).isoformat()
    source = market_detail.YAHOO_UTC_MINUTE_CLOSE
    previous = market_detail._market_row("crypto-btc-row", [(prior_day, Decimal("11"))])
    previous.symbol = "BTC-USD"
    previous.history = [{"date": prior_day, "value": "11", "closeSource": source}]
    previous = market_detail.MarketDetailResponse(
        market_id="crypto", status="ready", rows=[previous]
    )
    meta = {"symbol": "BTC-USD", "instrumentType": "CRYPTOCURRENCY", "exchangeTimezoneName": "UTC"}
    calls = []

    class Client(_Client):
        async def get(self, _url, *, params, **_kwargs):
            calls.append(params)
            if params["interval"] == "1d":
                result = {
                    "meta": {**meta, "dataGranularity": "1d"},
                    "timestamp": [end - 3 * 86400, end - 2 * 86400, end - 86400, end],
                    "indicators": {"quote": [{"close": [10, native_prior, None, 99]}]},
                }
            else:
                result = {
                    "meta": {**meta, "dataGranularity": "1m"},
                    "timestamp": [end - 60 + minute_offset],
                    "indicators": {"quote": [{"close": [14], "volume": [900]}]},
                }
            return _Response({"chart": {"result": [result]}})

    monkeypatch.setitem(market_detail.MARKET_SYMBOLS, "crypto", {"crypto-btc-row": "BTC-USD"})
    monkeypatch.setattr(market_detail.httpx, "AsyncClient", lambda **kwargs: Client({}, **kwargs))
    monkeypatch.setattr(market_detail, "_crypto_cap_rows", lambda: [])
    snapshot = asyncio.run(
        MarketDetailProvider(timeout_seconds=1, user_agent="test")._get_live_market_detail(
            "crypto", previous=previous
        )
    )
    btc = snapshot.rows[0]
    assert calls[1]["period1"] == end - 60 and calls[1]["period2"] == end
    assert btc.close == 99 and btc.price_kind == "intraday"
    assert btc.closed_volume is None
    assert btc.history[0] == {"date": date_before_prior, "value": "10"}
    assert btc.history[1] == (
        {"date": prior_day, "value": "12"} if native_prior else previous.rows[0].history[0]
    )
    if minute_offset == 0:
        assert btc.status == "ready"
        assert btc.history[-1] == {"date": missing_day, "value": "14", "closeSource": source}
    else:
        assert btc.status == "partial"
        assert btc.history[-1]["date"] == prior_day


class _Response:
    def __init__(self, payload: Any) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self._payload


class _Client:
    def __init__(self, payload: Any, **_: Any) -> None:
        self._payload = payload

    async def __aenter__(self) -> _Client:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def get(self, _url: str, **_kwargs: Any) -> _Response:
        return _Response(self._payload)


@pytest.mark.parametrize(
    "hour, daily_close, latest_quote, expected_close, expected_volume, expected_status",
    [
        (22, 112, 107, 112, 400, "ready"),
        (22, 112, None, 112, 400, "ready"),
        (22, None, 107, 100, 300, "partial"),
        (16, 112, 107, 100, 300, "ready"),
    ],
)
def test_yahoo_futures_history_separates_native_daily_close_from_quotes(
    monkeypatch, hour, daily_close, latest_quote, expected_close, expected_volume, expected_status
):
    timezone = ZoneInfo("America/New_York")
    day = datetime(2026, 12, 10, tzinfo=timezone)
    previous = day - timedelta(days=1)
    quote_at = day.replace(hour=hour, minute=20)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return day.replace(hour=hour, minute=30).astimezone(tz)

    timestamps = [int(previous.timestamp()), int(day.timestamp())]
    closes = [100, daily_close]
    volumes = [300, 400]
    if latest_quote is not None:
        timestamps.append(int(quote_at.timestamp()))
        closes.append(latest_quote)
        volumes.append(17)
    payload = {"chart": {"result": [{
        "timestamp": timestamps,
        "meta": {
            "exchangeTimezoneName": timezone.key,
            "instrumentType": "FUTURE",
            "dataGranularity": "1d",
            "regularMarketTime": int(quote_at.timestamp()),
            "currentTradingPeriod": {
                "regular": {"end": int(day.replace(hour=23, minute=59).timestamp())}
            },
        },
        "indicators": {"quote": [{"close": closes, "volume": volumes}]},
    }]}}
    monkeypatch.setattr(market_detail, "datetime", Clock)
    monkeypatch.setitem(market_detail.MARKET_SYMBOLS, "gold", {"gold-xau-row": "GC=F"})
    monkeypatch.setattr(
        market_detail.httpx, "AsyncClient", lambda **kwargs: _Client(payload, **kwargs)
    )
    provider = MarketDetailProvider(timeout_seconds=1, user_agent="test")
    result = asyncio.run(provider._get_live_market_detail("gold"))
    row = result.rows[0]
    assert row.close == Decimal(latest_quote if latest_quote is not None else daily_close)
    assert row.price_kind == ("intraday" if latest_quote is not None else "close")
    assert row.status == expected_status
    assert row.history[-1] == {
        "date": (day if expected_close == 112 else previous).date().isoformat(),
        "value": str(expected_close),
    }
    assert row.closed_volume == expected_volume
    assert row.closed_volume_date == row.history[-1]["date"]


def _payload() -> dict[str, Any]:
    return {
        "schemaVersion": "1.0",
        "marketId": "macro",
        "status": "ready",
        "asOf": "2026-08-31",
        "retrievedAt": "2026-09-01T06:37:19Z",
        "rows": [
            {
                "id": "macro-us10y",
                "name": "美国 10Y",
                "symbol": "US10Y",
                "status": "ready",
                "unit": "percent",
                "changeUnit": "basis_points",
                "frequency": "daily_business_day",
                "timezone": "America/New_York",
                "observationDate": "2026-08-31",
                "asOf": "2026-08-31",
                "source": "us_treasury",
                "methodologyVersion": "market_detail_windows_v1",
                "qualityFlags": ["insufficient_52w_history"],
                "close": 4.75,
                "change1d": 2,
                "change1w": 5,
                "change1m": 0,
                "changeQtd": 31,
                "changeYtd": None,
                "change1y": None,
                "high52w": None,
                "distance52wHigh": None,
                "spark30d": [4.7, 4.75],
            }
        ],
    }


def test_provider_preserves_decimal_and_unavailable_values(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(market_detail, "read_local_json", lambda _path: _payload())
    provider = MarketDetailProvider(timeout_seconds=5, user_agent="test")

    contract = asyncio.run(provider.get("macro"))

    assert str(contract.rows[0].close) == "4.75"
    assert str(contract.rows[0].change_1d) == "2"
    assert contract.rows[0].change_ytd is None


def test_provider_does_not_enable_deferred_market():
    provider = MarketDetailProvider(timeout_seconds=5, user_agent="test")

    with pytest.raises(ResearchProviderError, match="market_detail_not_enabled"):
        asyncio.run(provider.get("unsupported"))


def test_gold_provider_builds_real_90_day_series_and_ratio(monkeypatch: pytest.MonkeyPatch):
    yahoo_payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [1_700_000_000 + day * 86_400 for day in range(100)],
                    "indicators": {"quote": [{"close": [100 + day for day in range(100)]}]},
                }
            ]
        }
    }
    monkeypatch.setattr(
        market_detail.httpx,
        "AsyncClient",
        lambda **kwargs: _Client(yahoo_payload, **kwargs),
    )
    provider = MarketDetailProvider(timeout_seconds=5, user_agent="test")

    contract = asyncio.run(provider._get_live_market_detail("gold"))

    assert contract.status == "partial"
    assert {"gold-xau-row", "gold-ratio-row", "gold-zijin", "gold-tongling"} <= {
        row.id for row in contract.rows
    }
    assert not any(row.id.endswith("-source") for row in contract.rows)
    assert all(len(row.spark_90d) == 90 for row in contract.rows if row.sample_size is None)
    ratio = next(row for row in contract.rows if row.id == "gold-ratio-row")
    assert ratio.spark_90d[-1] == Decimal("1")
    gold = next(row for row in contract.rows if row.id == "gold-xau-row")
    assert gold.close == Decimal("199")
    assert gold.change_1d == (Decimal("199") / Decimal("198") - 1) * Decimal("100")
    assert gold.change_1w is not None
    assert gold.change_1m is not None
    assert gold.change_qtd is not None
    assert gold.change_ytd is not None
    assert gold.high_52w is None


def test_live_provider_fails_closed_when_every_symbol_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(
        market_detail.httpx,
        "AsyncClient",
        lambda **kwargs: _Client({"chart": {"result": []}}, **kwargs),
    )
    provider = MarketDetailProvider(timeout_seconds=5, user_agent="test")

    with pytest.raises(ResearchProviderError, match="market_detail_no_live_rows"):
        asyncio.run(provider._get_live_market_detail("crypto"))


def test_crypto_provider_includes_hype_series():
    assert market_detail.CRYPTO_YAHOO_SYMBOLS["crypto-hype-row"] == "HYPE32196-USD"


def test_breadth_excludes_wrong_date_and_insufficient_history():
    from datetime import date, timedelta

    today = date.today() - timedelta(days=2)
    points = [((today - timedelta(days=209 - i)).isoformat(), Decimal(i + 1)) for i in range(210)]
    series = {key: points for key in market_detail.BREADTH_POOLS["crypto"]}
    series["crypto-eth-row"] = points[:-1]
    series["crypto-sol-row"] = points[-30:]
    result = market_detail._breadth_rows("crypto", series)
    assert [row.sample_size for row in result] == [6, 5, 5]
    assert all(row.expected_sample_size == 7 and row.status == "partial" for row in result)
    assert all(row.close == 100 for row in result)
    assert all(row.observation_date == today.isoformat() for row in result)
    assert market_detail._breadth_rows("us", series) == []


def test_breadth_equality_is_not_above_and_no_history_is_missing():
    from datetime import date, timedelta

    points = [((date.today() - timedelta(days=21 - i)).isoformat(), Decimal(10)) for i in range(20)]
    rows = market_detail._breadth_rows("gold", {"gold-xau-row": points})
    assert rows[0].close == 0
    assert rows[1].close is None and rows[1].status == "no_data"


def test_cboe_reader_preserves_source_and_does_not_refresh_old_data(monkeypatch):
    def document(path):
        symbol = path.rsplit("/", 1)[1].split(".")[0]
        return dict(
            seriesId=symbol,
            observations=[dict(date="2026-01-01", value="36.020000")],
            source="Cboe Global Indices",
            sourceUrl="https://cdn-api.cboe.com/",
            timezone="America/New_York",
            frequency="daily_business_day",
            status="ready",
            retrievedAt="2026-01-02T00:00:00Z",
        )

    monkeypatch.setattr(market_detail, "read_local_json", document)
    rows = market_detail._cboe_rows()
    assert len(rows) == 2
    assert rows[0].close == Decimal("36.020000")
    assert all(row.status == "stale" and row.source == "Cboe Global Indices" for row in rows)
    monkeypatch.setattr(market_detail, "read_local_json", lambda _: {})
    assert market_detail._cboe_rows() == []


def test_cboe_survives_independent_yahoo_outage(monkeypatch):
    monkeypatch.setattr(market_detail.httpx, "AsyncClient", lambda **kwargs: _Client({}, **kwargs))
    row = market_detail._market_row("us-dspx", [("2026-10-09", Decimal("36.02"))])
    row.source = "Cboe Global Indices"
    row.symbol = "DSPX"
    monkeypatch.setattr(market_detail, "_cboe_rows", lambda: [row])
    provider = MarketDetailProvider(timeout_seconds=5, user_agent="test")
    snapshot = asyncio.run(provider._get_live_market_detail("us"))
    assert snapshot.status == "partial"
    assert snapshot.rows[0].close == Decimal("36.02")
    assert snapshot.rows[0].source == "Cboe Global Indices"


def test_breadth_does_not_count_open_utc_day():
    from datetime import UTC, datetime, timedelta

    today = datetime.now(UTC).date()
    points = [((today - timedelta(days=20 - i)).isoformat(), Decimal(10)) for i in range(21)]
    points[-1] = (today.isoformat(), Decimal(100))
    rows = market_detail._breadth_rows("crypto", {"crypto-btc-row": points})
    assert rows[0].close == 0
    assert rows[0].observation_date == (today - timedelta(days=1)).isoformat()


@pytest.mark.parametrize(
    "offset,crypto,expected",
    [(0, False, True), (-1, False, False), (61, False, False), (0, True, False)],
)
def test_missing_daily_candle_only_admits_matching_completed_regular_close(
    offset, crypto, expected
):
    from datetime import UTC, datetime, timedelta

    end = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    stamp = int(end.timestamp())
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [stamp - 86400, stamp],
                    "meta": {
                        "exchangeTimezoneName": "UTC",
                        "instrumentType": "CRYPTOCURRENCY" if crypto else "ETF",
                        "regularMarketTime": stamp + offset,
                        "regularMarketPrice": 123.45,
                        "currentTradingPeriod": {"regular": {"end": stamp}},
                    },
                    "indicators": {"quote": [{"close": [120, None]}]},
                }
            ]
        }
    }
    result = asyncio.run(
        MarketDetailProvider(timeout_seconds=1, user_agent="test")._fetch_yahoo_history(
            _Client(payload), "spy", "SPY"
        )
    )
    assert (result[1][-1][1] == Decimal("123.45")) == expected
    assert bool(result[3]["quote_quality_flags"]) == expected


def test_yahoo_completed_volume_matches_close_and_uses_prior_twenty_average():
    from datetime import UTC, datetime, timedelta

    latest = datetime.now(UTC).replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(days=1)
    timestamps = [
        int((latest - timedelta(days=offset)).timestamp()) for offset in range(21, -1, -1)
    ]
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": timestamps,
                    "meta": {
                        "exchangeTimezoneName": "UTC",
                        "regularMarketTime": timestamps[-1],
                        "currentTradingPeriod": {"regular": {"end": timestamps[-1]}},
                    },
                    "indicators": {
                        "quote": [
                            {
                                "close": list(range(100, 122)),
                                "volume": list(range(1000, 1022)),
                            }
                        ]
                    },
                }
            ]
        }
    }
    result = asyncio.run(
        MarketDetailProvider(timeout_seconds=1, user_agent="test")._fetch_yahoo_history(
            _Client(payload), "spy", "SPY"
        )
    )
    metadata = result[3]
    assert metadata["closed_volume"] == Decimal("1021")
    assert metadata["closed_volume_date"] == latest.date().isoformat()
    assert metadata["volume_average20"] == Decimal("1010.5")
    assert metadata["volume_20_total"] == Decimal("20210")

    bars = payload["chart"]["result"][0]["indicators"]["quote"][0]
    bars["volume"][-7] = None
    provider = MarketDetailProvider(timeout_seconds=1, user_agent="test")
    incomplete = asyncio.run(provider._fetch_yahoo_history(_Client(payload), "spy", "SPY"))[3]
    assert incomplete["closed_volume"] == Decimal("1021")
    assert incomplete["volume_average20"] is None
    bars["volume"][-1] = None
    missing = asyncio.run(provider._fetch_yahoo_history(_Client(payload), "spy", "SPY"))[3]
    assert missing["closed_volume_date"] is None
    assert missing["closed_volume"] is None


def test_yahoo_zero_or_missing_volume_is_not_published():
    from datetime import UTC, datetime, timedelta

    day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [int(day.timestamp())],
                    "meta": {
                        "exchangeTimezoneName": "UTC",
                        "regularMarketTime": int(day.timestamp()),
                        "currentTradingPeriod": {"regular": {"end": int(day.timestamp())}},
                    },
                    "indicators": {"quote": [{"close": [100], "volume": [0]}]},
                }
            ]
        }
    }
    result = asyncio.run(
        MarketDetailProvider(timeout_seconds=1, user_agent="test")._fetch_yahoo_history(
            _Client(payload), "spy", "SPY"
        )
    )
    assert result[3]["closed_volume"] is None
    assert result[3]["closed_volume_date"] is None
