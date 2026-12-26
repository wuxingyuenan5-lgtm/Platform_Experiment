"""Stock charts come from Eastmoney, with separate caches for each trading day."""

from __future__ import annotations

import asyncio
import re
from datetime import date as Date
from math import isfinite

import httpx

from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_a_share import _HTTP_SSL_CONTEXT, _eastmoney_json
from app.research_provider_errors import ResearchProviderError
from app.research_providers import USER_AGENT

ROOT = "public/v1/a-share/eastmoney-limit-charts"


def _number(value):
    if value in (None, "", "-"):
        return None
    result = float(value)
    if not isfinite(result):
        raise ValueError("invalid chart number")
    return result


def _daily_rows(items, selected):
    rows = []
    for values in items:
        session = Date.fromisoformat(values[0]).isoformat()
        if session > selected or rows and rows[-1]["date"] >= session:
            raise ValueError("invalid daily chart date")
        op, close, high, low, volume, amount = map(_number, values[1:7])
        if not 0 < low <= min(op, close) <= max(op, close) <= high:
            raise ValueError("invalid stock price")
        row = dict(
            date=session,
            open=op,
            close=close,
            high=high,
            low=low,
            volume=volume,
            amount=amount,
            pct=_number(values[8]),
        )
        rows.append(row)
        for n in (5, 10, 20, 60):
            row[f"ma{n}"] = (
                round(sum(r["close"] for r in rows[-n:]) / n, 6) if len(rows) >= n else None
            )
    if not rows or rows[-1]["date"] != selected:
        return []
    return rows[-120:]


def _minute_rows(items, selected):
    rows = []
    for item in items:
        values = item.split(",")
        day, stamp = values[0].split()
        if day != selected:
            continue
        if not re.fullmatch(r"[0-2]\d:[0-5]\d", stamp) or rows and stamp <= rows[-1]["time"]:
            raise ValueError("invalid minute time")
        rows.append(
            dict(
                time=stamp,
                price=_number(values[2]),
                volume=_number(values[5]),
                average=_number(values[7]),
            )
        )
    return rows


async def _fetch_chart(day, code, kind):
    from app.research_etf_native import DAILY_MARKET

    market = 1 if code.startswith("6") else 0
    headers = {"User-Agent": USER_AGENT, "Referer": "https://quote.eastmoney.com/"}
    q = {
        "secid": f"{market}.{code}",
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58",
    }
    async with httpx.AsyncClient(
        timeout=10, verify=_HTTP_SSL_CONTEXT, trust_env=False, headers=headers
    ) as client:
        if kind == "day":
            q.update(
                klt="101",
                fqt="1",
                lmt="180",
                end=day.replace("-", ""),
                fields2=q["fields2"] + ",f59,f60,f61",
            )
            response = await client.get(DAILY_MARKET, params=q)
            response.raise_for_status()
            data = response.json()["data"]
        else:
            q.update(ndays="5", iscr="0", fields1=q["fields1"] + ",f7,f8,f9,f10,f11")
            data = (await _eastmoney_json(client, "/api/qt/stock/trends2/get", q, headers))["data"]
    if data["code"] != code or data["market"] != market:
        raise ValueError("wrong security")
    result = {"source": "东方财富", "date": day, "code": code}
    if kind == "day":
        result.update(
            rows=_daily_rows([r.split(",") for r in data["klines"]], day), adjustment="forward"
        )
    else:
        rows = _minute_rows(data["trends"], day)
        latest = data["trends"][-1][:10] if data["trends"] else None
        result.update(
            rows=rows, previousClose=_number(data.get("preClose")) if day == latest else None
        )
    return result


def read_limit_chart(day, code, kind):
    selected = Date.fromisoformat(day).isoformat()
    if not re.fullmatch(r"\d{6}", code) or kind not in ("day", "min"):
        raise ValueError("invalid stock chart request")
    key = f"{ROOT}/{selected}/{code}/{kind}.json"
    if local_json_revision(key):
        saved = read_local_json(key)
        if saved.get("date") == selected and saved.get("code") == code:
            return saved
    try:
        chart = asyncio.run(_fetch_chart(selected, code, kind))
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ResearchProviderError("limit_stock_chart_unavailable") from exc
    if chart["rows"]:
        write_local_json(key, chart)
    return chart


def get_limit_prices(day: str, code: str):
    return read_limit_chart(day, code, "day")
