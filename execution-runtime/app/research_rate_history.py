"""Bounded funding pagination; progress is saved only after capture fsync."""

import json
import os
import time


def capture_funding_history(client, spool, symbol, days):
    path = spool.root / ("funding-" + symbol + ".json")
    state = json.loads(path.read_text()) if path.exists() else {}
    now_ms = time.time_ns() // 1_000_000
    floor = state.get("floor", now_ms - days * 86400000)
    end = state.get("end", now_ms)
    complete = state.get("complete", False)
    for _ in range(1 if complete else 4):
        arguments = {"category": "linear", "symbol": symbol, "limit": 200}
        if not complete:
            arguments.update(endTime=end, startTime=floor)
        history = client.get_funding_rate_history(**arguments)
        rows = history.get("result", {}).get("list", [])
        if history.get("retCode") != 0:
            raise ValueError("funding history rejected")
        accepted = spool.capture(
            "funding_settlements",
            f"bybit:linear:{symbol}",
            "public",
            history,
            mode="backfill",
            source_layer="rest_paginated",
        )
        if not accepted:
            return
        deadline = time.monotonic() + 5
        while spool.durable_sequence < accepted and not spool.error:
            if time.monotonic() > deadline:
                raise TimeoutError("funding capture is not durable")
            time.sleep(0.02)
        if spool.error:
            raise OSError("funding capture paused")
        if complete:
            return
        oldest = min((int(row["fundingRateTimestamp"]) for row in rows), default=floor)
        finished = not rows or len(rows) < 200 or oldest <= floor
        if oldest > end:
            raise ValueError("funding pagination did not move backwards")
        end = oldest - 1
        temp = path.with_suffix(".pending")
        with temp.open("w") as file:
            file.write(json.dumps({"floor": floor, "end": end, "complete": finished}))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, path)
        if finished:
            return


def capture_borrow_history(client, spool):
    """Archive the venue's fixed USDT VIP0 series, with no user balance fields."""
    from app.research_price_history import checkpoint, durable

    path = spool.root / "borrow-usdt-vip0-history.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    now_ms = time.time_ns() // 1_000_000
    day = 86_400_000
    earliest = now_ms - 179 * day
    if state.get("checked", 0) > now_ms - day:
        return
    start = max(earliest, state.get("through", earliest) - 3_600_000)
    while start < now_ms:
        end = min(now_ms, start + 30 * day - 1)
        response = client.spot_margin_trade_get_historical_interest_rate(
            currency="USDT",
            vipLevel="No%20VIP",
            startTime=start,
            endTime=end,
        )
        if response.get("retCode") != 0:
            raise ValueError("public VIP0 historical rate unavailable")
        rows = response["result"]["list"]
        fields = ("timestamp", "currency", "vipLevel", "hourlyBorrowRate")
        if any(
            row["currency"] != "USDT"
            or row["vipLevel"] not in ("No VIP", "VIP 0", "0")
            or not start <= int(row["timestamp"]) <= end
            for row in rows
        ):
            raise ValueError("unexpected source in public VIP0 rate history")
        if rows:
            durable(
                spool,
                spool.capture(
                    "borrow_history",
                    "bybit:borrow",
                    "public",
                    {"rows": [{key: row[key] for key in fields} for row in rows]},
                    mode="backfill",
                    source_layer="public_vip0_usdt_hourly_history",
                ),
            )
        checkpoint(path, {"through": end, "checked": now_ms if end == now_ms else 0})
        start = end + 1


def capture_daily_open_interest(client, spool, symbols):
    """Refresh the official daily quantity series after the UTC day boundary."""
    from app.research_price_history import checkpoint, durable

    path = spool.root / "funding-daily-open-interest.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    day = (time.time_ns() // 1_000_000) // 86_400_000
    if state.get("utcDay") == day:
        return
    for symbol in symbols:
        response = client.get_open_interest(
            category="linear", symbol=symbol, intervalTime="1d", limit=7
        )
        result = response.get("result", {})
        if response.get("retCode") != 0 or result.get("symbol") != symbol:
            raise ValueError("daily open interest rejected")
        rows = result["list"]
        if rows:
            durable(
                spool,
                spool.capture(
                    "funding_open_interest",
                    f"bybit:linear:{symbol}",
                    "public",
                    {"symbol": symbol, "rows": rows},
                    mode="backfill",
                    source_layer="rest_daily_open_interest",
                ),
            )
    checkpoint(path, {"utcDay": day})
