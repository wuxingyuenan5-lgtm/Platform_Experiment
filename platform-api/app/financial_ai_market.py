"""Present existing research snapshots to financial AI without initiating refreshes."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.research_a_share_repository import (
    read_index_history,
    read_recent_market_closes,
    read_security_item,
    read_stored_stock_histories,
)
from app.research_ai import read_ai
from app.research_ai_catalog import COMPANIES
from app.research_ai_financials import number, ratio
from app.research_equity_catalog import CN_REFERENCES, CN_STYLES, US_REFERENCES, US_STYLES
from app.research_equity_sources import read_artifact
from app.research_equity_valuation import CN_CHARTS
from app.research_etf_native import read as read_etf
from app.research_local_data import read_local_json
from app.research_provider_a_share import MARKET_DETAIL_DEFINITIONS
from app.research_provider_errors import ResearchProviderError
from app.research_provider_market_detail import MARKET_SYMBOLS, MarketDetailRow
from app.research_stock_archive import CHINA, last_stock_close, stock_industry, stock_quote

_US_FUNDS = (
    {r[0] for rows in US_REFERENCES.values() for r in rows}
    | {r[0] for r in US_STYLES}
    | set("DIA MDY MAGS JNK MOAT VNQ XLC XLK ARKK BOTZ CLOU GDX".split())
)
_CN_FUNDS = {
    **{code: name + " ETF" for code, name, *_ in CN_STYLES},
    **{r[0]: r[1] for rows in CN_REFERENCES.values() for r in rows},
}
_EQUITY_INDICES = {
    "^GSPC": ("us_price_sp500", "美股指数"),
    "^RUT": ("us_price_rut", "美股指数"),
    "^HSI": ("hk_hsi", "港股指数"),
    "^HSCE": ("hk_hscei", "港股指数"),
}


def company_metrics(symbol: str) -> dict[str, Any] | None:
    if symbol not in {row[0] for row in COMPANIES}:
        return None
    company = read_ai(symbol)
    quarter = company.get("latest") or {}
    data = quarter.get("values") or {}
    if not data or company.get("ticker") != symbol:
        return None
    return {
        "source": "平台美股财报 · SEC 单季 · USD",
        "sourceUrl": company.get("sourceUrl"),
        "status": company["status"],
        "reportDate": quarter["end"],
        "filed": quarter.get("filed"),
        "revenue": data.get("revenue"),
        "revenueYoy": (quarter.get("yoy") or {}).get("revenue"),
        "netIncome": data.get("netIncome"),
        "operatingIncome": data.get("operatingIncome"),
        "grossMargin": data.get("grossMargin"),
        "netMargin": ratio(number(data.get("netIncome")), number(data.get("revenue"))),
        "operatingMargin": data.get("operatingMargin"),
        "fcf": data.get("fcf"),
    }


def _closing_series(snapshot, points):
    # Do not fabricate candles, add a live quote to the daily history or infer
    # yesterday's close from a prior adjusted price on an ex-dividend day.
    end = snapshot.get("observationDate")
    history = sorted((day, price) for day, price in points if price and price > 0 and day <= end)
    snapshot["chart"] = [{"time": day, "close": value} for day, value in history[-130:]]
    snapshot["chartKind"] = "close"
    snapshot["period"] = "day"
    if history and end and (date.fromisoformat(end) - date.fromisoformat(history[-1][0])).days <= 7:
        cutoff = (date.fromisoformat(history[-1][0]) - timedelta(weeks=52)).isoformat()
        if history[0][0] <= cutoff:
            year = [v for d, v in history if d >= cutoff]
            if len(year) >= 180:
                snapshot["fiftyTwoWeekHigh"] = max(year)
                snapshot["fiftyTwoWeekLow"] = min(year)
    return snapshot


def _domestic_stock(code: str) -> dict[str, Any] | None:
    result = stock_quote(code)
    if not result:
        return None
    quote, meta = result.data, result.meta
    hk = len(code) == 5
    sector = None if hk else stock_industry(code)
    day = meta.source_timestamp.astimezone(CHINA).date() if meta.source_timestamp else None
    rows = read_stored_stock_histories([code], qfq_only=True).get(code, []) if day else []
    return _closing_series(
        {
            "market": "港股" if hk else "A 股",
            "currency": quote["currency"],
            "price": quote["price"],
            "name": quote["name"],
            "changePct": quote["changePct"],
            "amount": quote["turnoverHkd" if hk else "turnoverYuan"],
            "marketCap": quote["marketCapHkd" if hk else "marketCapYuan"],
            "peTtm": quote["peTtm"],
            "pb": quote["pb"],
            "industry": sector.data["swL2Name"] if sector else None,
            "industryStatus": sector.meta.status if sector else None,
            "quotedAt": meta.source_timestamp,
            "observationDate": day.isoformat() if day else None,
            "source": meta.source if hk else "平台 A 股 · " + meta.source,
            "status": meta.status,
            "chartSource": "平台前复权收盘价",
        },
        [(r.observed_at.isoformat(), r.close) for r in rows],
    )


def _daily_quote(quote, points):
    if not points or not points[-1][1] or points[-1][1] <= 0:
        return None
    day, price = points[-1]
    prior = points[-2][1] if len(points) > 1 else None
    quote.update(
        observationDate=day,
        price=price,
        previousClose=prior,
        changePct=ratio(price - prior, prior) if prior else None,
    )
    return _closing_series(quote, points)


def _index_or_theme(symbol: str) -> dict[str, Any] | None:
    if symbol in _EQUITY_INDICES:
        key, market = _EQUITY_INDICES[symbol]
        doc = read_artifact("sources/" + key)
        if doc.get("url") != "https://query1.finance.yahoo.com/v8/finance/chart/" + symbol:
            return None
        points = [(r["date"], number(r["value"])) for r in doc.get("rows", [])[-300:]]
        return _daily_quote(
            {
                "market": market,
                "name": doc["name"],
                "unit": "点",
                "status": doc.get("status"),
                "source": "平台指数估值 · Yahoo Finance",
            },
            points,
        )
    code, _, exchange = symbol.partition(".")
    if exchange not in {"SS", "SZ"}:
        return None
    ticker = ("sh" if exchange == "SS" else "sz") + code
    is_fund = code.startswith(("5", "15", "16"))
    if code in dict(CN_CHARTS) and exchange == ("SZ" if code.startswith("399") else "SS"):
        key = "choice_index_" + code
        doc = read_artifact("sources/" + key)
        if doc.get("id") == key and doc.get("rows"):
            row = doc["rows"][-1]
            return _daily_quote(
                {
                    "market": "A 股指数",
                    "name": dict(CN_CHARTS)[code],
                    "unit": "点",
                    "status": doc.get("status"),
                    "source": "平台指数估值 · Choice",
                    "pb": row.get("pb"),
                    "peTtm": row.get("pe"),
                },
                [(r["date"], number(r["close"])) for r in doc["rows"][-300:]],
            )
    if code in _CN_FUNDS and exchange == ("SS" if code.startswith("5") else "SZ"):
        name = _CN_FUNDS[code]
        rows = read_stored_stock_histories([code], qfq_only=True).get(code, [])
        points = [(r.observed_at.isoformat(), r.close) for r in rows]
        source = "平台主题与风格 · 前复权收盘价"
    else:
        name = next(
            (name for _, name, native in MARKET_DETAIL_DEFINITIONS if native == ticker), None
        )
        if not name:
            return None
        points = [(r["observedAt"], number(r["close"])) for r in read_index_history(code)[-300:]]
        source = "平台 A 股 · 市场行情"
    expected = last_stock_close(False)
    stale = expected and points and points[-1][0] < expected.isoformat()
    return _daily_quote(
        {
            "market": "场内基金" if is_fund else "A 股指数",
            "name": name,
            "currency": "CNY" if is_fund else None,
            "unit": None if is_fund else "点",
            "source": source,
            "status": "stale" if stale else "ready",
        },
        points,
    )


def _published_daily(symbol: str) -> dict[str, Any] | None:
    if symbol in {"TLT", "HYG", "LQD", "DX-Y.NYB", "STRC"}:
        series = {"DX-Y.NYB": "macro/series/dxy", "STRC": "crypto/series/strc_close"}
        key = series.get(symbol, "macro/series/" + symbol.lower())
        try:
            doc = read_local_json(f"public/v1/{key}.json")
        except ResearchProviderError as exc:
            if str(exc).startswith("local_data_not_found:"):
                return None
            raise
        if symbol == "STRC":
            if (
                doc.get("source") != "Yahoo Finance"
                or doc.get("unit") != "USD/share"
                or doc.get("sourceUrl", "").partition("?")[0]
                != "https://query1.finance.yahoo.com/v8/finance/chart/STRC"
            ):
                return None
            # The current New York bar can still change in this archive.
            today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
            points = [
                (p["date"], number(p["value"]))
                for p in doc["observations"][-300:]
                if p["date"] < today
            ]
            return _daily_quote(
                {
                    "market": "美股",
                    "name": "STRC",
                    "currency": "USD",
                    "status": "stale" if doc["isStale"] else doc["status"],
                    "source": "平台加密 · Yahoo Finance 收盘价",
                },
                points,
            )
        if (
            doc.get("sourceSeriesId") != symbol
            or doc.get("methodologyVersion") != "yahoo_adjusted_close_v1"
        ):
            return None
        points = [(p["date"], number(p["value"])) for p in doc["observations"][-300:]]
        quote = {
            "name": doc["label"],
            "market": "宏观指数" if symbol == "DX-Y.NYB" else "美股 ETF",
            "currency": doc.get("currency"),
            "unit": "点" if symbol == "DX-Y.NYB" else None,
            "status": "stale" if doc["isStale"] else doc["status"],
            "source": "平台宏观 · Yahoo Finance 复权收盘价",
            "sourceUrl": doc.get("sourceUrl"),
        }
    elif re.fullmatch(r"5\d{5}\.SS|1[56]\d{4}\.SZ", symbol):
        ticker = ("sh" if symbol.endswith(".SS") else "sz") + symbol[:6]
        doc = read_etf(f"market/{ticker}")
        if not doc.get("rows"):
            return None
        points = [(r["date"], number(r["close"])) for r in doc["rows"]]
        row = doc["rows"][-1]
        fund = read_etf(f"funds/{symbol[:6]}").get("meta") or {}
        quote = {
            "name": fund.get("name") if fund.get("symbol") == ticker else symbol[:6],
            "market": "场内基金",
            "currency": "CNY",
            "source": "平台 ETF 日行情",
            "status": doc.get("status"),
            "quotedAt": row.get("quoteObservedAt"),
            "amount": row.get("amount"),
            "volume": row.get("volume"),
        }
    else:
        return None
    return _daily_quote(quote, points)


def _market_detail(symbol: str) -> dict[str, Any] | None:
    for key, title in (
        ("us", "美股"),
        ("gold", "商品"),
        ("crypto", "加密"),
        ("global", "全球市场"),
    ):
        if symbol not in MARKET_SYMBOLS[key].values():
            continue
        batch = read_security_item("market_detail_" + key, symbol)
        if not batch:
            continue
        row = MarketDetailRow.model_validate(batch["item"])
        if (
            MARKET_SYMBOLS[key].get(row.id) != symbol
            or row.unit == "ratio"
            or row.close is None
            or not row.observation_date
            or row.status in {"no_data", "error"}
        ):
            continue
        old = datetime.now(UTC) - datetime.fromisoformat(batch["fetched_at"]) > timedelta(hours=1)
        points = [(p["date"], number(p["value"])) for p in row.history]
        if not points and row.source == "Yahoo Finance":
            points = read_recent_market_closes(symbol, row.currency, row.observation_date)
        previous = next((v for day, v in reversed(points) if day < row.observation_date), None)
        return _closing_series(
            {
                "name": row.name if row.name != row.id else symbol,
                "market": "美股 ETF" if key == "us" and symbol in _US_FUNDS else title,
                "currency": row.currency,
                "price": row.close,
                "quotedAt": row.as_of if row.as_of and "T" in row.as_of else None,
                "observationDate": row.observation_date,
                "priceKind": row.price_kind,
                "changePct": row.change_1d if row.change_unit == "percent" else None,
                "previousClose": previous,
                "volume": row.closed_volume
                if row.closed_volume_date == row.observation_date
                else None,
                "source": "平台" + title + " · " + row.source,
                "sourceUrl": row.source_url,
                "status": "stale" if old or batch["status"] == "stale" else row.status,
            },
            points,
        )
    return None


def archived_security(symbol: str) -> dict[str, Any] | None:
    if re.fullmatch(r"\d{4,5}\.HK", symbol):
        return _domestic_stock(symbol[:-3].zfill(5))
    if re.fullmatch(r"6\d{5}\.SS|(?:0\d{5}|3[01]\d{4})\.SZ|(?:[48]\d{5}|92\d{4})\.BJ", symbol):
        return _domestic_stock(symbol[:6])
    return _published_daily(symbol) or _index_or_theme(symbol) or _market_detail(symbol)
