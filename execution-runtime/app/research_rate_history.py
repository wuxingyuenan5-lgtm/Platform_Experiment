"""Bounded funding pagination; progress is saved only after capture fsync."""

import json
import time
from decimal import Decimal

from app.research_price_history import checkpoint, durable


def _funding_page(client, spool, symbol, start, end, known):
    request = {"category": "linear", "symbol": symbol, "limit": 200, "endTime": end}
    if start is not None:
        request["startTime"] = start
    response = client.get_funding_rate_history(**request)
    if response.get("retCode") != 0:
        raise ValueError("funding history rejected")
    rows = response["result"]["list"]
    rates = {}
    for row in rows:
        stamp = int(row["fundingRateTimestamp"])
        rate = row["fundingRate"]
        if (
            row["symbol"] != symbol
            or not (start or 0) <= stamp <= end
            or stamp in rates
            or not Decimal(rate).is_finite()
        ):
            raise ValueError("unexpected settlement")
        rates[stamp] = rate
    changed = [r for r in rows if known.get(int(r["fundingRateTimestamp"])) != r["fundingRate"]]
    if changed:
        compact = dict(response, result=dict(response["result"], list=changed))
        durable(
            spool,
            spool.capture(
                "funding_settlements",
                f"bybit:linear:{symbol}",
                "public",
                compact,
                mode="backfill",
                source_layer="rest_paginated",
            ),
        )
    return rates


def capture_funding_history(client, spool, symbol, days, *, expected=()):
    """Check the last two settlements and resume after outages, including >200 periods."""
    path = spool.root / ("funding-" + symbol + ".json")
    state = json.loads(path.read_text()) if path.exists() else {}
    now = time.time_ns() // 1_000_000
    floor = state.setdefault("floor", now - days * 86400000)
    recent = {int(k): v for k, v in state.get("recent", {}).items()}
    if not state.get("complete"):
        for _ in range(4):
            end = state.get("end", now)
            page = _funding_page(client, spool, symbol, floor, end, {})
            recent = dict(sorted((recent | page).items())[-2:])
            oldest = min(page, default=floor)
            state.update(end=oldest - 1, recent=recent, complete=len(page) < 200 or oldest <= floor)
            checkpoint(path, state)
            if state["complete"]:
                break
        if not state["complete"]:
            return {"backfill": True}
    # Pre-upgrade cursors only remember the oldest page. Establish the recent edge once.
    if not recent:
        recent = _funding_page(client, spool, symbol, None, now, {})
        if not recent:
            raise ValueError("empty funding history")
        recent = dict(sorted(recent.items())[-2:])
    start = min(recent)
    due = {int(t) for t in expected if t <= now} | set(state.get("missing", []))
    if due:
        start = min(start, min(due))
    # A full page is not evidence of the end of history. Page backwards to both anchors.
    end = now
    found = {}
    while end >= start:
        page = _funding_page(client, spool, symbol, start, end, recent)
        found.update(page)
        if len(page) < 200:
            break
        end = min(page) - 1
    if not recent.keys() <= found.keys():
        raise ValueError("missing settlement overlap")
    missing = sorted(due - found.keys())
    edge = dict(sorted(found.items())[-2:])
    if edge != recent or "recent" not in state or missing != state.get("missing", []):
        state.update(recent=edge, missing=missing)
        checkpoint(path, state)
    return {"through": max(found), "missing": missing}


def capture_borrow_history(client, spool):
    """Archive the venue's fixed USDT VIP0 series, with no user balance fields."""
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


def capture_hourly_open_interest(client, spool, symbol):
    """Fetch native hourly snapshots, overlap one, and catch up in <=200-row windows."""
    hour = 3_600_000
    through = time.time_ns() // 1_000_000 // hour * hour
    path = spool.root / f"open-interest-1h-{symbol}.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    start = state.get("through", through - 167 * hour)
    if start >= through:
        return start
    while start < through:
        end = min(through, start + 199 * hour)
        response = client.get_open_interest(
            category="linear",
            symbol=symbol,
            intervalTime="1h",
            startTime=start,
            endTime=end,
            limit=200,
        )
        result = response.get("result", {})
        if response.get("retCode") != 0 or result.get("symbol") != symbol:
            raise ValueError("hourly open interest rejected")
        values = {}
        for row in result["list"]:
            stamp = int(row["timestamp"])
            size = Decimal(row["openInterest"])
            if (
                not start <= stamp <= end
                or stamp % hour
                or stamp in values
                or not size.is_finite()
                or size < 0
            ):
                raise ValueError("invalid hourly open interest")
            values[stamp] = row
        if not values or ("through" in state and start not in values):
            raise ValueError("missing hourly open interest overlap")
        last = max(values)
        if len(values) != (last - min(values)) // hour + 1:
            raise ValueError("hourly open interest gap")
        changed = [
            values[t]
            for t in sorted(values)
            if t != state.get("through") or values[t]["openInterest"] != state.get("value")
        ]
        if changed:
            durable(
                spool,
                spool.capture(
                    "funding_open_interest",
                    f"bybit:linear:{symbol}",
                    "public",
                    {"symbol": symbol, "rows": changed, "intervalMs": hour},
                    mode="backfill",
                    source_layer="rest_hourly_open_interest",
                ),
            )
            state = {"through": last, "value": values[last]["openInterest"]}
            checkpoint(path, state)
        if last < end:
            raise ValueError("hourly open interest not yet published")
        start = last
    return start
