"""Daily observations of the archived XAUUSD+ contract specification."""

import json
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from app.strategy_cross_spread_sessions import utc_open
from app.strategy_research_database import read_only_connection

SYMBOL = "XAUUSD+"
KIND = "mt5_inventory_fee"
BEIJING = timezone(timedelta(hours=8))


def inventory_fee_observation(event):
    payload = event.get("payload", {})
    if (
        event.get("ingestionMode") != "realtime"
        or payload.get("symbol") != SYMBOL
        or payload.get("server") != "Bybit-Live-2"
    ):
        return None
    spec = payload.get("specification", {})
    try:
        observed = datetime.fromisoformat(event["runtimeReceivedAt"])
        if observed.utcoffset() is None:
            return None
        long = Decimal(spec["swap_long"])
        short = Decimal(spec["swap_short"])
        mode = int(spec["swap_mode"])
        rollover = int(spec["swap_rollover3days"])
    except (InvalidOperation, KeyError, TypeError, ValueError):
        return None
    if not long.is_finite() or not short.is_finite() or mode < 0 or not 0 <= rollover <= 6:
        return None
    day = observed.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
    row = {
        "observedAt": observed.astimezone(UTC).isoformat(timespec="microseconds"),
        "long": str(long),
        "short": str(short),
        "mode": mode,
        "rolloverDay": rollover,
    }
    basis = rollover_basis(event, observed)
    if basis is not None:
        row.update(basis)
    return int(day.timestamp() * 1000), row


def rollover_basis(event, observed):
    payload = event["payload"]
    spec = payload["specification"]
    clock = payload.get("nativeClockEvidence") or {}
    if (
        event.get("quality")
        or payload.get("timeConversionVersion") != "mt5-observed-utc-offset.v1"
        or clock.get("symbol") != SYMBOL
        or clock.get("collectorSessionId") != event.get("collectorSessionId")
        or spec.get("currency_profit") != "USD"
    ):
        return None
    try:
        tick = max(payload["ticks"], key=lambda row: int(row["time_msc"]))
        native = int(tick["time_msc"])
        delay = int(observed.timestamp() * 1000) - (native - int(clock["nativeUtcOffsetMs"]))
        bid, ask = Decimal(tick["bid"]), Decimal(tick["ask"])
        point = Decimal(spec["point"])
        contract = Decimal(spec["trade_contract_size"])
        if not all(x.is_finite() and x > 0 for x in (bid, ask, point, contract)):
            return None
        if bid > ask or not 0 <= delay <= 120_000:
            return None
        native_midnight = (native // 86_400_000 + 1) * 86_400
        cutoff = utc_open(native_midnight)
        trade_day = datetime.fromtimestamp(native_midnight - 86400, UTC).date()
    except (ArithmeticError, KeyError, ValueError, TypeError, OverflowError):
        return None
    if cutoff is None or trade_day.weekday() >= 5:
        return None
    return {
        "settlesAt": cutoff * 1000,
        "weekday": (trade_day.weekday() + 1) % 7,
        "point": str(point),
        "contractSize": str(contract),
        "referencePrice": str((bid + ask) / 2),
    }


def write_inventory_fees(db, observations):
    db.executemany(
        "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
        "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
        "WHERE json_extract(excluded.payload_json,'$.observedAt') > "
        "json_extract(research_strategy_projection.payload_json,'$.observedAt') "
        "OR (json_extract(excluded.payload_json,'$.observedAt') = "
        "json_extract(research_strategy_projection.payload_json,'$.observedAt') "
        "AND json_type(excluded.payload_json,'$.settlesAt')='integer' "
        "AND json_type(research_strategy_projection.payload_json,'$.settlesAt') IS NULL)",
        [(KIND, SYMBOL, stamp, json.dumps(row, separators=(",", ":"))) for stamp, row in observations],
    )


def inventory_fee_history(since=0):
    with read_only_connection() as db:
        return [json.loads(payload) for (payload,) in db.execute(
            "SELECT payload_json FROM research_strategy_projection "
            "WHERE kind=? AND entity=? AND at_ms>=? ORDER BY at_ms DESC",
            (KIND, SYMBOL, since),
        )]
