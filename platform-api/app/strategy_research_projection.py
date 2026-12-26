"""Rebuildable serving data, incrementally projected from sealed research shards.

Raw events remain in Parquet. SQLite contains minute observations and spread
seconds only. A crash before cursor publication replays idempotent upserts.
No HTTP read rebuilds this projection or contacts a venue.
"""

import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal

from app.strategy_cross_spread_sessions import BAR_MS, closure_at, session_edges
from app.strategy_inventory_fees import inventory_fee_observation, write_inventory_fees
from app.strategy_research_database import connection, read_only_connection
from app.strategy_research_repository import assert_sqlite_safe, now, root_path
from app.strategy_research_series import (
    FUNDING_BASIS_METHOD,
    FUNDING_PAIR,
    normalize_funding_archive_row,
    quantile,
    sampling_name,
    seconds_series,
    spread_close,
    time_ms,
)

# The funding page currently exposes these paired instruments.  Keeping the
# list in the projection worker (rather than in the Web client) makes the
# persisted basis read model the single owner of the supported universe.
FUNDING_BASIS_SYMBOLS = ("XAUT", "BTC", "ETH", "CRCL", "MSTR")

# The v0.18.0 research universe is distinct from execution-eligible pairs.
FUNDING_RESEARCH_GROUPS = (
    ("crypto", "主流加密", ("BTC", "ETH", "SOL", "DOGE")),
    ("commodity", "商品", ("XAU", "XAUT", "PAXG", "XAG")),
    ("us_equity", "美股及ETF", ("NVDA", "SPCX", "QQQ", "MSTR", "CRCL")),
    ("cn_related", "A股相关", ("KSTR", "UNITREE", "ZHONGJI", "CXMT")),
)
FUNDING_RESEARCH_SYMBOLS = frozenset(
    symbol for _, _, items in FUNDING_RESEARCH_GROUPS for symbol in items
)
CORE_TRADE_LEGS = {"BTCUSDT:linear:trade", "BTCUSDT:spot:trade", "XAUTUSDT:linear:trade"}
DAY_MS = 86_400_000
HOUR_MS = 3_600_000
HISTORY_BUCKETS = {
    "5m": 300_000,
    "15m": 900_000,
    "1h": HOUR_MS,
    "4h": 4 * HOUR_MS,
    "8h": 8 * HOUR_MS,
    "1d": DAY_MS,
}
HISTORY_WINDOW_DAYS = {"7d": 7, "30d": 30, "90d": 90}


def compact_borrow_profile(row):
    payload = row.get("payload") or {}
    result = payload.get("result") or {}
    tiers = [
        {
            "vipLevel": tier.get("vipLevel"),
            "list": [
                {
                    key: item[key]
                    for key in ("currency", "vipLevel", "hourlyBorrowRate", "timestamp")
                    if key in item
                }
                for item in tier.get("list", [])
                if item.get("currency") == "USDT"
            ],
        }
        for tier in result.get("vipCoinList", [])
        if tier.get("vipLevel") in ("No VIP", "VIP 0", "0")
    ]
    return {**row, "payload": {"result": {"vipCoinList": tiers}}}


def history_window_start(window, now_ms):
    if window == "3y":
        today = datetime.fromtimestamp(now_ms / 1000, UTC)
        day = 28 if (today.month, today.day) == (2, 29) else today.day
        return int(today.replace(year=today.year - 3, day=day).timestamp() * 1000)
    return now_ms - HISTORY_WINDOW_DAYS[window] * DAY_MS if window != "all" else 0


