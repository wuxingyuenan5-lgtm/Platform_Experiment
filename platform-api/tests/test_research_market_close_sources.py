import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import pytest

from app import research_market_close_sources as source
from app import research_market_history as archive
from app import research_provider_market_detail as market
from app import research_source_moex as moex

pytestmark = pytest.mark.unit


def test_index_extension_excludes_weekend_and_rejects_gaps_or_revisions():
    points = {f"2026-12-{day}": Decimal(day) for day in range(14, 19)}
    incoming = {**points, "2026-12-19": Decimal(19), "2026-12-21": Decimal(21)}
    today = datetime(2026, 12, 22).date()
    assert moex._verified_extension(incoming, incoming, points, today) == {"2026-12-21": 21}
    for other in (points, incoming | {"2026-12-21": 22}, {"2026-12-21": 21}):
        with pytest.raises(ValueError):
            moex._verified_extension(incoming, other, points, today)
    with pytest.raises(ValueError):
        moex._verified_extension(incoming, incoming, points | {"2026-12-17": 13}, today)


@pytest.mark.parametrize("problem", ["timestamp", "identity", "price", "usd", "overlap", None])
def test_cmc_requires_matching_utc_usd_daily_series(problem):
    midnight = datetime(2026, 12, 20, tzinfo=UTC)
    quotes = []
    native = {}
    for i in range(1, 9):
        opening = midnight - timedelta(days=i)
        close = (opening + timedelta(days=1, milliseconds=-1)).isoformat()
        value = "0.9998905145"
        quotes.append(
            {
                "timeOpen": opening.isoformat(),
                "timeClose": close,
                "quote": {
                    "name": "2781",
                    "timestamp": close,
                    "close": value,
                    "low": "0.99",
                    "high": "1.01",
                },
            }
        )
        if i > 1:
            native[opening.date().isoformat()] = Decimal("0.9998909831")
    data = {"id": 3408, "name": "USDC", "symbol": "USDC", "quotes": quotes}
    if problem == "identity":
        data["id"] = 36576
    if problem == "timestamp":
        quotes[0]["quote"]["timestamp"] = midnight.isoformat()
    if problem == "usd":
        quotes[0]["quote"]["name"] = "1"
    if problem == "price":
        quotes[0]["quote"]["close"] = "NaN"
    if problem == "overlap":
        quotes[-1]["quote"]["close"] = "0.9999999"

    def response(req):
        assert req.url.params["convertId"] == "2781"
        return httpx.Response(200, json={"status": {"error_code": "0"}, "data": data})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
            meta = dict(
                symbol="USDC-USD",
                shortName="USDC USD",
                currency="USD",
                exchangeName="CCC",
                priceHint=6,
                dataGranularity="1d",
            )
            return await source.cmc_day_close(client, "test", "USDC-USD", meta, midnight, native)

    assert asyncio.run(run()) == (None if problem else Decimal("0.9998905145"))


