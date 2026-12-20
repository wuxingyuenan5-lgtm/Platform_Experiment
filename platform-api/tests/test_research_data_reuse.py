"""Exercise the normal readers and scheduled refresh with an isolated archive."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import pytest

from app import financial_ai_routes as ai
from app import research_a_share_repository as repo
from app import research_equity_sources as equity
from app import research_market_detail_refresh as refresh
from app import research_overseas_refresh as overseas
from app import research_overseas_repository as snapshots
from app import research_provider_market_detail as market
from app import research_provider_overseas as provider
from app import research_service as service
from app.auth import Principal
from app.database import initialize_database
from app.research_cache import LastKnownGoodResearchCache
from app.research_local_data import write_local_json

pytestmark = pytest.mark.integration


@pytest.fixture
def archive(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    initialize_database()
    monkeypatch.setattr(refresh, "RESEARCH_DB_WRITE_LOCK", asyncio.Lock())
    monkeypatch.setattr(refresh, "_LOCK", asyncio.Lock())
    monkeypatch.setattr(service, "_STOCK_LOCKS", {})
    monkeypatch.setattr(
        service,
        "_STOCK_CACHE",
        LastKnownGoodResearchCache(ttl=timedelta(minutes=15), is_meaningful=bool),
    )
    repo.start_refresh("fixture", None)


def test_equity_uses_macro_archive_keeps_prefix_and_respects_revisions(archive):
    specs = {s["id"]: s for s in equity.source_specs()}
    assert {k for k, s in specs.items() if s.get("kind", "").endswith("_archive")} == {
        "cn_ppi",
        "cn_retail",
        "cn_gdp",
        "us_credit",
        "us_real_yield",
        "us_price_ndx",
        "us_price_dow",
    }
    spec = specs["us_credit"]
    source = "public/v1/macro/series/us_hy_oas.json"
    doc = {
        "seriesId": "us_hy_oas",
        "source": "fred",
        "sourceSeriesId": "BAMLH0A0HYM2",
        "sourceUrl": spec["url"],
        "status": "ready",
        "retrievedAt": "2025-01-10T03:00:00Z",
        "frequency": "daily_business_day",
        "unit": "percent",
        "observations": [
            {"date": "2025-01-07", "value": 0},
            {"date": "2025-01-08", "value": None},
            {"date": "2025-01-09", "value": "3.71"},
        ],
    }
    prefix = {"date": "2025-01-06", "value": "3.51"}
    equity.publish_artifact(
        "sources/us_credit",
        {
            "rows": [prefix, {"date": "2025-01-08", "value": "3.3"}],
            "rawSha256": "outdated",
        },
    )
    write_local_json(source, doc)
    result = asyncio.run(equity.collect_one(None, spec, force=True))
    assert result["status"] == "ready" and "rawSha256" not in result
    assert result["fetchedAt"] == doc["retrievedAt"]
    assert result["rows"] == [
        prefix,
        {"date": "2025-01-07", "value": "0"},
        {"date": "2025-01-09", "value": "3.71"},
    ]
    for changed in (
        {"sourceSeriesId": "DFII10"},
        {"unit": "bps"},
        {"isStale": True},
        {"observations": doc["observations"][:1]},
    ):
        write_local_json(source, {**doc, **changed})
        stale = asyncio.run(equity.collect_one(None, spec))
        assert stale["status"] == "stale" and stale["rows"] == result["rows"]
        assert stale["fetchedAt"] == doc["retrievedAt"]
    assert asyncio.run(equity.collect_one(None, specs["cn_ppi"]))["status"] == "error"


def test_retail_period_and_gdp_not_confused_with_growth(archive):
    specs = {s["id"]: s for s in equity.source_specs()}
    for key, period, day, unit in (
        ("cn_retail", "1—2月合计", "2025-02-01", "percent"),
        ("cn_gdp", "2025年第1-3季度", "2025-09-01", "cny_100million"),
    ):
        spec = specs[key]
        path = f"public/v1/macro/series/{spec['archive']}.json"
        doc = {
            "seriesId": spec["archive"],
            "status": "ready",
            "unit": unit,
            "retrievedAt": "2025-12-10T03:00:00Z",
            "sourceUrl": spec["url"] + "?reportName=" + spec["report"],
            "frequency": "monthly" if key == "cn_retail" else "quarterly",
            "observations": [{"date": day, "value": 1.5}],
        }
        write_local_json(path, doc)
        result = asyncio.run(equity.collect_one(None, spec, force=True))
        assert result["rows"] == [{"date": day[:7], "value": "1.5", "period": period}]
        write_local_json(path, {**doc, "seriesId": "cn_gdp_ytd_yoy", "unit": "percent"})
        assert asyncio.run(equity.collect_one(None, spec))["status"] == "stale"


def test_same_day_iv_uses_the_paired_native_capture_and_its_original_time(archive, monkeypatch):
    monkeypatch.setattr(overseas, "RESEARCH_DB_WRITE_LOCK", asyncio.Lock())
    monkeypatch.setattr(provider, "_deribit_get", lambda *args: pytest.fail("duplicate book"))
    china = ZoneInfo("Asia/Shanghai")
    stamp = datetime.now(UTC) - timedelta(milliseconds=1)
    day = stamp.astimezone(china).date()
    calls = []
    hour = stamp.replace(minute=0, second=0, microsecond=0)

    def hourly(days):
        calls.append(days)
        return {
            "history": [
                {"ts": int(hour.timestamp()) * 1000, "value": 49.2},
                {"ts": int(hour.timestamp()) * 1000 + 3600000, "value": 73},
            ]
        }

    monkeypatch.setattr(overseas, "fetch_deribit_dvol", hourly)
    expires = (day + timedelta(days=29)).strftime("%d%b%y").upper()

    def save(folder, captured, result):
        filename = captured.strftime("%Y%m%dT%H%M%S%fZ.json")
        write_local_json(f"raw/research/{folder}/{filename}", {"result": result})

    save(
        "deribit",
        stamp,
        [
            {
                "instrument_name": f"BTC-{expires}-50000-C",
                "creation_timestamp": int(stamp.timestamp() * 1000),
                "mark_iv": 43.5,
            }
        ],
    )
    save("deribit_index", stamp - timedelta(seconds=121), {"index_price": 40000})
    with pytest.raises(provider.ResearchProviderError, match="paired_capture"):
        provider.fetch_btc_iv_snapshot()
    save("deribit_index", stamp, {"index_price": 50001})
    assert provider.fetch_deribit_iv()["term"][0]["iv"] == 43.5
    assert asyncio.run(overseas._collect_deribit_iv(True))[0] == "ready"
    assert asyncio.run(overseas._collect_deribit_iv(True))[0] == "ready"
    assert calls == [1]
    assert snapshots.read_latest_fetched_at("crypto_iv_snapshot") == stamp.isoformat()
    assert snapshots.read_latest_fetched_at("crypto_iv_term") == stamp.isoformat()
    actual = snapshots.read_iv_snapshot_latest()
    assert actual["observedAt"] == day.isoformat() and actual["index"] == 50001
    assert actual["dvol"] == 49.2 and actual["tenors"][0]["iv"] == 43.5


def test_index_reuses_only_archived_closes(archive, monkeypatch):
    spec = next(s for s in equity.source_specs() if s["id"] == "us_price_dow")
    item = {
        "symbol": "^DJI",
        "status": "ready",
        "source": "Yahoo Finance",
        "unit": "index",
        "currency": "USD",
        "priceKind": "intraday",
        "observationDate": "2025-01-07",
    }
    batch = {"item": item, "status": "ready", "fetched_at": "2025-01-07T15:00:00Z"}
    monkeypatch.setattr(repo, "read_security_item", lambda *args: batch)

    def closes(symbol, currency, through, *, limit):
        assert (symbol, currency, through) == ("^DJI", "USD", "2025-01-06")
        return [("2025-01-06", Decimal("40888.10"))]

    monkeypatch.setattr(repo, "read_recent_market_closes", closes)
    result = asyncio.run(equity.collect_one(None, spec, force=True))
    assert result["rows"] == [{"date": "2025-01-06", "value": "40888.10"}]
    item["currency"] = "HKD"
    assert asyncio.run(equity.collect_one(None, spec, force=True))["status"] == "stale"


def test_same_chart_one_request_per_batch_and_independent_market_rows(archive, monkeypatch):
    symbols = {
        "gold": {"gold-gdx-row": "GDX", "gold-spy-source": "SPY", "gold-xau-row": "GC=F"},
        "crypto": {
            "crypto-spy-source": "SPY",
            "crypto-xau-source": "GC=F",
            "crypto-btc-row": "BTC-USD",
        },
        "us": {"us-spy": "SPY", "us-gdx": "GDX"},
    }
    monkeypatch.setattr(refresh, "MARKET_SYMBOLS", symbols)
    monkeypatch.setattr(market, "MARKET_SYMBOLS", symbols)
    monkeypatch.setattr(market, "_crypto_cap_rows", lambda: [])
    monkeypatch.setattr(market, "_cboe_rows", lambda: [])
    calls = []
    yesterday = datetime.now(UTC).replace(hour=0, minute=0, second=0) - timedelta(days=1)

    def mock_chart(request):
        symbol = request.url.path.split("/")[-1]
        calls.append(symbol)
        return httpx.Response(
            200,
            json={
                "chart": {
                    "result": [
                        {
                            "timestamp": [int(yesterday.timestamp())],
                            "meta": {"exchangeTimezoneName": "UTC", "currency": "USD"},
                            "indicators": {
                                "quote": [
                                    {
                                        "close": [
                                            {"GDX": 20, "GC=F": 200, "SPY": 40, "BTC-USD": 400}[
                                                symbol
                                            ]
                                        ]
                                    }
                                ]
                            },
                        }
                    ]
                }
            },
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        market.httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(mock_chart))
    )
    for _ in range(2):
        calls.clear()
        asyncio.run(refresh.refresh_market_details(force=True))
        assert sorted(calls) == ["BTC-USD", "GC=F", "GDX", "SPY"]
        rows = {
            item["id"]: item
            for key in symbols
            for item in repo.read_dataset("market_detail_" + key)["rows"]
        }
        assert rows["us-gdx"]["close"] == rows["gold-gdx-row"]["close"] == "20"
        assert rows["us-gdx"]["history"] and not rows["gold-gdx-row"]["history"]
        assert rows["gold-ratio-xauspy"]["close"] == "5"
        assert rows["crypto-ratio-btcspy"]["close"] == "10"
        assert rows["crypto-ratio-btcxau"]["close"] == "2"
        assert "gold-spy-source" not in rows


VIEWER = Principal(user_id="reader", roles=("viewer",), auth_method="test")


def _offline(**kwargs):
    pytest.fail("an archived instrument should not open an HTTP client")


def _write_a_share():
    repo.write_dataset(
        "stocks",
        [
            {
                "securityCode": "600519",
                "currency": "CNY",
                "securityName": "贵州茅台",
                "price": "1501.28",
                "returnPct": "0",
                "turnoverYuan": "1053.71",
                "observedAt": "2026-12-18T15:04:00+08:00",
                "peTtm": "21.302",
            }
        ],
        source="东方财富全市场行情",
        observed_at="2026-12-18",
        run_id="fixture",
    )
    repo.write_dataset(
        "memberships",
        [
            {
                "securityCode": "600519",
                "swL1Code": "801120",
                "swL1Name": "食品饮料",
                "swL2Code": "801125",
                "swL2Name": "白酒II",
                "classificationVersion": "edition",
                "effectiveFrom": "2020-01-01",
            }
        ],
        source="申万行业分类",
        observed_at="2026-12-18",
        run_id="fixture",
    )


def test_local_mainland_hk_and_etf_use_exact_currency_adjustment_and_time(archive, monkeypatch):
    _write_a_share()
    monkeypatch.setattr(httpx, "AsyncClient", _offline)
    repo.write_history_points(
        "fixture",
        "stock",
        [
            ("2026-12-15", "600519", {"close": "1234", "priceAdjustment": "qfq"}),
            ("2026-12-16", "600519", {"close": "9999", "priceAdjustment": "hfq"}),
            ("2026-12-18", "600519", {"close": "1501.28", "priceAdjustment": "qfq"}),
            ("2026-12-21", "600519", {"close": "1600", "priceAdjustment": "qfq"}),
        ],
        source="test",
    )
    local = asyncio.run(ai.global_stock("600519", "day", VIEWER))
    assert local["quotedAt"].isoformat() == "2026-12-18T15:04:00+08:00"
    assert local["industry"] == "白酒II" and local["peTtm"] == Decimal("21.302")
    assert local["chartKind"] == "close" and local["changePct"] == 0
    assert local["chart"] == [
        {"time": "2026-12-15", "close": Decimal("1234")},
        {"time": "2026-12-18", "close": Decimal("1501.28")},
    ]
    assert "previousClose" not in local
    repo.write_dataset(
        "stock_pool",
        {
            "stocks": [
                {
                    "code": "00700",
                    "currency": "HKD",
                    "price": 340,
                    "status": "stale",
                    "observed_at": "2026-12-17T16:00:00+08:00",
                    "change": -0.025,
                    "amount_yi": 1.25,
                    "mcap_yi": 30000,
                    "name": "腾讯",
                }
            ]
        },
        source="pool",
        run_id="fixture",
    )
    hk = asyncio.run(ai.global_stock("00700", "day", VIEWER))
    assert hk["amount"] == 125000000 and hk["marketCap"] == 3000000000000
    assert hk["changePct"] == Decimal("-2.5") and hk["status"] == "stale"
    assert hk["currency"] == "HKD" and hk["sourceSymbol"] == "0700.HK"
    write_local_json(
        "public/v1/etf-native/market/sh510300.json",
        {
            "rows": [
                {"date": "2026-12-17", "close": "4.00"},
                {"date": "2026-12-18", "close": "4.08"},
            ],
            "status": "ready",
        },
    )
    etf = asyncio.run(ai.global_stock("510300", "day", VIEWER))
    assert etf["previousClose"] == 4 and etf["changePct"] == 2


def test_specific_index_exchange_and_theme_prices_are_not_equity_lookups(archive, monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", _offline)
    equity.publish_artifact(
        "sources/choice_index_000300",
        {
            "id": "choice_index_000300",
            "status": "ready",
            "rows": [{"date": "2026-12-18", "close": "3990.70", "pb": "1.35"}],
        },
    )
    equity.publish_artifact(
        "sources/hk_hsi",
        {
            "status": "ready",
            "name": "恒生指数",
            "url": "https://query1.finance.yahoo.com/v8/finance/chart/^HSI",
            "rows": [{"date": "2026-12-18", "value": "22006.64"}],
        },
    )
    repo.write_history_points(
        "fixture",
        "stock",
        [
            ("2026-12-17", "515910", {"close": "1.12", "priceAdjustment": "qfq"}),
            ("2026-12-18", "515910", {"close": "4.20", "priceAdjustment": "hfq"}),
        ],
        source="test",
    )
    for symbol, price in (("000300.SH", "3990.70"), ("^HSI", "22006.64"), ("515910", "1.12")):
        result = asyncio.run(ai.global_stock(symbol, "day", VIEWER))
        assert result["price"] == Decimal(price)
        if symbol == "515910":
            assert result["currency"] == "CNY" and "前复权" in result["source"]
        else:
            assert result["unit"] == "点"
            assert "指数" in result["market"]


def test_macro_index_and_strc_do_not_request_stock_search(archive, monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", _offline)
    closed = (datetime.now(UTC).date() - timedelta(days=2)).isoformat()
    open_day = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    common = {
        "status": "ready",
        "isStale": False,
        "observations": [{"date": closed, "value": "99.25"}],
    }
    write_local_json(
        "public/v1/macro/series/dxy.json",
        {
            **common,
            "label": "DXY",
            "sourceSeriesId": "DX-Y.NYB",
            "methodologyVersion": "yahoo_adjusted_close_v1",
        },
    )
    write_local_json(
        "public/v1/crypto/series/strc_close.json",
        {
            **common,
            "source": "Yahoo Finance",
            "unit": "USD/share",
            "sourceUrl": "https://query1.finance.yahoo.com/v8/finance/chart/STRC?range=5y&interval=1d",
            "observations": [*common["observations"], {"date": open_day, "value": "100"}],
        },
    )
    for symbol in ("DX-Y.NYB", "STRC"):
        local = asyncio.run(ai.global_stock(symbol, "day", VIEWER))
        assert local["price"] == Decimal("99.25") and local["observationDate"] == closed


def test_us_quote_reuses_closed_prices_and_single_quarter_sec(archive, monkeypatch):
    monkeypatch.setattr(httpx, "AsyncClient", _offline)
    row = market._market_row(
        "us-nvda", [("2026-12-17", Decimal("100")), ("2026-12-18", Decimal("102"))]
    )
    row.symbol = "NVDA"
    row.currency = "USD"
    row.price_kind = "intraday"
    row.closed_volume = Decimal(200)
    row.closed_volume_date = "2026-12-17"
    row.history = [{"date": "2026-12-17", "value": "100"}]
    repo.write_dataset(
        "market_detail_us",
        {"rows": [row.model_dump(mode="json", by_alias=True)]},
        source="Yahoo Finance",
        run_id="fixture",
    )
    write_local_json(
        "public/v1/equity/ai/NVDA.json",
        {
            "ticker": "NVDA",
            "generatedAt": datetime.now(UTC).isoformat(),
            "status": "ready",
            "latest": {
                "end": "2026-10-25",
                "filed": "2026-12-09",
                "values": {"netIncome": "150", "revenue": "1000", "fcf": "-25"},
            },
        },
    )
    us = asyncio.run(ai.global_stock("NVDA", "day", VIEWER))
    assert us["price"] == 102 and us["previousClose"] == 100 and us["volume"] is None
    assert us["chart"] == [{"time": "2026-12-17", "close": Decimal("100")}]
    assert us["metrics"]["reportDate"] == "2026-10-25" and us["metrics"]["netMargin"] == 15
    assert us["metrics"]["fcf"] == "-25" and "netProfit" not in us["metrics"]
    result = asyncio.run(ai.global_stock("NVDA", "day", VIEWER, scope="financials"))
    assert result["metrics"] == us["metrics"] and "chart" not in result


@pytest.mark.parametrize("interim", [False, True])
def test_radar_fetches_only_used_fields_and_shares_with_stock_analysis(
    archive, monkeypatch, interim
):
    _write_a_share()
    requests = []

    class Provider:
        def __getattr__(self, name):
            async def call(*args):
                requests.append(name)
                if name == "stock_announcements":
                    return [{"title": "2026 年半年度报告" if interim else "董事会决议"}]
                if name == "stock_forecast":
                    return {
                        "forwardPe": Decimal("9"),
                        "forecasts": [{"meanEps": Decimal("10"), "institutionCount": 3}],
                    }
                return [{"item": name}]

            return call

    monkeypatch.setattr(service, "_PROVIDER", Provider())
    news = asyncio.run(service.get_stock_snapshot("600519", news_only=True))
    assert set(requests) == (
        {"stock_news", "stock_announcements"}
        | ({"stock_financials", "stock_forecast"} if interim else set())
    )
    assert "quoteValuation" not in news.modules
    full = asyncio.run(service.get_stock_snapshot("600519"))
    assert "stock_quote" not in requests and "shenwan_memberships" not in requests
    assert full.modules["quoteValuation"].data["price"] == Decimal("1501.28")
    assert full.modules["shenwan"].data["swL2Name"] == "白酒II"
    assert len(full.modules) == 16
    before = requests.copy()
    again = asyncio.run(service.get_stock_snapshot("600519", news_only=True))
    assert requests == before and set(again.modules) == service._NEWS_MODULES
    assert requests.count("stock_announcements") == requests.count("stock_news") == 1
    assert requests.count("stock_financials") == 1
    assert requests.count("stock_forecast") == 1
    if interim:
        assert full.modules["consensus"].data["forwardPe"] == Decimal("150.128")
        assert news.modules["consensus"].data["forwardPe"] == 9


def test_chart_switch_never_repeats_quote_search_or_report_lookup(archive, monkeypatch):
    calls = []

    def reply(request):
        calls.append(request.url.path)
        quote = {k: [1, 2] for k in ("close", "open", "high", "low", "volume")}
        return httpx.Response(
            200,
            json={
                "chart": {
                    "result": [
                        {
                            "timestamp": [1770861600, 1770865200],
                            "meta": {"regularMarketPrice": 2},
                            "indicators": {"quote": [quote]},
                        }
                    ]
                }
            },
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(reply))
    )
    result = asyncio.run(ai.global_stock("AAPL", "60m", VIEWER, scope="chart"))
    assert calls == ["/v8/finance/chart/AAPL"] and len(result["chart"]) == 2
    assert result["previousClose"] is None
