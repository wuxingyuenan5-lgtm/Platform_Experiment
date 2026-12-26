"""Narrow close checks for missing vendor daily candles. No inferred roll dates."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

CMC_CLOSE = "coinmarketcap_utc_daily_close"
CMC_URL = "https://api.coinmarketcap.com/data-api/v3/cryptocurrency/historical"
CMC_ASSETS = {"USDC-USD": (3408, "USDC"), "HUMA-USD": (36576, "Huma Finance")}
ICE_CLOSE = "yahoo_matched_ice_contract_close"
ICE_PRODUCTS = {
    "CC=F": ("Cocoa", "USD", {"Mar": "H", "May": "K", "Jul": "N", "Sep": "U", "Dec": "Z"}),
    "CT=F": ("Cotton", "USX", {"Mar": "H", "May": "K", "Jul": "N", "Oct": "V", "Dec": "Z"}),
}
SOURCE_ERRORS = (
    httpx.HTTPError,
    KeyError,
    IndexError,
    TypeError,
    ValueError,
    ArithmeticError,
    AttributeError,
)


def positive(raw):
    value = Decimal(str(raw))
    if not value.is_finite() or value <= 0:
        raise ValueError("invalid_close")
    return value


async def cmc_day_close(client, agent, symbol, meta, midnight, native):
    """Only Yahoo CCC instruments, with a matching USD series at Yahoo precision."""
    if symbol not in CMC_ASSETS:
        return None
    asset_id, name = CMC_ASSETS[symbol]
    if (
        meta.get("symbol") != symbol
        or meta.get("shortName") != name + " USD"
        or meta.get("currency") != "USD"
        or meta.get("exchangeName") != "CCC"
        or meta.get("dataGranularity") != "1d"
        or meta.get("priceHint") != 6
    ):
        return None
    end = int(midnight.timestamp())
    try:
        response = await client.get(
            CMC_URL,
            headers={"User-Agent": agent},
            params={
                "id": asset_id,
                "convertId": 2781,
                "timeStart": end - 10 * 86400,
                "timeEnd": end - 1,
            },
        )
        response.raise_for_status()
        payload = json.loads(response.content, parse_float=Decimal)
        data = payload["data"]
        if (
            str(payload["status"]["error_code"]) != "0"
            or data["id"] != asset_id
            or data["name"] != name
            or data["symbol"] != symbol.removesuffix("-USD")
        ):
            return None
        daily = {}
        for candle in data["quotes"]:
            opening = datetime.fromisoformat(candle["timeOpen"])
            quote = candle["quote"]
            if (
                opening.utcoffset() != timedelta(0)
                or opening.time() != datetime.min.time()
                or not end - 10 * 86400 <= opening.timestamp() < end
                or datetime.fromisoformat(candle["timeClose"])
                != opening + timedelta(days=1, milliseconds=-1)
                or quote["timestamp"] != candle["timeClose"]
                or str(quote["name"]) != "2781"
            ):
                return None
            day = opening.date().isoformat()
            value = positive(quote["close"])
            if day in daily or not positive(quote["low"]) <= value <= positive(quote["high"]):
                return None
            daily[day] = value
        overlap = daily.keys() & native.keys()
        if len(overlap) < 5 or any(round(daily[d], 6) != round(native[d], 6) for d in overlap):
            return None
        return daily.get((midnight.date() - timedelta(days=1)).isoformat())
    except SOURCE_ERRORS:
        return None


async def ice_contract_close(client, agent, symbol, meta, day):
    """Resolve just the observed session from the continuous quote's explicit delivery."""
    if symbol not in ICE_PRODUCTS:
        return None
    product, currency, codes = ICE_PRODUCTS[symbol]
    expected = dict(
        exchangeName="NYB",
        instrumentType="FUTURE",
        currency=currency,
        exchangeTimezoneName="America/New_York",
        dataGranularity="1d",
    )
    if meta.get("symbol") != symbol or any(meta.get(k) != v for k, v in expected.items()):
        return None
    match = re.fullmatch(product + r" ([A-Z][a-z]{2}) (\d{2})", meta.get("shortName") or "")
    if not match or match[1] not in codes:
        return None
    contract = f"{symbol[:2]}{codes[match[1]]}{match[2]}.NYB"
    try:
        midnight = datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("America/New_York"))
        if (
            midnight.weekday() >= 5
            or datetime.fromtimestamp(meta["regularMarketTime"], midnight.tzinfo).date()
            != midnight.date()
        ):
            return None
        response = await client.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{contract}",
            params={"range": "5d", "interval": "1d", "events": "history"},
            headers={"User-Agent": agent},
        )
        response.raise_for_status()
        bar = response.json()["chart"]["result"][0]
        info = bar["meta"]
        if (
            info["symbol"] != contract
            or info["shortName"] != meta["shortName"]
            or any(info.get(k) != v for k, v in expected.items())
            or datetime.fromtimestamp(info["regularMarketTime"], midnight.tzinfo).date()
            != midnight.date()
            or bar["timestamp"].count(int(midnight.timestamp())) != 1
        ):
            return None
        index = bar["timestamp"].index(int(midnight.timestamp()))
        quote = bar["indicators"]["quote"][0]
        low, high, close = (positive(quote[k][index]) for k in ("low", "high", "close"))
        # Same session fingerprint on both instruments. Quote volume is never a day bar.
        for field, value in (("regularMarketDayLow", low), ("regularMarketDayHigh", high)):
            if not round(value, 2) == positive(info[field]) == positive(meta[field]):
                return None
        if not low <= close <= high or positive(meta["regularMarketVolume"]) != positive(
            info["regularMarketVolume"]
        ):
            return None
        return contract, round(close, 2)
    except SOURCE_ERRORS:
        return None