@pytest.mark.parametrize(
    "problem", ["expiry", "currency", "range", "volume", "stamp", "close", None]
)
def test_ice_contract_needs_exact_session_and_does_not_backcast(monkeypatch, problem):
    day = datetime(2026, 12, 18, tzinfo=ZoneInfo("America/New_York"))
    stamp = int(day.timestamp())
    meta = dict(
        symbol="CC=F",
        shortName="Cocoa Mar 27",
        currency="USD",
        exchangeName="NYB",
        exchangeTimezoneName="America/New_York",
        instrumentType="FUTURE",
        dataGranularity="1d",
        regularMarketDayLow=5370,
        regularMarketDayHigh=5655,
        regularMarketVolume=25931,
        regularMarketTime=stamp + 48000,
    )
    contract = {**meta, "symbol": "CCH27.NYB"}
    if problem == "currency":
        contract["currency"] = "USX"
    if problem == "expiry":
        contract["shortName"] = "Cocoa May 27"
    if problem == "volume":
        contract["regularMarketVolume"] = 100
    if problem == "range":
        contract["regularMarketDayHigh"] = 5660
    candle = dict(
        meta=contract,
        timestamp=[stamp - 86400, stamp + int(problem == "stamp")],
        indicators={
            "quote": [
                {
                    "low": [5200, 5370],
                    "high": [5440, 5655],
                    "close": [5398, 5658 if problem == "close" else 5575],
                    "volume": [1, 2],
                }
            ]
        },
    )
    live = dict(
        meta=meta,
        timestamp=[stamp + 48000],
        indicators={"quote": [{"close": [5658], "volume": [25931]}]},
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return (day + timedelta(days=1)).astimezone(tz)

    def response(req):
        assert req.url.path.endswith(("/CC=F", "/CCH27.NYB"))
        return httpx.Response(
            200, json={"chart": {"result": [live if req.url.path.endswith("CC=F") else candle]}}
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(market, "datetime", Clock)
    monkeypatch.setattr(market.httpx, "AsyncClient", lambda **kwargs: client)
    monkeypatch.setitem(market.MARKET_SYMBOLS, "gold", {"gold-cocoa": "CC=F"})
    snapshot = asyncio.run(
        market.MarketDetailProvider(timeout_seconds=2, user_agent="test")._get_live_market_detail(
            "gold"
        )
    )
    row = snapshot.rows[0]
    assert row.closed_volume is None
    if problem:
        assert not row.history and row.status == "partial" and row.price_kind == "intraday"
        assert "native_futures_daily_close_missing" in row.quality_flags
    else:
        assert row.status == "ready" and row.price_kind == "close" and row.close == 5575
        assert row.history == [
            {
                "date": "2026-12-18",
                "value": "5575.00",
                "closeSource": source.ICE_CLOSE,
                "contract": "CCH27.NYB",
            }
        ]
        saved = []
        monkeypatch.setattr(
            archive,
            "write_history_points",
            lambda run, dataset, points, **kwargs: saved.extend(points),
        )
        archive.archive_snapshot("gold", snapshot, "test")
        assert saved[0][2]["contract"] == "CCH27.NYB" and saved[0][2]["close"] == "5575.00"


def test_bcom_requires_two_series_and_reuses_verified_closed_session():
    from datetime import date

    end = date(2026, 12, 18)
    values = {}
    rows = []
    for i in range(250):
        day = end - timedelta(days=i)
        # FT publishes the second, abbreviated date and a two-decimal close.
        month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[day.month - 1]
        label = f"Fri, {month} {day.day}, {day.year}"
        rows.append(
            f'<tr><td><span class="mod-ui-hide-medium-above">{label}</span></td>'
            "<td></td><td></td><td></td><td>126.45</td></tr>"
        )
        values[day.isoformat()] = Decimal("126.4487")
    html = "".join(rows)
    assert source._bcom_series(values, html, end)[-1] == ("2026-12-18", Decimal("126.4487"))
    with pytest.raises(ValueError):
        source._bcom_series(values, html.replace("126.45", "126.47", 1), end)
    with pytest.raises(ValueError):
        source._bcom_series(values, html, end - timedelta(days=1))
    row = market._market_row("gold-bcom-row", sorted(values.items()))
    row.source = source.BCOM_SOURCE
    row.symbol = "BCOM"
    row.history = [{"date": k, "value": str(v)} for k, v in sorted(values.items())]
    result = asyncio.run(
        source.fetch_bcom(None, "test", row, datetime(2026, 12, 20, 3, tzinfo=UTC))
    )
    assert result[1] == sorted(values.items()) and result[3]["unit"] == "index"


def test_verified_crypto_bar_archive_excludes_current_quote(monkeypatch):
    row = market._market_row("crypto-usdc-row", [("2026-12-20", Decimal("0.99"))])
    row.price_kind = "intraday"
    row.symbol = "USDC-USD"
    row.history = [{"date": "2026-12-19", "value": "0.9998905145", "closeSource": source.CMC_CLOSE}]
    saved = []
    monkeypatch.setattr(
        archive, "write_history_points", lambda run, dataset, points, **kwargs: saved.extend(points)
    )
    archive.archive_snapshot(
        "crypto",
        market.MarketDetailResponse(market_id="crypto", status="ready", rows=[row]),
        "test",
    )
    assert len(saved) == 1 and saved[0][:2] == ("2026-12-19", "CoinMarketCap:USDC-USD")
    assert saved[0][2]["close"] == "0.9998905145"
