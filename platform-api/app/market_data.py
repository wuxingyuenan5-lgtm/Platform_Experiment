from __future__ import annotations

from datetime import UTC, datetime, timedelta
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
                _decimal_text(snapshot.bybit.quote.bid if snapshot.bybit.quote else None),
                _decimal_text(snapshot.bybit.quote.ask if snapshot.bybit.quote else None),
                _decimal_text(snapshot.bybit.quote.mid if snapshot.bybit.quote else None),
                _decimal_text(snapshot.mt5.quote.bid if snapshot.mt5.quote else None),
                _decimal_text(snapshot.mt5.quote.ask if snapshot.mt5.quote else None),
                _decimal_text(snapshot.mt5.quote.mid if snapshot.mt5.quote else None),
                _decimal_text(snapshot.long_spread),
                _decimal_text(snapshot.short_spread),
                _decimal_text(snapshot.metrics.funding_rate),
                _decimal_text(snapshot.metrics.usdt_usd),
                _decimal_text(snapshot.metrics.buyer_inventory_fee),
                _decimal_text(snapshot.metrics.seller_inventory_fee),
                snapshot.model_dump_json(by_alias=True),
                snapshot.as_of.isoformat(),
                created_at.isoformat(),
            ),
        )


# Chart ranges for the cross-venue spread. The sampler writes one observation
# per minute, so a range states two things: how far back to read, and how wide
# one plotted bucket is. Bucketing here keeps the browser from loading 24 days
# of rows just to draw 24 points, and it makes every tab show a different
# series instead of relabelling the same tail of raw samples.
CROSS_SPREAD_HISTORY_RANGES: dict[str, tuple[timedelta, timedelta]] = {
    "1m": (timedelta(hours=6), timedelta(minutes=1)),
    "5m": (timedelta(days=1), timedelta(minutes=5)),
    "15m": (timedelta(days=3), timedelta(minutes=15)),
    "1h": (timedelta(days=7), timedelta(hours=1)),
    "4h": (timedelta(days=24), timedelta(hours=4)),
    "1D": (timedelta(days=24), timedelta(days=1)),
}


def _history_point(row) -> CrossSpreadHistoryPointResponse:
    return CrossSpreadHistoryPointResponse(
        asOf=datetime.fromisoformat(row["observed_at"]),
        longSpread=_optional_decimal(row["long_spread"]),
        shortSpread=_optional_decimal(row["short_spread"]),
        bybitMid=_optional_decimal(row["left_mid"]),
        mt5Mid=_optional_decimal(row["right_mid"]),
    )


def _bucket_history(
    rows,
    bucket: timedelta,
) -> list[CrossSpreadHistoryPointResponse]:
    """Collapse raw samples into one close point per bucket."""
    width = max(1, int(bucket.total_seconds()))
    buckets: dict[int, dict] = {}
    for row in rows:
        observed = datetime.fromisoformat(row["observed_at"])
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        record = {
            "asOf": observed,
            "longSpread": _optional_decimal(row["long_spread"]),
            "shortSpread": _optional_decimal(row["short_spread"]),
            "bybitMid": _optional_decimal(row["left_mid"]),
            "mt5Mid": _optional_decimal(row["right_mid"]),
        }
        previous = buckets.get(int(observed.timestamp()) // width)
        # A bucket closes on its last observation that carries a spread. A
        # bucket where every sample is one-sided keeps its final row so a real
        # coverage gap stays visible instead of silently disappearing.
        if previous is None or record["longSpread"] is not None or previous["longSpread"] is None:
            buckets[int(observed.timestamp()) // width] = record
    return [
        CrossSpreadHistoryPointResponse(**buckets[key])
        for key in sorted(buckets)
    ]


def list_cross_spread_market_history(
    *,
    strategy_key: str,
    limit: int = 200,
    range_key: str | None = None,
) -> list[CrossSpreadHistoryPointResponse]:
    if range_key is not None:
        span = CROSS_SPREAD_HISTORY_RANGES.get(range_key)
        if span is None:
            raise ValueError(f"Unsupported cross-spread history range: {range_key}")
        window, bucket = span
        since = (datetime.now(UTC) - window).isoformat()
        with connection() as db:
            rows = db.execute(
                """
                SELECT observed_at, long_spread, short_spread, left_mid, right_mid
                FROM market_spread_snapshots
                WHERE strategy_key = ? AND observed_at >= ?
                ORDER BY observed_at ASC, created_at ASC
                """,
                (strategy_key, since),
            ).fetchall()
        return _bucket_history(rows, bucket)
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
    return [_history_point(row) for row in reversed(rows)]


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
        return CrossSpreadSnapshotResponse.model_validate_json(row["payload_json"])
    except Exception:
        return None


def _decimal_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _optional_decimal(value: str | None) -> Decimal | None:
    return Decimal(value) if value not in (None, "") else None