BCOM_URL = "https://www.investing.com/indices/bloomberg-commodity-historical-data"
BCOM_SOURCE = "Investing.com + Financial Times"
FT_HISTORY = "https://markets.ft.com/data/equities/ajax/get-historical-prices"


def investing_history(instrument, referer, start, end, agent):
    import requests

    response = requests.get(
        f"https://api.investing.com/api/financialdata/historical/{instrument}",
        params={
            "start-date": start.isoformat(),
            "end-date": end.isoformat(),
            "time-frame": "Daily",
            "add-missing-rows": "false",
        },
        headers={"User-Agent": f"Mozilla/5.0 {agent}", "domain-id": "www", "Referer": referer},
        timeout=12,
    )
    response.raise_for_status()
    return response


def investing_values(payload, precision):
    values = {}
    for row in payload["data"]:
        day = datetime.fromtimestamp(row["rowDateRaw"], UTC).date().isoformat()
        if row["rowDateTimestamp"] != day + "T00:00:00Z" or day in values:
            raise ValueError("index_date_mismatch")
        value = positive(row["last_close"].replace(",", ""))
        if value != round(positive(row["last_closeRaw"]), precision):
            raise ValueError("index_price_mismatch")
        values[day] = value
    return values


def _bcom_series(values, html, end):
    from bs4 import BeautifulSoup

    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    ft = {}
    for tr in BeautifulSoup(html, "html.parser").select("tr"):
        cells = tr.select("td")
        _, month, day, year = (
            cells[0].select_one(".mod-ui-hide-medium-above").get_text().replace(",", "").split()
        )
        key = date(int(year), months.index(month) + 1, int(day)).isoformat()
        if key in ft:
            raise ValueError("duplicate_bcom_day")
        ft[key] = positive(cells[4].get_text(strip=True).replace(",", ""))
    if (
        not ft
        or not values
        or max(ft) != max(values)
        or max(ft) > end.isoformat()
        or min(ft) < (end - timedelta(days=400)).isoformat()
    ):
        raise ValueError("bcom_dates_disagree")
    if (
        ft.keys() != values.keys()
        or len(ft) < 250
        or any(abs(ft[k] - values[k]) > Decimal("0.005") for k in ft)
    ):
        raise ValueError("bcom_history_unverified")
    return sorted(values.items())


async def fetch_bcom(client, agent, previous, now):
    # BCOM:IND is the USD excess-return index. Yahoo BCOM is an unrelated ETF.
    end = now.astimezone(ZoneInfo("America/New_York")).date() - timedelta(days=1)
    while end.weekday() >= 5:
        end -= timedelta(days=1)
    if (
        previous
        and previous.symbol == "BCOM"
        and previous.source == BCOM_SOURCE
        and previous.status == "ready"
        and previous.observation_date == end.isoformat()
        and len(previous.history) >= 250
        and previous.history[-1]["date"] == end.isoformat()
    ):
        points = [(o["date"], positive(o["value"])) for o in previous.history]
    else:
        start = end - timedelta(days=400)
        ft = await client.get(
            FT_HISTORY,
            params={
                "symbol": 570179,
                "startDate": start.strftime("%Y/%m/%d"),
                "endDate": end.strftime("%Y/%m/%d"),
            },
            headers={"User-Agent": agent},
        )
        ft.raise_for_status()
        html = ft.json()["html"]
        response = await asyncio.to_thread(investing_history, 948434, BCOM_URL, start, end, agent)
        points = await asyncio.to_thread(
            _bcom_series, investing_values(response.json(), 4), html, end
        )
        if previous and previous.observation_date and points[-1][0] < previous.observation_date:
            raise ValueError("bcom_regression")
    return (
        "gold-bcom-row",
        points,
        "America/New_York",
        dict(
            source=BCOM_SOURCE,
            source_url=BCOM_URL,
            price_kind="close",
            currency="USD",
            unit="index",
            name="彭博商品指数",
            quality_flags=["bcom_usd_excess_return", "ft_close_cross_checked"],
        ),
    )