def cross_spread_history(window, now_ms, resolution="15m", mode="initial"):
    """Match native M5 closes and apply the requested session policy before sampling."""
    paired_closes = """
        SELECT c.at_ms, json_extract(p.payload_json, '$.close') AS perpetual,
            json_extract(c.payload_json, '$.close') AS broker,
            json_extract(c.payload_json, '$.source') AS source
        FROM research_strategy_projection c
        CROSS JOIN research_strategy_projection p
        ON p.kind='funding_research_candle' AND p.entity='XAUTUSDT:linear:trade:5'
            AND p.at_ms=c.at_ms
        WHERE c.kind='mt5_research_candle' AND c.entity='XAUUSD+:M5'
            AND c.at_ms BETWEEN ? AND ?
          AND CAST(json_extract(c.payload_json, '$.close') AS REAL) > 0
          AND CAST(json_extract(p.payload_json, '$.close') AS REAL) > 0
    """
    bucket_ms = HISTORY_BUCKETS[resolution]
    with read_only_connection() as db:
        first = (
            db.execute(
                "SELECT at_ms FROM (" + paired_closes + ") ORDER BY at_ms LIMIT 1", (0, now_ms)
            ).fetchone()
            if window == "all"
            else None
        )
        last = db.execute(
            "SELECT at_ms FROM (" + paired_closes + ") ORDER BY at_ms DESC LIMIT 1", (0, now_ms)
        ).fetchone()
        lo = (
            (first[0] if first else now_ms)
            if window == "all"
            else history_window_start(window, now_ms)
        )
        closures, boundary_bars = session_edges(db, lo, now_ms)
        starts = [interval.start for interval in closures]
        # Apply the edge guard to native 5-minute bars before aggregating.
        samples = {}
        selected_closes = paired_closes
        params = (bucket_ms, lo, now_ms)
        if mode == "filtered":
            selected_closes += " AND c.at_ms NOT IN (SELECT value FROM json_each(?))"
            params += (json.dumps(sorted(boundary_bars)),)
        aligned = db.execute(
            "SELECT at_ms, perpetual, broker, source, ((at_ms-1)/?)*? AS bucket FROM ("
            + selected_closes
            + ") GROUP BY bucket HAVING at_ms=MAX(at_ms) ORDER BY at_ms",
            (bucket_ms, *params),
        )
        for stamp, perpetual, broker, source, bucket in aligned:
            samples[bucket] = (stamp, perpetual, broker, source, None)
        if mode == "raw":
            for interval in closures:
                if interval.end < lo or interval.start >= now_ms:
                    continue
                exchange = db.execute(
                    "SELECT at_ms, json_extract(payload_json,'$.close'), ((at_ms-1)/?)*? AS bucket "
                    "FROM research_strategy_projection "
                    "WHERE kind='funding_research_candle' AND entity='XAUTUSDT:linear:trade:5' "
                    "AND at_ms BETWEEN ? AND ? "
                    "AND CAST(json_extract(payload_json,'$.close') AS REAL)>0 "
                    "GROUP BY bucket HAVING at_ms=MAX(at_ms) ORDER BY at_ms",
                    (bucket_ms, bucket_ms, max(lo, interval.start + 1), min(now_ms, interval.end)),
                )
                for stamp, perpetual, bucket in exchange:
                    if bucket not in samples or stamp > samples[bucket][0]:
                        samples[bucket] = (stamp, perpetual, interval.broker, None, interval.start)

    close_points = []
    values = []
    previous = None
    reference_mt5_close = None
    for bucket in sorted(samples):
        stamp, perpetual, broker, source, carried_at = samples[bucket]
        reference_mt5_close = str(broker)
        spread = Decimal(perpetual) - Decimal(broker)
        values.append(spread)
        point = {
            "at": stamp,
            "bucket": bucket,
            "spread": str(spread),
            "ratePct": str((spread / Decimal(broker) * 100).quantize(Decimal("0.00000001"))),
            "fromTicks": source == "mt5-native-ticks-last-bid",
        }
        if carried_at is not None:
            point["mt5CarryAt"] = carried_at
        if previous is not None and bucket - previous > bucket_ms:
            guard = BAR_MS if mode == "filtered" else 0
            closed = closure_at(closures, starts, previous + bucket_ms + guard)
            if mode == "raw" or closed is None or bucket > closed.end + guard:
                point["breakBefore"] = True
        close_points.append(point)
        previous = bucket
    mean = sum(values) / len(values) if values else None
    variance = sum((value - mean) ** 2 for value in values) / len(values) if values else None
    return {
        "windowStart": lo,
        "windowEnd": now_ms,
        "bucketMs": bucket_ms,
        "archiveThrough": max(close_points[-1]["at"], last[0] if last else 0)
        if mode == "raw" and close_points
        else (last[0] if last else None),
        "points": [],
        "closePoints": close_points,
        "referenceMt5Close": reference_mt5_close,
        "distribution": {
            "sampleCount": len(values),
            "p10": quantile(values, ".1"),
            "p25": quantile(values, ".25"),
            "p50": quantile(values, ".5"),
            "p75": quantile(values, ".75"),
            "p90": quantile(values, ".9"),
            "mean": str(mean) if mean is not None else None,
            "stdDev": str(variance.sqrt()) if variance is not None else None,
            "minimum": str(min(values)) if values else None,
            "maximum": str(max(values)) if values else None,
            "latestPercentile": str(
                Decimal(
                    sum(x < values[-1] for x in values) * 2 + sum(x == values[-1] for x in values)
                )
                / (2 * len(values))
            )
            if values
            else None,
        },
    }


def _funding_candle_points(entity, lo, hi, bucket):
    closes = {}
    with read_only_connection() as db:
        keyword = "funding_research_candle"
        five = entity + ":5"

        def add(kind, key, start, end, *, native_interval=False):
            if start > end:
                return
            if native_interval:
                rows = db.execute(
                    "SELECT at_ms, json_extract(payload_json, '$.close') "
                    "FROM research_strategy_projection "
                    "WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ? ORDER BY at_ms",
                    (kind, key, start, end),
                )
            else:
                rows = db.execute(
                    "SELECT p.at_ms, json_extract(p.payload_json, '$.close') "
                    "FROM (SELECT MAX(at_ms) AS at_ms FROM research_strategy_projection "
                    "WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ? GROUP BY (at_ms-1)/?) b "
                    "CROSS JOIN research_strategy_projection p ON "
                    "p.kind=? AND p.entity=? AND p.at_ms=b.at_ms",
                    (kind, key, start, end, bucket, kind, key),
                )
            closes.update((stamp, close) for stamp, close in rows if close is not None)

        for suffix, interval in ((":D", DAY_MS), (":60", HOUR_MS), (":5", HISTORY_BUCKETS["5m"])):
            add(keyword, entity + suffix, lo, hi, native_interval=interval >= bucket)
        if bucket < DAY_MS:
            first = db.execute(
                "SELECT at_ms FROM research_strategy_projection "
                "WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ? ORDER BY at_ms LIMIT 1",
                (keyword, five, lo, hi),
            ).fetchone()
            if first is None:
                add("historical_candle", entity, lo, hi)
            else:
                last = db.execute(
                    "SELECT at_ms FROM research_strategy_projection "
                    "WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ? "
                    "ORDER BY at_ms DESC LIMIT 1",
                    (keyword, five, lo, hi),
                ).fetchone()[0]
                # One-minute sources precede the native M5 archive or extend its live tail.
                add("historical_candle", entity, lo, first[0] - HISTORY_BUCKETS["5m"])
                add("historical_candle", entity, last + 1, hi)
    return closes


