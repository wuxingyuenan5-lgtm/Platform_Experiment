"""Daily observations of the archived XAUUSD+ contract specification."""

import json
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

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
    return int(day.timestamp() * 1000), {
        "observedAt": observed.astimezone(UTC).isoformat(timespec="microseconds"),
        "long": str(long),
        "short": str(short),
        "mode": mode,
        "rolloverDay": rollover,
    }


def write_inventory_fees(db, observations):
    db.executemany(
        "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
        "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
        "WHERE json_extract(excluded.payload_json,'$.observedAt') > "
        "json_extract(research_strategy_projection.payload_json,'$.observedAt')",
        [(KIND, SYMBOL, stamp, json.dumps(row, separators=(",", ":"))) for stamp, row in observations],
    )


def inventory_fee_history(since=0):
    with read_only_connection() as db:
        return [json.loads(payload) for (payload,) in db.execute(
            "SELECT payload_json FROM research_strategy_projection "
            "WHERE kind=? AND entity=? AND at_ms>=? ORDER BY at_ms DESC",
            (KIND, SYMBOL, since),
        )]
