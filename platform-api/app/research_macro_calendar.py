"""Read a seven-day economic calendar from Baidu's public, paginated feed."""

from __future__ import annotations

import ssl
from collections import OrderedDict
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from threading import Lock
from time import monotonic
from typing import Any

import httpx
import truststore

_URL = "https://finance.pae.baidu.com/sapi/v1/financecalendar"
_TLS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
_CACHE: OrderedDict[tuple[date, date], tuple[float, dict]] = OrderedDict()
_CACHE_LOCK = Lock()
_WINDOW_LOCKS = [Lock() for _ in range(8)]
_MAX_PAGES = 5
_SOURCE_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError, OSError)


def _request(start: date, end: date, page: int) -> list[dict]:
    response = httpx.get(
        _URL,
        params={
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "pn": page,
            "rn": 100,
            "cate": "economic_data",
            "finClientType": "pc",
        },
        verify=_TLS,
        trust_env=True,
        follow_redirects=False,
        timeout=5,
    )
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or str(body.get("ResultCode")) != "0":
        raise ValueError("invalid source response")
    groups = body["Result"]["calendarInfo"]
    if not isinstance(groups, list):
        raise ValueError("invalid calendar groups")
    return groups


def _field(value: Any) -> str | int | float | None:
    if isinstance(value, str):
        return value.strip() or None
    if type(value) is int or (type(value) is float and isfinite(value)):
        return value
    return None


def _page(group: dict, day: str) -> tuple[list[dict], int | None, bool]:
    total = int(group["total"]) if group.get("total") not in (None, "") else None
    items = group["list"]
    if items is None and total == 0:
        items = []
    if not isinstance(items, list):
        raise ValueError("invalid event list")
    rows = []
    for item in items:
        if not isinstance(item, dict) or (item.get("date") or day) != day or not item.get("title"):
            raise ValueError("invalid event")
        rows.append(
            {
                "date": day,
                "time": _field(item.get("time")),
                "event": item["title"],
                "country": _field(item.get("country")),
                "region": _field(item.get("region")),
                "period": _field(item.get("timePeriod")),
                "importance": _field(item.get("star")),
                "actual": _field(item.get("pubVal")),
                "forecast": _field(item.get("indicateVal")),
                "previous": _field(item.get("formerVal")),
            }
        )
    return rows, total, str(group.get("hasMore")) == "1"


def _fetch(start: date, end: date) -> dict:
    expected = [(start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
    deadline = monotonic() + 15
    try:
        initial = {g["date"]: g for g in _request(start, end, 0) if isinstance(g, dict)}
    except _SOURCE_ERRORS:
        initial = {}
    rows: list[dict] = []
    errors: list[dict] = []
    complete_days = 0
    for day in expected:
        day_rows: list[dict] = []
        try:
            new_rows, total, more = _page(initial[day], day)
            day_rows.extend(new_rows)
            page = 1
            while more or (total is not None and len(day_rows) < total):
                if page >= _MAX_PAGES or monotonic() >= deadline:
                    raise ValueError("incomplete pagination")
                target = date.fromisoformat(day)
                groups = _request(target, target, page)
                group = next(
                    (g for g in groups if isinstance(g, dict) and g.get("date") == day), None
                )
                if not group:
                    raise ValueError("missing continuation")
                new_rows, revised_total, more = _page(group, day)
                if not new_rows:
                    raise ValueError("empty continuation")
                if revised_total is not None:
                    total = revised_total
                day_rows.extend(new_rows)
                page += 1
            if total is not None and len(day_rows) != total:
                raise ValueError("inconsistent source total")
            complete_days += 1
        except _SOURCE_ERRORS:
            errors.append({"date": day, "message": "该日事件未完整取得"})
        rows.extend(day_rows)
    rows.sort(key=lambda row: (row["date"], str(row["time"] or "")))
    if errors:
        status = "partial" if complete_days or rows else "error"
    else:
        status = "ready" if rows else "no_data"
    return {
        "status": status,
        "source": "百度财经日历",
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "fetchedAt": datetime.now(UTC).isoformat(),
        "rows": rows,
        "errors": errors,
    }


def read_macro_calendar(start: date, end: date) -> dict:
    if not 0 <= (end - start).days < 7:
        raise ValueError("macro_calendar_window_too_large")
    key = (start, end)
    # Coalesce simultaneous reads for the same window without locking all readers during HTTP.
    with _WINDOW_LOCKS[hash(key) % len(_WINDOW_LOCKS)]:
        with _CACHE_LOCK:
            entry = _CACHE.get(key)
            if entry and monotonic() < entry[0]:
                return entry[1]
        result = _fetch(start, end)
        if result["status"] == "error":
            return result
        ttl = 300 if result["status"] in {"ready", "no_data"} else 10
        with _CACHE_LOCK:
            _CACHE[key] = (monotonic() + ttl, result)
            _CACHE.move_to_end(key)
            if len(_CACHE) > 64:
                _CACHE.popitem(last=False)
        return result
