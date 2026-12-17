"""Read a bounded economic calendar from WallstreetCN's public data feed."""

from __future__ import annotations

import logging
import re
import ssl
from collections import OrderedDict
from datetime import UTC, date, datetime, time, timedelta, timezone
from math import isfinite
from threading import Lock
from time import monotonic
from typing import Any

import httpx
import truststore

_URL = "https://api-one-wscn.awtmt.com/apiv1/finance/macrodatas"
_SOURCE = "华尔街见闻财经日历"
_BEIJING = timezone(timedelta(hours=8))
_LOGGER = logging.getLogger(__name__)
_TLS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
_CACHE: OrderedDict[tuple[date, date], tuple[float, dict]] = OrderedDict()
_CACHE_LOCK = Lock()
_WINDOW_LOCKS = [Lock() for _ in range(8)]
_SOURCE_ERRORS = (httpx.HTTPError, ValueError, KeyError, TypeError, OSError, OverflowError)


def _request(start: date, end: date) -> list[dict]:
    response = httpx.get(
        _URL,
        params={
            "start": int(datetime.combine(start, time.min, _BEIJING).timestamp()),
            "end": int(datetime.combine(end, time(23, 59, 59), _BEIJING).timestamp()),
        },
        verify=_TLS,
        trust_env=True,
        follow_redirects=False,
        timeout=5,
    )
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or str(body.get("code")) != "20000":
        raise ValueError("invalid source response")
    items = body["data"]["items"]
    if not isinstance(items, list):
        raise ValueError("invalid event list")
    return items


def _field(value: Any) -> str | int | float | None:
    if isinstance(value, str):
        return value.strip() or None
    if type(value) is int or (type(value) is float and isfinite(value)):
        return value
    return None


def _normalize(item: dict, timestamp: datetime) -> dict:
    title = _field(item.get("title"))
    if not isinstance(title, str):
        raise ValueError("invalid event title")
    unit = _field(item.get("unit"))

    def measurement(key: str) -> str | int | float | None:
        value = _field(item.get(key))
        if isinstance(unit, str) and value is not None and re.fullmatch(r"[+-]?[\d,]+(?:\.\d+)?", str(value)):
            return f"{value}{unit}"
        return value

    return {
        "date": timestamp.date().isoformat(),
        "time": timestamp.strftime("%H:%M"),
        "event": title,
        "country": _field(item.get("country")),
        "region": _field(item.get("country")),
        "period": _field(item.get("period")),
        "importance": _field(item.get("importance")),
        "actual": measurement("actual"),
        "forecast": measurement("forecast"),
        "previous": measurement("previous"),
    }


def _fetch(start: date, end: date) -> dict:
    expected = [(start + timedelta(days=n)).isoformat() for n in range((end - start).days + 1)]
    rows: list[dict] = []
    missing: set[str] = set()
    try:
        items = _request(start, end)
    except _SOURCE_ERRORS as exc:
        status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        _LOGGER.warning("Macro calendar source failed (%s, status=%s)", type(exc).__name__, status_code)
        items = []
        missing.update(expected)
    for item in items:
        day = None
        try:
            if not isinstance(item, dict) or "calendar_type" not in item:
                raise ValueError("invalid calendar item")
            if item["calendar_type"] != "FD" or item.get("deleted_at"):
                continue
            timestamp = datetime.fromtimestamp(int(item["public_date"]), _BEIJING)
            day = timestamp.date().isoformat()
            if day in expected:
                rows.append(_normalize(item, timestamp))
        except _SOURCE_ERRORS:
            missing.update([day] if day else expected)
    rows.sort(key=lambda row: (row["date"], row["time"]))
    if missing:
        status = "partial" if rows or len(missing) < len(expected) else "error"
    else:
        status = "ready" if rows else "no_data"
    return {
        "status": status,
        "source": _SOURCE,
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "fetchedAt": datetime.now(UTC).isoformat(),
        "rows": rows,
        "errors": [{"date": day, "message": "该日事件未完整取得"} for day in sorted(missing)],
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
