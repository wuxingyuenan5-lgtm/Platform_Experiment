"""Read the public forward-adjusted daily and minute charts for a selected close."""

from __future__ import annotations

import re
from datetime import date as Date

import httpx

from app.research_limit_reference import SOURCE, _number
from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

CHART_URL = SOURCE + "/api/stock/chart"
ROOT = "public/v1/a-share/limit-charts"


def _daily_rows(items, selected):
    rows = []
    previous = ""
    for item in items:
        session = Date.fromisoformat(item["date"]).isoformat()
        if not previous < session <= selected:
            raise ValueError("invalid daily chart date")
        previous = session
        values = {
            key: _number(item.get(short))
            for key, short in (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c"))
        }
        if any(v is None or v <= 0 for v in values.values()):
            raise ValueError("invalid daily price")
        if values["high"] != max(values.values()) or values["low"] != min(values.values()):
            raise ValueError("inconsistent daily price")
        rows.append(
            {
                "date": session,
                **values,
                "volume": _number(item.get("vol")),
                **{
                    key: _number(item.get(key))
                    for key in ("amount", "pct", "ma5", "ma10", "ma20", "ma60")
                },
            }
        )
    return rows


def _minute_rows(segment, selected):
    if Date.fromisoformat(segment["date"]).isoformat() != selected:
        raise ValueError("wrong minute chart date")
    rows = []
    for item in segment["items"]:
        stamp = item.get("t")
        price = _number(item.get("price"))
        if not re.fullmatch(r"[0-2]\d:[0-5]\d", str(stamp)) or price is None or price <= 0:
            raise ValueError("invalid minute quote")
        rows.append(
            {
                "time": stamp,
                "price": price,
                "average": _number(item.get("avg")),
                "volume": _number(item.get("vol")),
            }
        )
    return rows


def _fetch_chart(day, code):
    compact = day.replace("-", "")
    response = httpx.get(
        CHART_URL,
        params={"code": code, "kind": "both", "date": compact, "end": compact},
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != code:
        raise ValueError("wrong stock chart code")
    result = {}
    for kind in ("day", "min"):
        segment = payload[kind]
        if segment.get("code") != code or not isinstance(segment.get("items"), list):
            raise ValueError("invalid stock chart segment")
        rows = _daily_rows(segment["items"], day) if kind == "day" else _minute_rows(segment, day)
        result[kind] = {
            "date": day,
            "code": code,
            "rows": rows,
            "previousClose": _number(segment.get("preClose")),
        }
    result["day"]["adjustment"] = "forward"
    return result


def read_limit_chart(day, code, kind):
    selected = Date.fromisoformat(day).isoformat()
    if not re.fullmatch(r"\d{6}", code) or kind not in ("day", "min"):
        raise ValueError("invalid stock chart request")
    folder = f"{ROOT}/{selected}/{code}"
    key = f"{folder}/{kind}.json"
    if local_json_revision(key):
        saved = read_local_json(key)
        if saved.get("date") == selected and saved.get("code") == code:
            return saved
    try:
        segments = _fetch_chart(selected, code)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise ResearchProviderError("limit_stock_chart_unavailable") from exc
    for part, data in segments.items():
        if data["rows"]:
            write_local_json(f"{folder}/{part}.json", data)
    return segments[kind]


def get_limit_prices(day: str, code: str):
    return read_limit_chart(day, code, "day")