def _last_per_bucket(values, bucket):
    result = {}
    for stamp, value in sorted(values.items()):
        result[(stamp - 1) // bucket] = (stamp, value)
    return list(result.values())


def _daily_funding_closes(entity, lo, hi):
    # Probe only calendar boundaries via the projection primary key. The exact
    # M5 close covers closed days whose native D candle has yet to be archived.
    with read_only_connection() as db:
        rows = db.execute(
            """
            WITH RECURSIVE boundaries(at_ms) AS (
                SELECT ? WHERE ? <= ?
                UNION ALL SELECT at_ms + ? FROM boundaries WHERE at_ms + ? <= ?
            )
            SELECT b.at_ms, coalesce(json_extract(d.payload_json,'$.close'),
                                    json_extract(m.payload_json,'$.close'))
            FROM boundaries b
            LEFT JOIN research_strategy_projection d ON d.kind='funding_research_candle'
                AND d.entity=? AND d.at_ms=b.at_ms
            LEFT JOIN research_strategy_projection m ON m.kind='funding_research_candle'
                AND m.entity=? AND m.at_ms=b.at_ms
            WHERE d.at_ms IS NOT NULL OR m.at_ms IS NOT NULL
            """,
            (lo, lo, hi, DAY_MS, DAY_MS, hi, entity + ":D", entity + ":5"),
        )
        return {stamp: close for stamp, close in rows if close is not None}


def _settlement_buckets(settlements, lo, bucket):
    totals = {}
    for row in settlements:
        payload = row["payload"]
        at = int(payload["fundingRateTimestamp"])
        if at < lo:
            continue
        stamp = at // bucket * bucket
        total, count = totals.get(stamp, (Decimal(0), 0))
        totals[stamp] = (total + Decimal(payload["fundingRate"]), count + 1)
    return [[stamp, str(total), count] for stamp, (total, count) in totals.items()]


def funding_board_settlements(hi):
    stats = {}
    with read_only_connection() as db:
        for symbol in FUNDING_RESEARCH_SYMBOLS:
            entity = symbol + "USDT"
            latest = db.execute(
                "SELECT at_ms, json_extract(payload_json, '$.payload.fundingRate') "
                "FROM research_strategy_projection WHERE kind='funding_settlement' "
                "AND entity=? AND at_ms<=? ORDER BY at_ms DESC LIMIT 1",
                (entity, hi),
            ).fetchone()
            rows = db.execute(
                "SELECT at_ms, json_extract(payload_json, '$.payload.fundingRate') "
                "FROM research_strategy_projection WHERE kind='funding_settlement' "
                "AND entity=? AND at_ms BETWEEN ? AND ?",
                (entity, hi - 90 * DAY_MS, hi),
            )
            recent = [(stamp, Decimal(rate)) for stamp, rate in rows]
            summary = {
                "lastSettledAt": latest[0] if latest else None,
                "lastSettledRate": latest[1] if latest else None,
            }
            for days in (7, 30, 90):
                rates = [rate for stamp, rate in recent if stamp > hi - days * DAY_MS]
                summary[f"total{days}d"] = str(sum(rates)) if rates else None
            stats[symbol] = summary
    return stats


def funding_research_history(symbol, view, resolution, lo, hi):
    bucket = HISTORY_BUCKETS[resolution]
    perp = f"{symbol}USDT"
    if view == "settlements":
        return {
            "bucketMs": bucket,
            "funding": _settlement_buckets(
                read_projection("funding_settlement", perp, lo, hi), lo, bucket
            ),
        }
    if view == "borrow":
        return {
            "bucketMs": bucket,
            "borrowRows": read_projection(
                "borrow_profile", "Bybit", lo, hi, interval_ms=bucket, close_buckets=False
            ),
        }
    if view == "basis":
        legs = [perp + ":" + category + ":trade" for category in ("spot", "linear")]
        if bucket == DAY_MS:
            first_boundary = max(DAY_MS, (lo + DAY_MS - 1) // DAY_MS * DAY_MS)
            spot, linear = [_daily_funding_closes(leg, first_boundary, hi) for leg in legs]
        else:
            spot, linear = [_funding_candle_points(leg, lo, hi, bucket) for leg in legs]
        close_basis = {
            stamp: str(Decimal(spot[stamp]) - Decimal(linear[stamp]))
            for stamp in spot.keys() & linear.keys()
        }
        rows = _last_per_bucket(close_basis, bucket)
        empty_reason = None
        if not spot:
            with read_only_connection() as db:
                has_spot = db.execute(
                    "SELECT 1 FROM research_strategy_projection "
                    "WHERE kind='funding_research_candle' AND entity IN (?, ?, ?) LIMIT 1",
                    tuple(legs[0] + ":" + interval for interval in ("5", "60", "D")),
                ).fetchone()
            if has_spot is None:
                empty_reason = "no_spot_history"
        return {
            "bucketMs": bucket,
            "basis": [
                {
                    "at": stamp,
                    "closeBasis": value,
                    "ratePct": str(
                        (Decimal(value) / Decimal(spot[stamp]) * 100).quantize(Decimal("0.00000001"))
                    ) if Decimal(spot[stamp]) > 0 else None,
                }
                for stamp, value in rows
            ],
            "referenceSpotClose": spot[rows[-1][0]] if rows else None,
            "emptyReason": empty_reason,
        }
    linear = _funding_candle_points(perp + ":linear:trade", lo, hi, bucket)
    if view == "oi":
        daily = {
            int(row["closeTimeMs"]): row["close"]
            for row in read_projection("funding_research_candle", perp + ":linear:trade:D", lo, hi)
        }
        return {
            "bucketMs": bucket,
            "price": _last_per_bucket(linear, bucket),
            "openInterest": [
                [stamp, row["openInterest"], linear.get(stamp, daily.get(stamp))]
                for row in read_projection("funding_research_oi", perp, lo, hi)
                for stamp in [int(row["timestamp"])]
            ],
        }
    if view == "trend":
        settlements = read_projection("funding_settlement", perp, min(lo, hi - 30 * DAY_MS), hi)
        visible_settlements = [
            [int(payload["fundingRateTimestamp"]), payload["fundingRate"]]
            for row in settlements
            for payload in [row["payload"]]
            if int(payload["fundingRateTimestamp"]) >= lo
        ]
        recent = [
            Decimal(r["payload"]["fundingRate"])
            for r in settlements
            if int(r["payload"]["fundingRateTimestamp"]) > hi - 30 * DAY_MS
        ]
        positive = sorted((rate for rate in recent if rate > 0), reverse=True)
        top_count = (len(recent) + 9) // 10
        streak = 0
        for rate in reversed(recent):
            if rate <= 0:
                break
            streak += 1
        return {
            "bucketMs": bucket,
            "price": _last_per_bucket(linear, bucket),
            "funding": _settlement_buckets(settlements, lo, bucket),
            "settlementPoints": visible_settlements,
            "openInterest": [
                [int(row["timestamp"]), row["openInterest"]]
                for row in read_projection("funding_research_oi", perp, lo, hi)
            ],
            "latestPrice": linear[max(linear)] if linear else None,
            "latestPriceAt": max(linear, default=None),
            "stats": {
                "count": len(recent),
                "total": str(sum(recent)) if recent else None,
                "streak": streak if recent else None,
                "concentration": str(sum(positive[:top_count]) / sum(positive))
                if positive
                else None,
            },
        }
    raise ValueError(f"Unsupported funding research view: {view}")


def read_projection(
    kind,
    entity=None,
    start=0,
    end=9223372036854775807,
    interval_ms=None,
    limit=None,
    *,
    close_buckets=True,
):
    clauses, args = ["kind=?", "at_ms>=?", "at_ms<=?"], [kind, start, end]
    if entity is not None:
        clauses.append("entity=?")
        args.append(entity)
    with read_only_connection() as db:
        where = " AND ".join(clauses)
        if interval_ms:
            stamp = "(at_ms-1)" if close_buckets else "at_ms"
            rows = db.execute(
                "SELECT p.payload_json FROM ("
                "SELECT entity,MAX(at_ms) AS at_ms FROM research_strategy_projection WHERE "
                + where
                + f" GROUP BY entity, {stamp}/?) b CROSS JOIN research_strategy_projection p "
                "WHERE p.kind=? "
                "AND p.entity=b.entity AND p.at_ms=b.at_ms ORDER BY p.at_ms,p.entity",
                [*args, interval_ms, kind],
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT payload_json FROM research_strategy_projection WHERE "
                + where
                + " ORDER BY at_ms,entity LIMIT ?",
                [*args, limit if limit is not None else -1],
            ).fetchall()
    return [json.loads(r[0]) for r in rows]


def price_coverage(symbol, start, end):
    with read_only_connection() as db:
        r = db.execute(
            "SELECT COUNT(*),MIN(at_ms),MAX(at_ms) FROM research_strategy_projection "
            "WHERE kind='historical_candle' AND entity IN (?,?) AND at_ms BETWEEN ? AND ?",
            (symbol + ":linear:trade", symbol + ":spot:trade", start, end),
        ).fetchone()
    return {
        "count": r[0],
        "start": str(r[1]) if r[1] is not None else None,
        "end": str(r[2]) if r[2] is not None else None,
    }


def projection_status():
    with read_only_connection() as db:
        row = db.execute(
            "SELECT part_rowid,updated_at FROM research_strategy_projection_cursor WHERE id=1"
        ).fetchone()
        last = db.execute("SELECT COALESCE(MAX(rowid),0) FROM research_strategy_parts").fetchone()[
            0
        ]
    return {
        "processedParts": row[0] if row else 0,
        "publishedParts": last,
        "updatedAt": row[1] if row else None,
        "caughtUp": (row[0] if row else 0) == last,
    }


def funding_basis_status():
    with read_only_connection() as db:
        row = db.execute(
            "SELECT last_at_ms,completed,updated_at FROM funding_basis_projection_cursor WHERE id=1"
        ).fetchone()
    return {
        "lastAtMs": str(row[0]) if row else None,
        "completed": bool(row[1]) if row else False,
        "updatedAt": row[2] if row else None,
    }


def project_candle_next():
    """Project shared closed minute/daily candles without waiting on spread replay.

    The strategy archive also contains high-volume order-book events. The
    hedge-board producers need derived candles, so they share a small
    independent cursor and can stay fresh while
    the full spread projection catches up.
    """
    with connection() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS research_strategy_candle_cursor "
            "(id INTEGER PRIMARY KEY CHECK(id=1), part_rowid INTEGER NOT NULL, "
            "updated_at TEXT NOT NULL)"
        )
        checkpoint = db.execute(
            "SELECT part_rowid FROM research_strategy_candle_cursor WHERE id=1"
        ).fetchone()
        cursor = checkpoint[0] if checkpoint else 0
        # The full projection already writes the same candle rows.  On first
        # enable, skip its completed prefix instead of replaying every shard.
        full_checkpoint = db.execute(
            "SELECT part_rowid FROM research_strategy_projection_cursor WHERE id=1"
        ).fetchone()
        if full_checkpoint:
            cursor = max(cursor, full_checkpoint[0])
        part = db.execute(
            "SELECT rowid AS ordinal,* FROM research_strategy_parts "
            "WHERE rowid>? ORDER BY rowid LIMIT 1",
            (cursor,),
        ).fetchone()
    if part is None:
        return False
    path = root_path() / part["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != part["checksum"]:
        raise ValueError("published shard checksum mismatch")
    import pyarrow.parquet as pq

    table = pq.read_table(path, columns=["layer", "kind", "event_json"])
    values = {}
    for item in table.to_pylist():
        if item["layer"] != "derived" or item["kind"] != "historical_candle":
            continue
        row = json.loads(item["event_json"])
        if (
            row.get("priceType") != "trade"
            or row.get("quality")
            or not (
                (
                    int(row.get("intervalMs", 0)) in (60000, 300000)
                    and row.get("symbol") in {"BTCUSDT", "XAUTUSDT"}
                    and row.get("category") in {"linear", "spot"}
                )
                or (
                    int(row.get("intervalMs", 0)) == 86400000
                    and row.get("symbol") in {"BTCUSDT", "ETHUSDT"}
                    and row.get("category") == "spot"
                )
            )
        ):
            continue
        entity = f"{row['symbol']}:{row['category']}:{row['priceType']}"
        if int(row["intervalMs"]) == 300000 and entity not in CORE_TRADE_LEGS:
            continue
        kind = "daily_candle" if int(row["intervalMs"]) == 86400000 else "historical_candle"
        values[(kind, entity, int(row["closeTimeMs"]))] = json.dumps(row, separators=(",", ":"))
    with connection() as db:
        assert_sqlite_safe(db)
        if values:
            db.executemany(
                "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
                "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
                "WHERE (excluded.kind != 'historical_candle' OR "
                "json_extract(excluded.payload_json,'$.intervalMs') IS "
                "json_extract(research_strategy_projection.payload_json,'$.intervalMs')) AND ("
                "json_extract(excluded.payload_json,'$.reviewDay') IS NULL OR "
                "json_extract(excluded.payload_json,'$.revision') IS NOT "
                "json_extract(research_strategy_projection.payload_json,'$.revision'))",
                [
                    (kind, entity, stamp, payload)
                    for (kind, entity, stamp), payload in values.items()
                ],
            )
        db.execute(
            "INSERT INTO research_strategy_candle_cursor VALUES(1,?,?) "
            "ON CONFLICT(id) DO UPDATE SET part_rowid=excluded.part_rowid,"
            "updated_at=excluded.updated_at",
            (part["ordinal"], now()),
        )
    return True


def usable_indication(row):
    """An expired tick at settlement cannot displace a fresh reading for the next period."""
    payload = row.get("payload", {})
    try:
        if not Decimal(str(payload["fundingRate"])).is_finite():
            return False
        observed = time_ms(row["receivedAt"])
        due = payload.get("nextFundingTime")
        return due in (None, "") or int(due) > observed
    except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError):
        return False


def scan_minute(event, item):
    """Use an actual same-minute public scan only for the two indication series."""
    if item.get("symbol") not in {"BTCUSDT", "XAUTUSDT"}:
        return None
    tickers = event["payload"]["linearTickers"]
    try:
        venue = int(tickers["time"])
        received = time_ms(event["runtimeReceivedAt"])
        due = int(item["nextFundingTime"])
        rate = Decimal(str(item["fundingRate"]))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None
    if (
        not rate.is_finite()
        or not 0 < venue < due
        or received >= due
        or tickers.get("retCode", 0) != 0
        or event.get("quality")
    ):
        return None
    return {
        "kind": "funding_scan",
        "sourceResolution": "60s_scan",
        "quoteScope": "public",
        "receivedAt": event["runtimeReceivedAt"],
        "sourceTimeMs": str(venue),
        "eventId": event["eventId"] + ":" + item["symbol"],
        "payload": item,
    }


def project_next():
    with connection() as db:
        checkpoint = db.execute(
            "SELECT * FROM research_strategy_projection_cursor WHERE id=1"
        ).fetchone()
        cursor = checkpoint["part_rowid"] if checkpoint else 0
        part = db.execute(
            "SELECT rowid AS ordinal,* FROM research_strategy_parts "
            "WHERE rowid>? ORDER BY rowid LIMIT 1",
            (cursor,),
        ).fetchone()
    if part is None:
        return False
    state = json.loads(checkpoint["state_json"]) if checkpoint else {}
    # Read each sealed shard once.  The old implementation scanned the same
    # Parquet file twice (derived rows, then raw market_scan rows), which made
    # projection throughput roughly equal to live publication and left the
    # cumulative-volatility producer permanently behind.
    import pyarrow.parquet as pq

    path = root_path() / part["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != part["checksum"]:
        raise ValueError("published shard checksum mismatch")
    table = pq.read_table(
        path,
        columns=["layer", "kind", "event_json"],
        # Filter in Arrow before decoding raw events. MT5 batches supply the
        # observed contract specification used for daily inventory fees.
        filters=[
            [("layer", "=", "derived")],
            [("layer", "=", "raw"), ("kind", "=", "market_scan")],
            [("layer", "=", "raw"), ("kind", "in", ["mt5_batch", "mt5_fee_sample"])],
        ],
    )
    rows = []
    market_scan_rows = []
    inventory_rows = []
    for item in table.to_pylist():
        event = json.loads(item["event_json"])
        if item["layer"] == "derived":
            rows.append(normalize_funding_archive_row(event))
        elif item["layer"] == "raw" and item["kind"] == "market_scan":
            market_scan_rows.append(event)
        elif item["kind"] in ("mt5_batch", "mt5_fee_sample"):
            observation = inventory_fee_observation(event)
            if observation is not None:
                inventory_rows.append(observation)
    # The original raw scan includes perpetuals without a spot listing too.
    # Reuse that evidence for the funding catalog (never invent a paired market).
    minute_scans = {}
    for event in market_scan_rows:
        for item in event["payload"].get("linearTickers", {}).get("result", {}).get("list", []):
            if item.get("fundingRate") not in (None, ""):
                scan = scan_minute(event, item)
                if scan is not None:
                    observed = time_ms(scan["receivedAt"])
                    key = (item["symbol"], observed // 60000 * 60000)
                    if key not in minute_scans or observed >= time_ms(
                        minute_scans[key]["receivedAt"]
                    ):
                        minute_scans[key] = scan
                rows.append(
                    {
                        "kind": "funding_scan",
                        "payload": item,
                        "receivedAt": event["runtimeReceivedAt"],
                    }
                )
    updates = {}
    candle_payloads = {}
    candle_stamps = {}

    def put(kind, entity, stamp, payload):
        key = kind, entity, int(stamp)
        if kind == "spread_latest" and key in updates:
            if time_ms(json.loads(updates[key])["receivedAt"]) > time_ms(payload["receivedAt"]):
                return
        updates[key] = json.dumps(payload, separators=(",", ":"))

    # A WS observation takes priority both within this shard and across shards.
    for (symbol, minute), scan in minute_scans.items():
        put("funding_minute", symbol, minute, scan)

    spreads = {}
    rows.sort(key=lambda r: time_ms(r["receivedAt"]))
    for r in rows:
        kind = r["kind"]
        if kind in {"quote_minute", "spread_minute"}:
            put(kind, r["entity"], r["bucketStartMs"], r)
            if kind == "spread_minute" and r.get("intervalMs") == 300000:
                # A paired close is a research point, never a replayable order book.
                pair = r["entity"]
                stamp = int(r["lastObservedMs"])
                point = spread_close(r)
                put("spread_latest", pair, 0, point)
                sample = seconds_series([point], valid_only=False)[0]
                put("spread_all", pair, stamp, sample)
                if not point["quality"]:
                    put("spread_valid", pair, stamp, sample)
        elif kind == "historical_candle":
            interval = int(r["intervalMs"])
            if (
                interval in (HISTORY_BUCKETS["5m"], HOUR_MS)
                and not r.get("quality")
                and r["symbol"].removesuffix("USDT") in FUNDING_RESEARCH_SYMBOLS
            ):
                entity = f"{r['symbol']}:{r['category']}:{r['priceType']}:{interval // 60_000}"
                put("funding_research_candle", entity, r["closeTimeMs"], r)
            if (
                int(r["intervalMs"]) == 86400000
                and not r.get("quality")
                and r["priceType"] == "trade"
                and r["category"] == "spot"
            ):
                put("daily_candle", r["symbol"] + ":spot:trade", r["closeTimeMs"], r)
            entity = f"{r['symbol']}:{r['category']}:{r['priceType']}"
            if (
                not r.get("quality")
                and r["priceType"] == "trade"
                and (interval == 60000 or (interval == 300000 and entity in CORE_TRADE_LEGS))
            ):
                put(kind, entity, r["closeTimeMs"], r)
                symbol_base = str(r["symbol"]).removesuffix("USDT")
                if symbol_base in FUNDING_BASIS_SYMBOLS and r["category"] in {"spot", "linear"}:
                    stamp = int(r["closeTimeMs"])
                    candle_payloads[(entity, stamp)] = r
                    candle_stamps.setdefault(symbol_base, set()).add(stamp)
        elif kind == "mt5_history_quote":
            put(kind, "cross-gold", int(r["sourceTimeMs"]) // 60000 * 60000, r)
        elif kind == "funding_settlement":
            put(kind, r["payload"]["symbol"], r["payload"]["fundingRateTimestamp"], r)
        elif kind == "funding_open_interest":
            put("funding_research_oi", r["symbol"], r["timestamp"], r)
        elif kind in ("funding_scan", "funding_indication"):
            if not usable_indication(r):
                continue
            symbol = r["payload"]["symbol"]
            put("funding_latest", symbol, 0, r)
            # Rates do not need tick frequency; retain last observed value per minute.
            if kind == "funding_indication":
                put("funding_minute", symbol, time_ms(r["receivedAt"]) // 60000 * 60000, r)
        elif kind == "borrow_profile":
            put(
                kind,
                "Bybit",
                time_ms(r.get("observedAt") or r["receivedAt"]) // 60000 * 60000,
                compact_borrow_profile(r),
            )
        elif kind == "spread":
            spreads.setdefault(r["pairId"], []).append(r)
    for pair, events in spreads.items():
        previous = state.get(pair, {"events": [], "rewriteFrom": 0})
        tail = previous["events"]
        events = tail + events
        # Recompute the last two seconds with the next sealed shard, so durations
        # spanning a shard boundary equal a single chronological derivation.
        boundary = time_ms(events[-1]["receivedAt"]) // 1000 * 1000 - 2000
        for view in ("valid", "all"):
            for second in seconds_series(events, valid_only=view == "valid"):
                # Minute buckets may start before the two-second rewrite boundary.
                if int(second["timeMs"]) >= previous["rewriteFrom"] or second.get(
                    "samplingIntervalMs"
                ):
                    put("spread_" + view, pair, second["timeMs"], second)
        for e in events[len(tail) :]:
            put("spread_latest", pair, 0, e)
        # Keep all events in the trailing seconds plus their immediate predecessor.
        first = next(
            (i for i, e in enumerate(events) if time_ms(e["receivedAt"]) >= boundary),
            len(events) - 1,
        )
        state[pair] = {"events": events[max(0, first - 1) :], "rewriteFrom": boundary}

    # Derive candle-based funding basis in the serving projection itself.  The
    # incoming shard may contain only one leg; merge it with already-persisted
    # candles so a leg split across shards still produces exactly one point.
    if candle_stamps:
        entities = [
            f"{base}USDT:{category}:trade"
            for base in candle_stamps
            for category in ("spot", "linear")
        ]
        lo = min(stamp for stamps in candle_stamps.values() for stamp in stamps)
        hi = max(stamp for stamps in candle_stamps.values() for stamp in stamps)
        placeholders = ",".join("?" for _ in entities)
        with read_only_connection() as db:
            existing = db.execute(
                "SELECT entity,at_ms,payload_json FROM research_strategy_projection "
                "WHERE kind='historical_candle' AND entity IN ("
                + placeholders
                + ") AND at_ms BETWEEN ? AND ?",
                [*entities, lo, hi],
            ).fetchall()
        candles = {
            (row["entity"], int(row["at_ms"])): json.loads(row["payload_json"]) for row in existing
        }
        candles.update(candle_payloads)
        for symbol_base, stamps in candle_stamps.items():
            linear_entity = f"{symbol_base}USDT:linear:trade"
            spot_entity = f"{symbol_base}USDT:spot:trade"
            for stamp in sorted(stamps):
                linear = candles.get((linear_entity, stamp))
                spot = candles.get((spot_entity, stamp))
                if not linear or not spot:
                    continue
                if int(linear.get("intervalMs", 60000)) != int(spot.get("intervalMs", 60000)):
                    continue
                try:
                    linear_close = Decimal(str(linear["close"]))
                    spot_close = Decimal(str(spot["close"]))
                except (KeyError, TypeError, ValueError):
                    continue
                if (
                    not linear_close.is_finite()
                    or not spot_close.is_finite()
                    or linear_close <= 0
                    or spot_close <= 0
                ):
                    continue
                put(
                    "funding_basis",
                    symbol_base,
                    stamp,
                    {
                        "timeMs": str(stamp),
                        "validDurationMs": int(linear.get("intervalMs", 60000)),
                        "quality": [],
                        "ohlc": {"midSpread": {"close": str(spot_close - linear_close)}},
                        "basisDefinition": FUNDING_BASIS_METHOD,
                        "basisSource": "same_bucket_historical_closes",
                        "linearClose": str(linear_close),
                        "spotClose": str(spot_close),
                    },
                )
    values = [(k, e, t, p) for (k, e, t), p in updates.items()]
    # Bounded short transactions; cursor advances only after every upsert is durable.
    for offset in range(0, len(values), 500):
        with connection() as db:
            assert_sqlite_safe(db)
            db.executemany(
                "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
                "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
                "WHERE CASE WHEN excluded.kind='historical_candle' AND "
                "json_extract(excluded.payload_json,'$.intervalMs') IS NOT "
                "json_extract(research_strategy_projection.payload_json,'$.intervalMs') THEN 0 "
                "WHEN excluded.kind='funding_basis' AND "
                "json_extract(excluded.payload_json,'$.validDurationMs') IS NOT "
                "json_extract(research_strategy_projection.payload_json,'$.validDurationMs') "
                "THEN 0 "
                "WHEN json_extract(excluded.payload_json,'$.reviewDay') "
                "IS NOT NULL THEN "
                "json_extract(excluded.payload_json,'$.revision') IS NOT "
                "json_extract(research_strategy_projection.payload_json,'$.revision') "
                "WHEN excluded.kind='funding_minute' THEN "
                "(json_extract(excluded.payload_json,'$.kind')='funding_indication',"
                " json_extract(excluded.payload_json,'$.receivedAt')) >= "
                "(COALESCE(json_extract(research_strategy_projection.payload_json,'$.kind')="
                "'funding_indication',1), "
                "json_extract(research_strategy_projection.payload_json,'$.receivedAt')) "
                "WHEN excluded.kind IN ('funding_latest','spread_latest') THEN "
                "json_extract(excluded.payload_json,'$.receivedAt') >= "
                "json_extract(research_strategy_projection.payload_json,'$.receivedAt') ELSE 1 END",
                values[offset : offset + 500],
            )
    with connection() as db:
        if inventory_rows:
            assert_sqlite_safe(db)
            write_inventory_fees(db, inventory_rows)
        db.execute(
            "INSERT INTO research_strategy_projection_cursor VALUES(1,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET part_rowid=excluded.part_rowid,"
            "state_json=excluded.state_json,updated_at=excluded.updated_at",
            (part["ordinal"], json.dumps(state), now()),
        )
    return True


def project_funding_basis_next(batch_size: int = 5000):
    """Backfill paired candle basis that predates the serving worker.

    The normal shard projector handles newly arriving candles, including legs
    split over adjacent shards.  This bounded join brings the already-built
    historical candle projection into the same ``funding_basis`` read model
    after an upgrade, without scanning the archive or doing arithmetic in an
    HTTP request.
    """
    entities = [
        f"{base}USDT:{category}:trade"
        for base in FUNDING_BASIS_SYMBOLS
        for category in ("spot", "linear")
    ]
    placeholders = ",".join("?" for _ in entities)
    with connection() as db:
        cursor = db.execute(
            "SELECT last_at_ms,completed FROM funding_basis_projection_cursor WHERE id=1"
        ).fetchone()
        if cursor and cursor[1]:
            return False
        last_at_ms = int(cursor[0]) if cursor else 0
        pairs = db.execute(
            "SELECT l.at_ms,l.payload_json AS linear_json,s.payload_json AS spot_json "
            "FROM research_strategy_projection l "
            "JOIN research_strategy_projection s ON s.kind='historical_candle' "
            "AND s.at_ms=l.at_ms AND s.entity=replace(l.entity,':linear:',':spot:') "
            "WHERE l.kind='historical_candle' AND l.entity IN ("
            + placeholders
            + ") AND l.entity LIKE '%:linear:trade' AND l.at_ms>? "
            "ORDER BY l.at_ms LIMIT ?",
            [*entities, last_at_ms, batch_size],
        ).fetchall()
        if not pairs:
            projection = db.execute(
                "SELECT part_rowid FROM research_strategy_projection_cursor WHERE id=1"
            ).fetchone()
            published = db.execute(
                "SELECT COALESCE(MAX(rowid),0) FROM research_strategy_parts"
            ).fetchone()[0]
            completed = bool(projection and projection[0] >= published)
            db.execute(
                "INSERT INTO funding_basis_projection_cursor(id,last_at_ms,completed,updated_at) "
                "VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET completed=excluded.completed,"
                "updated_at=excluded.updated_at",
                (last_at_ms, int(completed), now()),
            )
            return False
        values = []
        max_at_ms = last_at_ms
        for pair in pairs:
            stamp = int(pair["at_ms"])
            max_at_ms = max(max_at_ms, stamp)
            try:
                linear = json.loads(pair["linear_json"])
                spot = json.loads(pair["spot_json"])
                if int(linear.get("intervalMs", 60000)) != int(spot.get("intervalMs", 60000)):
                    continue
                linear_close = Decimal(str(linear["close"]))
                spot_close = Decimal(str(spot["close"]))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
            if (
                not linear_close.is_finite()
                or not spot_close.is_finite()
                or linear_close <= 0
                or spot_close <= 0
            ):
                continue
            symbol_base = str(linear["symbol"]).removesuffix("USDT")
            payload = {
                "timeMs": str(stamp),
                "validDurationMs": int(linear.get("intervalMs", 60000)),
                "quality": [],
                "ohlc": {"midSpread": {"close": str(spot_close - linear_close)}},
                "basisDefinition": FUNDING_BASIS_METHOD,
                "basisSource": "same_bucket_historical_closes",
                "linearClose": str(linear_close),
                "spotClose": str(spot_close),
            }
            values.append(
                ("funding_basis", symbol_base, stamp, json.dumps(payload, separators=(",", ":")))
            )
        if values:
            db.executemany(
                "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
                "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
                "WHERE json_extract(excluded.payload_json,'$.validDurationMs') IS "
                "json_extract(research_strategy_projection.payload_json,'$.validDurationMs')",
                values,
            )
        db.execute(
            "INSERT INTO funding_basis_projection_cursor(id,last_at_ms,completed,updated_at) "
            "VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET last_at_ms=excluded.last_at_ms,"
            "updated_at=excluded.updated_at",
            (max_at_ms, 0, now()),
        )
    return True


def second_statistics(rows, all_rows):
    values = [
        Decimal(r["ohlc"]["midSpread"]["close"])
        for r in rows
        if (r["validDurationMs"] > 0 or r.get("samplingIntervalMs"))
        and not r.get("quality")
        and r["ohlc"].get("midSpread")
    ]
    bins = []
    if values:
        lo, hi = min(values), max(values)
        width = (hi - lo) / 12 if hi != lo else Decimal(1)
        counts = [0] * 12
        for value in values:
            counts[min(11, int((value - lo) / width))] += 1
        bins = [{"label": str(lo + i * width), "count": n} for i, n in enumerate(counts)]
    return {
        "sampling": sampling_name(rows),
        "quantileMethod": "linear_R7",
        "sampleCount": len(values),
        "p10": quantile(values, ".1"),
        "p50": quantile(values, ".5"),
        "p90": quantile(values, ".9"),
        "validDurationMs": str(sum(r["validDurationMs"] for r in rows)),
        "exclusions": dict(Counter(q for r in all_rows for q in r.get("quality", []))),
        "exclusionUnit": "observations"
        if any(r.get("samplingIntervalMs") for r in rows)
        else "seconds",
        "histogram": bins,
    }


def history_chart(prices, settlements, broker, display_ms, funding_indications=None):
    groups = {}
    for p in prices:
        key = (p["symbol"], p["category"], p["priceType"])
        group = groups.setdefault(
            key,
            {
                "name": p["symbol"] + (" 现货收盘" if p["category"] == "spot" else " 永续收盘"),
                "type": "line",
                "selected": p["category"] != "spot",
                "axis": 0,
                "data": [],
            },
        )
        values = group["data"]
        at = int(p["closeTimeMs"])
        if values and at - values[-1]["value"][0] > display_ms:
            values.append({"value": [values[-1]["value"][0] + 1, None]})
        values.append({"value": [at, p["close"]], "exactPrice": p["close"]})
    chart = list(groups.values())
    if funding_indications:
        chart.append(
            {
                "name": "指标资金费率（%）",
                "type": "bar",
                "axis": 1,
                "selected": True,
                "data": [
                    {
                        "value": [
                            int(time_ms(item["at"])),
                            str(Decimal(item["rate"]) * 100),
                        ]
                    }
                    for item in funding_indications
                ],
            }
        )
    if settlements:
        chart.append(
            {
                "name": "已结算资金费率（%）",
                "type": "bar",
                "axis": 1,
                "selected": True,
                "data": [
                    {
                        "value": [
                            int(r["payload"]["fundingRateTimestamp"]),
                            str(Decimal(r["payload"]["fundingRate"]) * 100),
                        ]
                    }
                    for r in settlements
                ],
            }
        )
    if broker:
        chart.append(
            {
                "name": "MT5 历史 Bid（时钟未验证）",
                "type": "scatter",
                "axis": 0,
                "selected": True,
                "data": [
                    {"value": [int(r["sourceTimeMs"]), r["bid"]], "exactPrice": r["bid"]}
                    for r in broker
                ],
            }
        )
    return chart


def spread_chart(rows, pair="cross-gold"):
    series = []
    unit = "基差" if pair == FUNDING_PAIR else "价差"
    for key, prefix in (("midSpread", "中间"), ("buySpread", "买"), ("sellSpread", "卖")):
        points = []
        previous = None
        for row in rows:
            at = int(row["timeMs"])
            interval = row.get("samplingIntervalMs", 1000)
            bucket = int(row.get("bucketTimeMs", row["timeMs"]))
            if previous is not None and bucket - previous > interval:
                points.append({"value": [previous + 1000, None]})
            value = row["ohlc"].get(key, {}).get("close")
            points.append({"value": [at, value], "exactPrice": value})
            previous = bucket
        series.append(
            {
                "name": prefix + unit,
                "type": "line",
                "axis": 0,
                "selected": key == "midSpread",
                "data": points,
            }
        )
    return series
