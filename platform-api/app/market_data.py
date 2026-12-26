from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from threading import Lock
from uuid import uuid4

from app.config import get_settings
from app.database import connection
from app.schemas import CrossSpreadHistoryPointResponse, CrossSpreadSnapshotResponse

_SNAPSHOT_SAVE_LOCK = Lock()


def save_cross_spread_market_snapshot(
    snapshot: CrossSpreadSnapshotResponse,
    *,
    strategy_key: str,
    strategy_instance_id: str,
) -> None:
    # Sampling is background-owned. Retain the interval guard for overlapping
    # sampler invocations, using the created-time covering index.
    created_at = datetime.now(UTC)
    interval = max(1.0, get_settings().cross_spread_market_snapshot_interval_seconds)
    with _SNAPSHOT_SAVE_LOCK, connection() as db:
        latest = db.execute(
            "SELECT created_at FROM market_spread_snapshots "
            "WHERE strategy_key=? AND strategy_instance_id=? "
            "ORDER BY created_at DESC LIMIT 1",
            (strategy_key, strategy_instance_id),
        ).fetchone()
        if latest is not None:
            try:
                previous = datetime.fromisoformat(str(latest[0])).astimezone(UTC)
            except (TypeError, ValueError):
                previous = None
            if previous is not None and (created_at - previous).total_seconds() < interval:
                return
        db.execute(
            """
            INSERT INTO market_spread_snapshots (
                id, strategy_key, strategy_instance_id,
                left_venue_code, left_symbol, right_venue_code, right_symbol,
                status, left_bid, left_ask, left_mid, right_bid, right_ask, right_mid,
                long_spread, short_spread, funding_rate, usdt_usd,
                buyer_inventory_fee, seller_inventory_fee,
                payload_json, observed_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                strategy_key,
                strategy_instance_id,
                snapshot.bybit.venue,
                snapshot.bybit.symbol,
                snapshot.mt5.venue,
                snapshot.mt5.symbol,
                snapshot.status,
                None,
                None,
                _decimal_text(snapshot.bybit.quote.mid if snapshot.bybit.quote else None),
                None,
                None,
                _decimal_text(snapshot.mt5.quote.mid if snapshot.mt5.quote else None),
                _decimal_text(snapshot.long_spread),
                _decimal_text(snapshot.short_spread),
                _decimal_text(snapshot.metrics.funding_rate),
                _decimal_text(snapshot.metrics.usdt_usd),
                _decimal_text(snapshot.metrics.buyer_inventory_fee),
                _decimal_text(snapshot.metrics.seller_inventory_fee),
                snapshot.model_dump_json(
                    by_alias=True,
                    exclude={
                        venue: {"quote": {"bid", "ask", "last"}} for venue in ("bybit", "mt5")
                    },
                ),
                snapshot.as_of.isoformat(),
                created_at.isoformat(),
            ),
        )


def list_cross_spread_market_history(
    *,
    strategy_key: str,
    limit: int = 200,
) -> list[CrossSpreadHistoryPointResponse]:
    with connection() as db:
        rows = db.execute(
            """
            SELECT observed_at, long_spread, short_spread, left_mid, right_mid
            FROM market_spread_snapshots
            WHERE strategy_key = ?
            ORDER BY observed_at DESC, created_at DESC
            LIMIT ?
            """,
            (strategy_key, limit),
        ).fetchall()
    return [
        CrossSpreadHistoryPointResponse(
            asOf=datetime.fromisoformat(row["observed_at"]),
            longSpread=_optional_decimal(row["long_spread"]),
            shortSpread=_optional_decimal(row["short_spread"]),
            bybitMid=_optional_decimal(row["left_mid"]),
            mt5Mid=_optional_decimal(row["right_mid"]),
        )
        for row in reversed(rows)
    ]


def get_latest_cross_spread_market_snapshot(
    *,
    strategy_key: str,
) -> CrossSpreadSnapshotResponse | None:
    """Return the most recent persisted snapshot, if any.

    Used as a degraded fallback when the Execution Runtime is temporarily
    unavailable, so the UI can keep rendering a stale-but-readable market view
    instead of a blank error page.
    """
    with connection() as db:
        row = db.execute(
            """
            SELECT payload_json
            FROM market_spread_snapshots
            WHERE strategy_key = ?
            ORDER BY observed_at DESC, created_at DESC
            LIMIT 1
            """,
            (strategy_key,),
        ).fetchone()
    if row is None or not row["payload_json"]:
        return None
    try:
        payload = json.loads(row["payload_json"])
        # Marks are sufficient for reporting. Never recreate a tradable quote from them.
        for venue in ("mt5", "bybit"):
            quote = payload[venue].get("quote")
            if quote and "bid" not in quote:
                payload[venue]["quote"] = None
        return CrossSpreadSnapshotResponse.model_validate(payload)
    except Exception:
        return None


def _decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _optional_decimal(value: str | None) -> Decimal | None:
    return Decimal(value) if value not in (None, "") else None
