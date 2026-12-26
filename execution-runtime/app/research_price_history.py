"""Bounded public closed-candle history with a durable restart cursor."""

import json
import os
import time
from decimal import Decimal, InvalidOperation

INTERVAL_MS = 60 * 1000
# REST may still return a provisional close after the nominal boundary.
CLOSE_GRACE_MS = 5_000
DAILY_SPOT_STREAMS = (("spot", "BTCUSDT", "trade"), ("spot", "ETHUSDT", "trade"))
# ETF history starts in 2024; daily resolution avoids extending minute backfills.
DAILY_HISTORY_DAYS = 1200
FUNDING_RESEARCH_SYMBOLS = tuple(
    base + "USDT"
    for base in (
        "BTC",
        "ETH",
        "SOL",
        "DOGE",
        "XAU",
        "XAUT",
        "PAXG",
        "XAG",
        "NVDA",
        "SPCX",
        "QQQ",
        "MSTR",
        "CRCL",
        "KSTR",
        "UNITREE",
        "ZHONGJI",
        "CXMT",
    )
)
FUNDING_PAIRED_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT", "XAUTUSDT")

# Trade streams are already included in the native five-minute research universe.
MARK_SYMBOLS = ("BTCUSDT", "XAUTUSDT")


def checkpoint(path, state):
    temp = path.with_suffix(".pending")
    with temp.open("w") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def durable(spool, sequence):
    if not sequence:
        raise OSError("history capture refused")
    deadline = time.monotonic() + 10
    while spool.durable_sequence < sequence:
        if spool.error:
            raise OSError("history spool paused")
        if time.monotonic() > deadline:
            raise TimeoutError("history capture fsync timeout")
        time.sleep(0.02)


def _valid_bar(row):
    try:
        op, high, low, close = (Decimal(str(x)) for x in row[1:5])
        return high.is_finite() and 0 < low <= min(op, close) <= max(op, close) <= high
    except (InvalidOperation, TypeError, ValueError):
        return False


def exchange_time_ms(client):
    server = client.get_server_time()
    if server.get("retCode") != 0:
        raise ValueError("history clock unavailable")
    return int(server["result"]["timeNano"]) // 1000000


def capture_prices(
    client, spool, category, symbol, price_type, days=30, *, interval="1", now_ms=None
):
    interval_ms = {"1": INTERVAL_MS, "5": 300000, "60": 3600000, "D": 86400000}[interval]
    resolution = {"1": "1m", "5": "5m", "60": "1h", "D": "1d"}[interval]
    # Resolution is part of cursor identity; a prior overview cannot skip finer history.
    path = spool.root / f"price-{category}-{symbol}-{price_type}-{resolution}.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    if now_ms is None:
        now_ms = exchange_time_ms(client)
    last_closed = (now_ms - CLOSE_GRACE_MS) // interval_ms * interval_ms - interval_ms
    requested_floor = last_closed - days * 86400000 + interval_ms
    floor = int(state.get("floor", requested_floor))
    if requested_floor < floor:
        # A longer retention setting must backfill backwards from the newly
        # requested floor. Reusing the old forward cursor would incorrectly
        # report the stream as complete and leave the archive at its old age.
        floor = requested_floor
        state = {
            **state,
            "floor": floor,
            "through": floor - interval_ms,
            "complete": False,
        }
    # Initial history moves forward, so the same cursor naturally catches up later.
    after = state.get("through", floor - interval_ms)
    if after >= last_closed:
        return {
            **state,
            "lastCheckedAtMs": str(time.time_ns() // 1000000),
            "expectedClosedThroughMs": last_closed,
        }
    # Re-read the previous edge in the same request, without polling unchanged streams.
    recheck = bool(state.get("complete")) and after >= floor
    start = after if recheck else after + interval_ms
    end = min(last_closed, start + 999 * interval_ms)
    count = _window(
        client,
        spool,
        category,
        symbol,
        price_type,
        interval,
        resolution,
        interval_ms,
        start,
        end,
        recheck=recheck,
    )
    state = {
        "floor": floor,
        "through": end,
        "complete": end >= last_closed,
        "returnedRows": count,
        "intervalMs": interval_ms,
        "totalRows": state.get("totalRows", 0) + count - int(recheck),
        "emptyWindows": state.get("emptyWindows", 0) + (not count),
        "lastReceivedAtMs": str(time.time_ns() // 1000000),
    }
    checkpoint(path, state)
    return state


def review_previous_day(client, spool, category, symbol, price_type, interval, now_ms):
    """Read the prior UTC day once, independently of the forward cursor."""
    duration = int(interval) * INTERVAL_MS
    day = (now_ms - CLOSE_GRACE_MS) // 86400000 - 1
    path = spool.root / f"review-{category}-{symbol}-{price_type}-{interval}m.json"
    if path.exists() and json.loads(path.read_text()).get("day") == day:
        return
    start = day * 86400000
    stop = start + 86400000
    while start < stop:
        end = min(stop - duration, start + 999 * duration)
        _window(
            client,
            spool,
            category,
            symbol,
            price_type,
            interval,
            interval + "m",
            duration,
            start,
            end,
            review_day=day,
        )
        start = end + duration
    checkpoint(path, {"day": day})


def _window(
    client,
    spool,
    category,
    symbol,
    price_type,
    interval,
    resolution,
    interval_ms,
    start,
    end,
    *,
    recheck=False,
    review_day=None,
):
    method = getattr(
        client,
        {
            "mark": "get_mark_price_kline",
            "index": "get_index_price_kline",
            "trade": "get_kline",
        }[price_type],
    )
    response = method(
        category=category, symbol=symbol, interval=interval, start=start, end=end, limit=1000
    )
    if response.get("retCode") != 0:
        raise ValueError("historical prices rejected")
    rows = response.get("result", {}).get("list", [])
    try:
        stamps = [int(row[0]) for row in rows]
        outside_window = any(not start <= stamp <= end for stamp in stamps)
    except (ValueError, TypeError, IndexError):
        outside_window, stamps = True, []
    result = response.get("result", {})
    invalid_window = (
        outside_window
        or result.get("symbol", symbol) != symbol
        or result.get("category", category) != category
        or sorted(stamps) != list(range(start, end + interval_ms, interval_ms))
        or any(not _valid_bar(row) for row in rows)
    )
    sequence = spool.capture(
        "price_history",
        f"bybit:{category}:{symbol}:{price_type}:{resolution}",
        "public",
        {
            "category": category,
            "symbol": symbol,
            "priceType": price_type,
            "intervalMs": str(interval_ms),
            "requestedFromMs": str(start),
            "requestedThroughMs": str(end),
            **({"recheckThroughMs": str(start)} if recheck else {}),
            **({"reviewDay": review_day} if review_day is not None else {}),
            "response": response,
        },
        mode="backfill",
        source_layer="rest_closed_candle",
        quality=["source_window_invalid"] if invalid_window else [],
    )
    durable(spool, sequence)
    if outside_window:
        # Retain the rejected source payload; retry this window without advancing.
        raise ValueError("history returned outside requested closed interval")
    if invalid_window:
        raise ValueError("incomplete or mismatched closed price window")
    return len(rows)
