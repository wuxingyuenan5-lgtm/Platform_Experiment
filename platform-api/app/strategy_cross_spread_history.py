"""Closed broker M5 bars for research. Never substitute observed quotes for closes."""

import json
from decimal import Decimal

import httpx

from app import runtime_transport
from app import strategy_research_repository as repository
from app.config import get_settings
from app.strategy_cross_spread_sessions import BAR_MS, utc_open

KIND = repository.MT5_CANDLE_KIND
M5 = repository.MT5_M5_ENTITY
SERVER = "Bybit-Live-2"


def broker_candle(server, native, utc, close):
    return (
        KIND,
        M5,
        utc * 1000 + BAR_MS,
        {
            "close": str(close),
            "nativeOpenTime": native,
            "utcOpenTime": utc,
            "source": "mt5-fixed-account-m5",
            "server": server,
            "symbol": "XAUUSD+",
            "timeConversion": "bybit-server-sunday-dst.v1",
        },
    )


def fetch_closed_bars(now_ms):
    """Resume only an already verified import and recheck recent bars for late arrivals."""
    anchor = repository.latest_mt5_close_ms()
    if anchor is None or now_ms < anchor + BAR_MS:
        return []
    endpoint = httpx.URL(get_settings().runtime_base_url)
    if endpoint.host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("local fixed-account Runtime required")
    count = min(35_000, (now_ms - anchor) // BAR_MS + 288)
    response = runtime_transport.get(
        str(endpoint).rstrip("/") + "/v1/market-data/xauusd-intraday",
        params={"timeframe": "M5", "position": "1", "count": str(count)},
        timeout=30,
    )
    response.raise_for_status()
    data = response.json()
    if (
        data["server"] != SERVER
        or data["symbol"] != "XAUUSD+"
        or data["timeframe"] != "M5"
        or data["closedOnly"] is not True
        or data["startPosition"] != 1
    ):
        raise ValueError("unexpected MT5 history source")
    bars = {}
    for row in data["rows"]:
        native = int(row["time"])
        close = Decimal(str(row["close"]))
        if native * 1000 % BAR_MS or not close.is_finite() or close <= 0:
            raise ValueError("invalid MT5 close")
        utc = utc_open(native)
        if utc is None:
            continue
        bar = broker_candle(SERVER, native, utc, close)
        if bar[2] > now_ms or bar[2] in bars:
            raise ValueError("future or duplicate MT5 close")
        bars[bar[2]] = bar
    if anchor not in bars:
        raise ValueError("no MT5 overlap, verify native history before resuming")
    existing = repository.mt5_candle_payloads(min(bars), max(bars))
    for stamp, raw in existing:
        if stamp not in bars:
            continue
        old = json.loads(raw)
        new = bars.pop(stamp)[3]
        if (
            old["server"] != SERVER
            or old["nativeOpenTime"] != new["nativeOpenTime"]
            or Decimal(old["close"]) != Decimal(new["close"])
        ):
            raise ValueError("MT5 historical close mismatch")
    return [bars[stamp] for stamp in sorted(bars)]


def insert_closed_bars(bars):
    return repository.insert_unseen_mt5_candles(bars)
