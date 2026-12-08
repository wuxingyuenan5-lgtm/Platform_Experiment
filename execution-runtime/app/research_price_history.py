"""Bounded public closed-candle history with a durable restart cursor."""

import json
import os
import time

INTERVAL_MS = 60 * 1000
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

STREAMS = (
    ("linear", "BTCUSDT", "trade"),
    ("spot", "BTCUSDT", "trade"),
    ("linear", "XAUTUSDT", "trade"),
    ("spot", "XAUTUSDT", "trade"),
    ("linear", "ETHUSDT", "trade"),
    ("spot", "ETHUSDT", "trade"),
    ("linear", "BTCUSDT", "mark"),
    ("linear", "XAUTUSDT", "mark"),
)

# A paired basis needs the same symbol on both a spot and a derivative leg, so a
# single-leg stream produces nothing on its own. Newly paired symbols start with
# a bounded depth: the widest chart window is 30 days, and pulling a full year
# first would only delay the first readable point. Existing streams keep the
# operator-configured depth; the cursor only ever extends backwards when the
# requested floor moves earlier.
STREAM_HISTORY_DAYS = {"ETHUSDT": 35, "XAUTUSDT": 35}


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


def capture_prices(client, spool, category, symbol, price_type, days=30, *, interval="1"):
    interval_ms = {"1": INTERVAL_MS, "5": 300000, "60": 3600000, "D": 86400000}[interval]
    resolution = {"1": "1m", "5": "5m", "60": "1h", "D": "1d"}[interval]
    # Resolution is part of cursor identity; a prior overview cannot skip finer history.
    path = spool.root / f"price-{category}-{symbol}-{price_type}-{resolution}.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    server = client.get_server_time()
    if server.get("retCode") != 0:
        raise ValueError("history clock unavailable")
    now_ms = int(server["result"]["timeNano"]) // 1000000
    last_closed = now_ms // interval_ms * interval_ms - interval_ms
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
    start = after + interval_ms
    end = min(last_closed, start + 999 * interval_ms)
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
        outside_window = any(not start <= int(row[0]) <= end for row in rows)
    except (ValueError, TypeError, IndexError):
        outside_window = True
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
            "response": response,
        },
        mode="backfill",
        source_layer="rest_closed_candle",
        quality=["source_window_invalid"] if outside_window else [],
    )
    durable(spool, sequence)
    if outside_window:
        # Retain the rejected source payload; retry this window without advancing.
        raise ValueError("history returned outside requested closed interval")
    state = {
        "floor": floor,
        "through": end,
        "complete": end >= last_closed,
        "returnedRows": len(rows),
        "intervalMs": interval_ms,
        "totalRows": state.get("totalRows", 0) + len(rows),
        "emptyWindows": state.get("emptyWindows", 0) + (not rows),
        "lastReceivedAtMs": str(time.time_ns() // 1000000),
    }
    checkpoint(path, state)
    return state
