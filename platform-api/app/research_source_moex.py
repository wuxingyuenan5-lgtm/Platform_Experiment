"""Official IMOEX prices, incrementally cached by the scheduled producer."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

from app.research_local_data import hedge_board_data_root, read_local_json, write_local_json
from app.research_market_close_sources import investing_history, investing_values
from app.research_provider_errors import ResearchProviderError

HISTORY_URL = (
    "https://iss.moex.com/iss/history/engines/stock/markets/index/boards/SNDX/securities/IMOEX.json"
)
QUOTE_URL = "https://iss.moex.com/iss/engines/stock/markets/index/securities/IMOEX.json"
SOURCE_URL = "https://www.moex.com/ru/index/IMOEX"
# Incremental source cache is not a canonical serving-series document. Keep it
# outside public/v1/*/series, which the scheduled DuckDB mirror imports.
CACHE_PATH = "history/market-detail/moex/imoex.json"


INVESTING = "https://www.investing.com/indices/mcx-historical-data"
FIRE = "https://fire.bothub.chat/en/ticker/indices/imoex/history"
DUAL_CLOSE = "investing_bothub_imoex"
DUAL_SOURCE = "Investing.com + BotHub FiRe"


def _regular_date(day):
    # MOEX n106462: weekend/holiday sessions do not have a separate SNDX date.
    if day == date(2027, 2, 20):
        return True
    return day.weekday() < 5 and day.isoformat() not in {
        "2026-11-04",
        "2026-12-31",
        "2027-01-01",
        "2027-01-07",
        "2027-02-23",
        "2027-03-08",
        "2027-11-04",
        "2027-12-31",
    }


def _public_closes(investing, fire):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(fire, "html.parser")
    if not soup.select_one(f'link[rel="canonical"][href="{FIRE}"]') or not soup.find(
        "h1", string="MOEX Russia Index historical data"
    ):
        raise ValueError("moex_secondary_identity_mismatch")
    table = soup.find("table")
    if not table or [c.get_text(strip=True) for c in table.select("th")][:5] != [
        "Date",
        "Open",
        "High",
        "Low",
        "Close",
    ]:
        raise ValueError("moex_secondary_columns")
    secondary = {}
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    for tr in table.select("tbody tr"):
        fields = [c.get_text(strip=True).replace(",", "") for c in tr.select("td")]
        month, number, year = fields[0].split()
        day = date(int(year), months.index(month) + 1, int(number)).isoformat()
        if day in secondary:
            raise ValueError("moex_secondary_duplicate")
        secondary[day] = price(fields[4])
    primary = investing_values(investing, 2)
    return primary, secondary


def _verified_extension(primary, secondary, points, today):
    # Validate the fixed IMOEX instrument ID against the trusted prefix. Never
    # import special weekend candles or bridge a disputed or missing session.
    last = max(points)
    shared = sorted(primary.keys() & secondary.keys() & points.keys())[-10:]
    agreed = [day for day in shared if primary[day] == secondary[day]]
    if len(agreed) < 5 or any(primary[d] != points[d] for d in agreed):
        raise ValueError("moex_secondary_insufficient_overlap")
    missing = {}
    day = date.fromisoformat(last) + timedelta(days=1)
    while day < today:
        key = day.isoformat()
        if _regular_date(day):
            if key not in primary or primary[key] != secondary.get(key):
                raise ValueError("moex_secondary_close_unverified")
            missing[key] = primary[key]
        day += timedelta(days=1)
    return missing


def _read_public_closes(user_agent, today, now, points):
    import requests

    start = today - timedelta(days=75)
    headers = {"User-Agent": f"Mozilla/5.0 {user_agent}"}
    daily = investing_history(13666, INVESTING, start, today - timedelta(days=1), user_agent)
    fire = requests.get(FIRE, params={"p": "3m"}, headers=headers, timeout=12)
    fire.raise_for_status()
    a, b = _public_closes(daily.json(), fire.content)
    extension = _verified_extension(a, b, points, today)
    for response, suffix in ((daily, "json"), (fire, "html")):
        _retain(response.content, response.url, {}, now, suffix)
    return extension


def _retain(content, url, params, now, suffix="json"):
    digest = hashlib.sha256(content).hexdigest()
    root = hedge_board_data_root()
    raw = root / "raw/market-detail/moex" / now.date().isoformat() / f"{digest}.{suffix}"
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        raw.write_bytes(content)
    write_local_json(
        str(raw.with_suffix(".metadata.json").relative_to(root)),
        dict(url=url, params=params, retrievedAt=now.isoformat(), sha256=digest),
    )


def records(payload, key):
    block = payload[key]
    return [dict(zip(block["columns"], row, strict=True)) for row in block["data"]]


def price(value):
    result = Decimal(str(value))
    if not result.is_finite() or result <= 0:
        raise ValueError("invalid_moex_index_value")
    return result


async def fetch_imoex(client, user_agent, *, now=None):
    now = now or datetime.now(UTC)
    today = now.astimezone(ZoneInfo("Europe/Moscow")).date()
    first = datetime(1990, 1, 1).date()
    points = {}
    details = {}
    try:
        cache = read_local_json(CACHE_PATH)
    except ResearchProviderError as exc:
        if "local_data_not_found:" not in str(exc):
            raise
        cache = None
    if cache:
        if cache.get("symbol") != "IMOEX" or cache.get("sourceUrl") != SOURCE_URL:
            raise ValueError("moex_cache_identity_mismatch")
        points = {
            item["date"]: price(item["value"])
            for item in cache["observations"]
            if first.isoformat() <= item["date"] < today.isoformat()
        }
        details = {
            item["date"]: {"closeSource": item["closeSource"]}
            for item in cache["observations"]
            if item.get("closeSource") and item["date"] in points
        }
    # Reconcile every secondary date when ISS returns, even after a long outage.
    official = points.keys() - details.keys()
    # Re-read recent closes to capture revisions without fetching two years each tick.
    start_day = (
        max(first, datetime.fromisoformat(max(official)).date() - timedelta(days=7))
        if official and cache.get("historyStartRequested") == first.isoformat()
        else first
    )

    async def fetch(url, params):
        response = await client.get(url, params=params, headers={"User-Agent": user_agent})
        response.raise_for_status()
        _retain(response.content, url, params, now)
        return response.json()

    try:
        offset = 0
        seen = set()
        for _ in range(150):
            payload = await fetch(
                HISTORY_URL,
                {
                    "from": start_day.isoformat(),
                    "till": (today - timedelta(days=1)).isoformat(),
                    "iss.meta": "off",
                    "start": offset,
                },
            )
            rows = records(payload, "history")
            cursor = records(payload, "history.cursor")[0]
            if cursor["INDEX"] != offset:
                raise ValueError("moex_cursor_mismatch")
            for row in rows:
                if (
                    row["SECID"] != "IMOEX"
                    or row["BOARDID"] != "SNDX"
                    or row["CURRENCYID"] != "RUB"
                ):
                    raise ValueError("moex_history_identity_mismatch")
                day = datetime.fromisoformat(row["TRADEDATE"]).date()
                if not start_day <= day < today or row["TRADEDATE"] in seen:
                    raise ValueError("moex_history_date_mismatch")
                seen.add(row["TRADEDATE"])
                if row["CLOSE"] is not None:
                    points[row["TRADEDATE"]] = price(row["CLOSE"])
                    details.pop(row["TRADEDATE"], None)
            offset += len(rows)
            if offset >= cursor["TOTAL"]:
                break
            if not rows:
                raise ValueError("moex_incomplete_history")
        else:
            raise ValueError("moex_history_page_limit")
        if not points:
            raise ValueError("moex_empty_history")
        quote = await fetch(QUOTE_URL, {"iss.meta": "off"})
        identity = next(
            row
            for row in records(quote, "securities")
            if row["SECID"] == "IMOEX" and row["BOARDID"] == "SNDX"
        )
        if identity["CURRENCYID"] != "RUB" or identity["CALCMODE"] != "PR":
            raise ValueError("moex_quote_identity_mismatch")
        current = next(
            row
            for row in records(quote, "marketdata")
            if row["SECID"] == "IMOEX" and row["BOARDID"] == "SNDX"
        )
        quote_day = datetime.fromisoformat(current["TRADEDATE"]).date()
        if quote_day > today:
            raise ValueError("moex_future_quote")
        # Today's value is always intraday.
        ordered = sorted(points.items())
        kind, as_of = "close", ordered[-1][0]
        if quote_day == today:
            stamp = datetime.fromisoformat(current["SYSTIME"]).replace(
                tzinfo=ZoneInfo("Europe/Moscow")
            )
            if stamp.date() != quote_day or stamp > now.astimezone(stamp.tzinfo) + timedelta(
                minutes=5
            ):
                raise ValueError("moex_quote_timestamp_mismatch")
            points[quote_day.isoformat()] = price(current["CURRENTVALUE"])
            ordered = sorted(points.items())
            kind, as_of = "intraday", stamp.isoformat()
    except httpx.HTTPError:
        if not official or not points:
            raise
        last = date.fromisoformat(max(points))
        if any(_regular_date(last + timedelta(days=n)) for n in range(1, (today - last).days)):
            extra = await asyncio.to_thread(_read_public_closes, user_agent, today, now, points)
            points.update(extra)
            details.update({day: {"closeSource": DUAL_CLOSE} for day in extra})
        ordered = sorted(points.items())
        kind, as_of = "close", ordered[-1][0]
    secondary = ordered[-1][0] in details
    write_local_json(
        CACHE_PATH,
        dict(
            schemaVersion="1.0",
            historyStartRequested=first.isoformat(),
            symbol="IMOEX",
            sourceUrl=SOURCE_URL,
            retrievedAt=now.isoformat(),
            observations=[
                dict(date=day, value=str(value), **details.get(day, {}))
                for day, value in ordered
                if day < today.isoformat()
            ],
        ),
    )
    return (
        "global-rsx",
        ordered,
        "Europe/Moscow",
        dict(
            currency="RUB",
            price_kind=kind,
            as_of=as_of,
            source=DUAL_SOURCE if secondary else "Moscow Exchange",
            source_url=INVESTING if secondary else SOURCE_URL,
            close_details=details,
            name="俄罗斯（MOEX 指数）",
            unit="index",
            quality_flags=[
                "local_currency_price_index",
                "not_rsx_etf",
                DUAL_CLOSE if secondary else "official_history_closes",
            ],
        ),
    )
