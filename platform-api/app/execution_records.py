"""Durable execution records: one row per open/close batch.

The strategy lines (funding arbitrage and cross-venue spread) already persist
their evidence in `execution_batches`, `execution_batch_legs`, `orders`,
`venue_account_events` and `execution_steps`. This module projects that evidence
into a single durable row so a trade can be listed, filtered and reopened long
after the fact without joining six tables at query time.

Two rules matter:

* Projection is idempotent and fail-open. A projection failure must never block
  or fail a trade; the next sync retries it.
* Projection is a *cache of the durable evidence*, not the evidence itself. The
  detail view always re-reads batches, legs, orders, fills and steps so a late
  fill or fee still shows up.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

from app.database import connection

logger = logging.getLogger(__name__)

OPEN_ACTION = "open"
CLOSE_ACTION = "close"
PRIMARY_LEG_ROLES = ("perpetual_leg", "bybit_leg")
TERMINAL_STATUSES = frozenset(
    {"completed", "hedged", "failed", "rejected", "manual_intervention", "canceled"}
)
# Settlement currencies seen on the trading venues. The first match wins, so the
# order matters only for symbols like BTCUSDC that end with two of them.
QUOTE_CURRENCIES = ("USDT", "USDC", "USD")
SNAPSHOT_PHASES = ("pre_submit", "post_submit", "post_fill", "final")
# Venue-side orders discovered by account monitoring (MT5 deals opened or closed
# outside a platform command) have no execution batch. They are still projected
# so the execution-record page keeps the complete venue evidence.
VENUE_STRATEGY_KEY = "venue_sync"
VENUE_ACTION = "external"
VENUE_RECORD_PREFIX = "venue-record:"
VENUE_LEG_ROLE = "venue_order"
VENUE_STATUS_MAP = {
    "filled": "completed",
    "partially_filled": "partially_executed",
    "accepted": "accepted",
    "pending": "pending",
    "rejected": "rejected",
    "canceled": "canceled",
}


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() else None


def _json_loads(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _json_list(value: Any) -> list[Any]:
    if not value:
        return []
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _json_dumps(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return None


def _quote_currency(symbol: Any) -> str:
    """Settlement currency of a symbol: BTCUSDT -> USDT, XAUUSD.S -> USD."""

    text = (_text(symbol) or "").upper().split(".")[0]
    for currency in QUOTE_CURRENCIES:
        if text.endswith(currency):
            return currency
    return "USDT"


def _fee_rollup(
    fills: list[dict[str, Any]], quote_currency: str
) -> tuple[Decimal, list[dict[str, Any]]]:
    """Value a leg's fees in its settlement currency, keeping the receipts.

    A spot buy pays its fee in the base asset while the perpetual leg pays in
    the settlement asset. Summing the raw numbers mixes units, so the total
    silently dropped one leg and disagreed with the legs it was supposed to add
    up. Each non-settlement fee is therefore valued at the price of the fill
    that produced it and flagged `estimated`, while the native receipt stays in
    the breakdown for anyone reconciling against the venue export.
    """

    total = Decimal("0")
    by_currency: dict[str, dict[str, Any]] = {}
    for fill in fills:
        fee = _decimal(fill.get("fee"))
        if fee is None:
            continue
        currency = (_text(fill.get("fee_currency")) or quote_currency).upper()
        price = _decimal(fill.get("price"))
        if currency == quote_currency:
            quote_amount: Decimal | None = fee
            estimated = False
        elif price is not None and price > 0:
            quote_amount = fee * price
            estimated = True
        else:
            quote_amount = None
            estimated = True
        entry = by_currency.setdefault(
            currency,
            {
                "currency": currency,
                "amount": Decimal("0"),
                "quoteAmount": Decimal("0"),
                "estimated": estimated,
            },
        )
        entry["amount"] += fee
        entry["estimated"] = entry["estimated"] or estimated
        if quote_amount is None:
            continue
        entry["quoteAmount"] += quote_amount
        total += quote_amount
    breakdown = [
        {
            "currency": entry["currency"],
            "amount": str(entry["amount"]),
            "quoteAmount": str(entry["quoteAmount"]),
            "estimated": bool(entry["estimated"]),
        }
        for entry in by_currency.values()
    ]
    return total, breakdown


def _average_price(fills: list[dict[str, Any]]) -> Decimal | None:
    total_quantity = Decimal("0")
    total_notional = Decimal("0")
    for fill in fills:
        quantity = _decimal(fill.get("quantity"))
        price = _decimal(fill.get("price"))
        if quantity is None or price is None or quantity <= 0:
            continue
        total_quantity += quantity
        total_notional += quantity * price
    if total_quantity <= 0:
        return None
    return total_notional / total_quantity


def _fills_for_orders(
    db: Any, order_ids: list[str]
) -> dict[str, list[dict[str, Any]]]:
    if not order_ids:
        return {}
    placeholders = ",".join("?" for _ in order_ids)
    rows = db.execute(
        f"""
        SELECT f.order_id, f.quantity, f.price, f.occurred_at,
               f.fee, f.fee_currency, f.fee_quality, f.source, f.external_fill_id
        FROM fills f
        WHERE f.order_id IN ({placeholders})
        ORDER BY f.occurred_at, f.id
        """,
        order_ids,
    ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["order_id"]), []).append(dict(row))
    return grouped


def _parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _backfill_fill_fees(db: Any, order_ids: list[str]) -> None:
    """Copy the venue's native fee onto fills confirmed by the runtime.

    Runtime confirmations carry price and quantity only, while the account
    history sync stores the venue receipt (`execFee`) in `venue_account_events`.
    Matching here is by platform order id plus nearest occurrence time, so a
    multi-fill order keeps each receipt on its own row. Only rows without a fee
    are touched, which makes the backfill idempotent and never overwrites a
    native value written by the snapshot sync.
    """

    if not order_ids:
        return
    placeholders = ",".join("?" for _ in order_ids)
    receipts = db.execute(
        f"""
        SELECT platform_order_id, occurred_at, payload_json
        FROM venue_account_events
        WHERE event_type = 'trade_fill'
          AND platform_order_id IN ({placeholders})
        ORDER BY occurred_at
        """,
        order_ids,
    ).fetchall()
    if not receipts:
        return
    by_order: dict[str, list[tuple[datetime, Decimal, str | None]]] = {}
    for row in receipts:
        payload = _json_loads(row["payload_json"])
        fee = _decimal(payload.get("fee"))
        if fee is None:
            continue
        stamp = _parse_ts(row["occurred_at"])
        if stamp is None:
            continue
        currency = _text(payload.get("feeCurrency")) or _text(payload.get("currency"))
        by_order.setdefault(str(row["platform_order_id"]), []).append((stamp, fee, currency))
    if not by_order:
        return
    pending = db.execute(
        f"""
        SELECT id, order_id, occurred_at FROM fills
        WHERE order_id IN ({placeholders}) AND (fee IS NULL OR fee = '')
        """,
        order_ids,
    ).fetchall()
    for fill in pending:
        candidates = by_order.get(str(fill["order_id"])) or []
        if not candidates:
            continue
        fill_stamp = _parse_ts(fill["occurred_at"])
        if fill_stamp is None:
            stamp, fee, currency = candidates[0]
        else:
            stamp, fee, currency = min(
                candidates, key=lambda item: abs((item[0] - fill_stamp).total_seconds())
            )
        db.execute(
            "UPDATE fills SET fee = ?, fee_currency = ?, fee_quality = 'reported' "
            "WHERE id = ? AND (fee IS NULL OR fee = '')",
            (str(fee), currency, fill["id"]),
        )


def _derived_account_snapshots(
    db: Any,
    *,
    account_ids: list[str],
    batch_id: str,
    instruction_id: str | None,
    trace_id: str | None,
    started_at: Any,
    finished_at: Any,
) -> list[dict[str, Any]]:
    """Rebuild the account state around a batch from the balance time series.

    The batch runner writes `execution_account_snapshots` at submit and finish.
    When a batch pre-dates that hook, or the hook never fired, the append-only
    `balance_snapshots` series still holds every venue sync (roughly 30s each).
    Reading the last row before the batch and the first row after it answers the
    same question: what did the account look like on both sides of the trade.
    """

    start = _parse_ts(started_at)
    finish = _parse_ts(finished_at)
    if start is None:
        return []
    snapshots: list[dict[str, Any]] = []
    for account_id in sorted(set(account_ids)):
        rows = db.execute(
            """
            SELECT currency, equity, available_balance, as_of, data_quality_state
            FROM balance_snapshots
            WHERE account_id = ?
            ORDER BY as_of
            """,
            (account_id,),
        ).fetchall()
        if not rows:
            continue
        parsed: list[tuple[datetime, Any]] = []
        for row in rows:
            stamp = _parse_ts(row["as_of"])
            if stamp is None:
                continue
            # The series is append-only and long-lived; keep only the window
            # around this batch so a busy account cannot blow up the response.
            if stamp < start - timedelta(minutes=30):
                continue
            if finish is not None and stamp > finish + timedelta(minutes=30):
                continue
            parsed.append((stamp, row))
        if not parsed:
            continue
        # One snapshot timestamp carries one row per currency. Quote the
        # settlement currency so the numbers line up with fees and notional.
        currencies = {_text(row["currency"]) for _, row in parsed}
        primary_currency = "USDT" if "USDT" in currencies else sorted(currencies)[0]
        parsed = [
            (stamp, row)
            for stamp, row in parsed
            if _text(row["currency"]) == primary_currency
        ]
        if not parsed:
            continue
        before = [item for item in parsed if item[0] <= start]
        after = [item for item in parsed if finish is not None and item[0] >= finish]
        for phase, picked in (
            ("pre_submit", before[-1] if before else None),
            ("final", after[0] if after else None),
        ):
            if picked is None:
                continue
            stamp, row = picked
            equity = _decimal(row["equity"])
            available = _decimal(row["available_balance"])
            snapshots.append(
                {
                    "id": f"derived:{batch_id}:{account_id}:{phase}",
                    "traceId": trace_id,
                    "batchId": batch_id,
                    "instructionId": instruction_id,
                    "accountId": account_id,
                    "phase": phase,
                    "currency": _text(row["currency"]),
                    "balance": str(equity) if equity is not None else None,
                    "available": str(available) if available is not None else None,
                    "equity": str(equity) if equity is not None else None,
                    "positionCount": None,
                    "positions": [],
                    "payload": {
                        "derivedFrom": "balance_snapshots",
                        "snapshotAsOf": _text(row["as_of"]),
                    },
                    "qualityState": _text(row["data_quality_state"]),
                    "capturedAt": stamp.isoformat(),
                    "derivedFrom": "balance_snapshots",
                }
            )
    return snapshots


def _trace_for_batch(db: Any, batch_id: str) -> str | None:
    row = db.execute(
        """
        SELECT trace_id FROM execution_steps
        WHERE batch_id = ? AND trace_id IS NOT NULL
        ORDER BY occurred_at LIMIT 1
        """,
        (batch_id,),
    ).fetchone()
    return str(row["trace_id"]) if row is not None else None


def _related_open_instruction(
    requested_parameters: dict[str, Any],
) -> str | None:
    return _text(requested_parameters.get("targetOpenInstructionId"))


def _close_record_for_open(
    db: Any, *, strategy_key: Any, instruction_id: str
) -> str | None:
    """Latest close record whose instruction names this open as its target.

    A position can be closed in several partial closes, so the newest one wins.
    `json_valid` guards the LIKE-free JSON extraction: a malformed legacy payload
    must degrade to "no relation" instead of raising inside the projection.
    """

    row = db.execute(
        """
        SELECT r.id
        FROM execution_records r
        JOIN strategy_runs s ON s.id = r.instruction_id
        WHERE r.strategy_key = ?
          AND r.action = ?
          AND r.instruction_id IS NOT NULL
          AND json_valid(s.requested_parameters_json)
          AND json_extract(s.requested_parameters_json, '$.targetOpenInstructionId') = ?
        ORDER BY r.started_at DESC
        LIMIT 1
        """,
        (str(strategy_key), CLOSE_ACTION, instruction_id),
    ).fetchone()
    return str(row["id"]) if row is not None else None


def _link_open_to_close(
    db: Any, *, open_record_id: str, close_record_id: str, close_started_at: str | None
) -> None:
    """Point the open record at the close that just completed, if it is newer.

    The open is usually projected before its close exists, so its relation can
    only be filled in from the close side afterwards.
    """

    row = db.execute(
        "SELECT related_record_id FROM execution_records WHERE id = ?",
        (open_record_id,),
    ).fetchone()
    if row is None:
        return
    current = _text(row["related_record_id"])
    if current == close_record_id:
        return
    if current and close_started_at:
        existing = db.execute(
            "SELECT started_at FROM execution_records WHERE id = ?", (current,)
        ).fetchone()
        if existing is not None and (_text(existing["started_at"]) or "") > close_started_at:
            return
    db.execute(
        "UPDATE execution_records SET related_record_id = ?, updated_at = ? WHERE id = ?",
        (close_record_id, utc_now_iso(), open_record_id),
    )


def sync_execution_record(
    batch_id: str, *, trace_id: str | None = None
) -> dict[str, Any] | None:
    """Project one batch into `execution_records`. Never raises for data gaps."""

    try:
        with connection() as db:
            batch = db.execute(
                "SELECT * FROM execution_batches WHERE id = ?", (batch_id,)
            ).fetchone()
            if batch is None:
                return None
            instruction = None
            if batch["strategy_instruction_id"]:
                instruction = db.execute(
                    "SELECT * FROM strategy_runs WHERE id = ?",
                    (batch["strategy_instruction_id"],),
                ).fetchone()
            legs = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM execution_batch_legs WHERE batch_id = ? "
                    "ORDER BY sequence, id",
                    (batch_id,),
                )
            ]
            order_ids = [str(leg["order_id"]) for leg in legs if leg.get("order_id")]
            orders: dict[str, dict[str, Any]] = {}
            if order_ids:
                placeholders = ",".join("?" for _ in order_ids)
                orders = {
                    str(row["id"]): dict(row)
                    for row in db.execute(
                        f"SELECT * FROM orders WHERE id IN ({placeholders})", order_ids
                    )
                }
            fills_by_order = _fills_for_orders(db, order_ids)
            # Runtime confirmations never carry a fee; the venue receipt does.
            # Backfill before summing so `total_fees` reflects the real cost.
            _backfill_fill_fees(db, order_ids)
            if any(
                fill.get("fee") in (None, "")
                for group in fills_by_order.values()
                for fill in group
            ):
                fills_by_order = _fills_for_orders(db, order_ids)
            risk_row = db.execute(
                "SELECT * FROM execution_batch_risk WHERE batch_id = ?", (batch_id,)
            ).fetchone()

            requested_parameters = _json_loads(
                instruction["requested_parameters_json"] if instruction is not None else None
            )
            plan = _json_loads(
                instruction["execution_plan_json"] if instruction is not None else None
            )

            leg_details: list[dict[str, Any]] = []
            total_fees = Decimal("0")
            fee_currency: str | None = None
            fee_breakdown: list[dict[str, Any]] = []
            filled_legs = 0
            for leg in legs:
                order_id = _text(leg.get("order_id"))
                fills = fills_by_order.get(order_id or "", [])
                filled_quantity = sum(
                    (_decimal(fill.get("quantity")) or Decimal("0")) for fill in fills
                )
                average = _average_price(fills)
                order = orders.get(order_id or "")
                leg_status = _text(leg.get("status")) or _text(
                    order.get("status") if order else None
                )
                if leg_status in {"filled", "partially_filled", "hedged"} or filled_quantity > 0:
                    filled_legs += 1
                leg_quote_currency = _quote_currency(leg.get("symbol"))
                leg_fee, leg_breakdown = _fee_rollup(fills, leg_quote_currency)
                leg_details.append(
                    {
                        "role": _text(leg.get("role")),
                        "accountId": _text(leg.get("account_id")),
                        "symbol": _text(leg.get("symbol")),
                        "side": _text(leg.get("side")),
                        "requestedQuantity": _text(leg.get("quantity")),
                        "filledQuantity": str(filled_quantity),
                        "averagePrice": str(average) if average is not None else None,
                        "notional": (
                            str(filled_quantity * average) if average is not None else None
                        ),
                        "status": leg_status,
                        "orderId": order_id,
                        "externalOrderId": _text(order.get("external_order_id")) if order else None,
                        "fees": str(leg_fee) if leg_fee else None,
                        "feeCurrency": leg_quote_currency,
                        "feeBreakdown": leg_breakdown,
                        "fillCount": len(fills),
                        "failureReason": _text(leg.get("failure_reason")),
                    }
                )
                if leg_fee:
                    total_fees += leg_fee
                    fee_currency = fee_currency or leg_quote_currency

            # Roll the legs into one record-level receipt so the header total is
            # exactly the sum of the legs shown underneath it.
            merged_fees: dict[str, dict[str, Any]] = {}
            for leg in leg_details:
                for entry in leg.get("feeBreakdown") or []:
                    currency = str(entry["currency"])
                    merged = merged_fees.setdefault(
                        currency,
                        {
                            "currency": currency,
                            "amount": Decimal("0"),
                            "quoteAmount": Decimal("0"),
                            "estimated": False,
                        },
                    )
                    merged["amount"] += _decimal(entry["amount"]) or Decimal("0")
                    merged["quoteAmount"] += _decimal(entry["quoteAmount"]) or Decimal("0")
                    merged["estimated"] = merged["estimated"] or bool(entry.get("estimated"))
            fee_breakdown = [
                {
                    "currency": entry["currency"],
                    "amount": str(entry["amount"]),
                    "quoteAmount": str(entry["quoteAmount"]),
                    "estimated": bool(entry["estimated"]),
                }
                for entry in merged_fees.values()
            ]

            primary = next(
                (leg for leg in leg_details if leg["role"] in PRIMARY_LEG_ROLES),
                leg_details[0] if leg_details else None,
            )
            primary_notional: Decimal | None = None
            if primary is not None:
                primary_quantity = _decimal(primary.get("filledQuantity"))
                primary_price = _decimal(primary.get("averagePrice"))
                if (
                    primary_quantity is not None
                    and primary_quantity > 0
                    and primary_price is not None
                ):
                    primary_notional = primary_quantity * primary_price
            if not fee_currency and fee_breakdown:
                fee_currency = _quote_currency(primary["symbol"] if primary else None)
            action = _text(instruction["action"]) if instruction is not None else None
            if action is None:
                action = CLOSE_ACTION if requested_parameters.get("targetOpenInstructionId") else OPEN_ACTION
            started_at = _text(batch["created_at"]) or utc_now_iso()
            status = _text(batch["status"]) or "unknown"
            finished_at = _text(batch["updated_at"]) if status in TERMINAL_STATUSES else None
            duration_ms: int | None = None
            if finished_at:
                try:
                    started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
                    finished = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
                    duration_ms = max(0, int((finished - started).total_seconds() * 1000))
                except ValueError:
                    duration_ms = None

            related_instruction_id = (
                _related_open_instruction(requested_parameters)
                if action == CLOSE_ACTION
                else None
            )
            related_record_id = None
            if related_instruction_id:
                row = db.execute(
                    "SELECT id FROM execution_records WHERE instruction_id = ? "
                    "AND strategy_key = ? ORDER BY started_at LIMIT 1",
                    (related_instruction_id, str(batch["strategy_key"])),
                ).fetchone()
                related_record_id = str(row["id"]) if row is not None else None
            elif action == OPEN_ACTION and batch["strategy_instruction_id"]:
                # The counterpart of an open is the close that names it as its
                # target — not "some other record of the same strategy". The old
                # guess linked an open to whatever older record happened to carry
                # a relation and pointed a 11/15 open at an 11/02 one.
                related_record_id = _close_record_for_open(
                    db,
                    strategy_key=str(batch["strategy_key"]),
                    instruction_id=str(batch["strategy_instruction_id"]),
                )

            existing = db.execute(
                "SELECT id, created_at FROM execution_records WHERE batch_id = ?",
                (batch_id,),
            ).fetchone()
            record_id = str(existing["id"]) if existing is not None else str(uuid4())
            created_at = _text(existing["created_at"]) if existing is not None else started_at
            payload = {
                "id": record_id,
                "strategyKey": _text(batch["strategy_key"]) or "unknown",                "strategyInstanceId": _text(batch["strategy_instance_id"]),
                "batchId": batch_id,
                "instructionId": _text(batch["strategy_instruction_id"]),
                "action": action,
                "direction": _text(batch["direction"]) or _text(plan.get("direction")),
                "status": status,
                "failureReason": _text(batch["failure_reason"])
                or (
                    _text(instruction["failure_reason"])
                    if instruction is not None
                    else None
                ),
                "traceId": trace_id or _trace_for_batch(db, batch_id),
                "primarySymbol": primary["symbol"] if primary else None,
                "primaryQuantity": primary["filledQuantity"] if primary else None,
                "primaryAveragePrice": primary["averagePrice"] if primary else None,
                "totalFees": str(total_fees) if total_fees else None,
                "feeCurrency": fee_currency,
                "feeBreakdown": fee_breakdown,
                "notional": str(primary_notional) if primary_notional else None,
                "legCount": len(leg_details),
                "filledLegCount": filled_legs,
                "legDetails": leg_details,
                "risk": dict(risk_row) if risk_row is not None else None,
                "relatedRecordId": related_record_id,
                "startedAt": started_at,
                "finishedAt": finished_at,
                "durationMs": duration_ms,
            }
            # Bookkeeping is a cache of the same durable evidence, so a failure
            # here must not change an order outcome or hide the record.
            accounting = None
            related_batch_id = None
            if related_record_id:
                paired = db.execute(
                    "SELECT batch_id FROM execution_records WHERE id = ?",
                    (related_record_id,),
                ).fetchone()
                related_batch_id = str(paired["batch_id"]) if paired is not None else None
            try:
                from app.funding_accounting import record_accounting

                accounting = record_accounting(db, batch_id, related_batch_id)
            except Exception:  # noqa: BLE001 - projection stays fail-open
                logger.exception("funding bookkeeping failed for batch %s", batch_id)
            payload["accounting"] = accounting
            payload["fundingFees"] = (
                (accounting.get("funding") or {}).get("amount") if accounting else None
            )
            trip_result = (
                (accounting.get("roundTrip") or {}).get("result") or {} if accounting else {}
            )
            payload["realizedPnl"] = trip_result.get("realized") or trip_result.get(
                "realizedExcludingFunding"
            )
            _upsert_record(db, payload, created_at=created_at, leg_details=leg_details)
            if action == CLOSE_ACTION and related_record_id:
                _link_open_to_close(
                    db,
                    open_record_id=related_record_id,
                    close_record_id=record_id,
                    close_started_at=started_at,
                )
                # The open was projected before its close existed, so its cached
                # book has no round trip and the list would keep showing "开仓中"
                # for a position that has already been closed.
                if related_batch_id:
                    _refresh_cached_books(db, related_record_id, related_batch_id, batch_id)
            if payload["traceId"] is None:
                stored = db.execute(
                    "SELECT trace_id FROM execution_records WHERE batch_id = ?",
                    (batch_id,),
                ).fetchone()
                if stored is not None:
                    payload["traceId"] = stored["trace_id"]
            return payload
    except Exception:  # noqa: BLE001 - projection must never gate trading
        logger.exception("execution record projection failed for batch %s", batch_id)
        return None


def _refresh_cached_books(
    db: Any, record_id: str, batch_id: str, related_batch_id: str
) -> None:
    """Recompute one sibling record's cached books without re-projecting it.

    Called after a close is projected so its open stops reporting an unrealised
    position. Only the three bookkeeping columns are touched.
    """

    try:
        from app.funding_accounting import record_accounting

        block = record_accounting(db, batch_id, related_batch_id)
    except Exception:  # noqa: BLE001 - the sibling keeps its previous cache
        logger.exception("funding bookkeeping refresh failed for batch %s", batch_id)
        return
    if block is None:
        return
    trip_result = (block.get("roundTrip") or {}).get("result") or {}
    db.execute(
        "UPDATE execution_records SET realized_pnl = ?, funding_fees = ?,"
        " accounting_json = ?, updated_at = ? WHERE id = ?",
        (
            trip_result.get("realized") or trip_result.get("realizedExcludingFunding"),
            (block.get("funding") or {}).get("amount"),
            _json_dumps(block),
            utc_now_iso(),
            record_id,
        ),
    )


def _upsert_record(
    db: Any,
    payload: dict[str, Any],
    *,
    created_at: str,
    leg_details: list[dict[str, Any]],
) -> None:
    now = utc_now_iso()
    db.execute(
        """
        INSERT INTO execution_records (
            id, strategy_key, strategy_instance_id, batch_id, instruction_id,
            action, direction, status, failure_reason, trace_id, primary_symbol,
            primary_quantity, primary_average_price, total_fees, fee_currency,
            fee_breakdown_json, notional, leg_count, filled_leg_count, leg_details_json,
            risk_json, related_record_id, realized_pnl, funding_fees, accounting_json,
            started_at, finished_at, duration_ms,
            projected_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(batch_id) DO UPDATE SET
            strategy_key=excluded.strategy_key,
            strategy_instance_id=excluded.strategy_instance_id,
            instruction_id=excluded.instruction_id,
            action=excluded.action,
            direction=excluded.direction,
            status=excluded.status,
            failure_reason=excluded.failure_reason,
            trace_id=COALESCE(excluded.trace_id, execution_records.trace_id),
            primary_symbol=excluded.primary_symbol,
            primary_quantity=excluded.primary_quantity,
            primary_average_price=excluded.primary_average_price,
            total_fees=excluded.total_fees,
            fee_currency=excluded.fee_currency,
            fee_breakdown_json=excluded.fee_breakdown_json,
            notional=excluded.notional,
            leg_count=excluded.leg_count,
            filled_leg_count=excluded.filled_leg_count,
            leg_details_json=excluded.leg_details_json,
            risk_json=excluded.risk_json,
            related_record_id=COALESCE(excluded.related_record_id, execution_records.related_record_id),
            realized_pnl=COALESCE(excluded.realized_pnl, execution_records.realized_pnl),
            funding_fees=COALESCE(excluded.funding_fees, execution_records.funding_fees),
            accounting_json=COALESCE(excluded.accounting_json, execution_records.accounting_json),
            started_at=excluded.started_at,
            finished_at=excluded.finished_at,
            duration_ms=excluded.duration_ms,
            projected_at=excluded.projected_at,
            updated_at=excluded.updated_at
        """,
        (
            payload["id"],
            payload["strategyKey"],
            payload["strategyInstanceId"],
            payload["batchId"],
            payload["instructionId"],
            payload["action"],
            payload["direction"],
            payload["status"],
            payload["failureReason"],
            payload["traceId"],
            payload["primarySymbol"],
            payload["primaryQuantity"],
            payload["primaryAveragePrice"],
            payload["totalFees"],
            payload["feeCurrency"],
            _json_dumps(payload.get("feeBreakdown")),
            payload["notional"],
            payload["legCount"],
            payload["filledLegCount"],
            _json_dumps(leg_details),
            _json_dumps(payload["risk"]),
            payload["relatedRecordId"],
            payload.get("realizedPnl"),
            payload.get("fundingFees"),
            _json_dumps(payload.get("accounting")),
            payload["startedAt"],
            payload["finishedAt"],
            payload["durationMs"],
            now,
            created_at,
            now,
        ),
    )


def sync_venue_order_records(*, limit: int = 100) -> int:
    """Project venue-discovered orders (no platform batch) into execution records.

    Account monitoring persists MT5 deals and other out-of-band venue fills in
    `orders`/`fills`, but only a platform-submitted command creates an
    `execution_batches` row. Without this projection the execution-record page
    showed batches only, so an MT5 open/close opened outside the platform had no
    record and no full-chain view.
    """

    try:
        with connection() as db:
            # A venue order that later joins a batch is owned by that batch record;
            # drop the stand-in so the same fill is not listed twice.
            db.execute(
                "DELETE FROM execution_records WHERE strategy_key = ? AND batch_id IN ("
                "SELECT order_id FROM execution_batch_legs WHERE order_id IS NOT NULL)",
                (VENUE_STRATEGY_KEY,),
            )
            rows = db.execute(
                """
                SELECT o.* FROM orders o
                LEFT JOIN execution_batch_legs l ON l.order_id = o.id
                LEFT JOIN execution_records r ON r.batch_id = o.id
                WHERE l.id IS NULL
                  AND o.status IN ('filled', 'partially_filled')
                  AND (r.id IS NULL OR r.projected_at < o.updated_at)
                ORDER BY o.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            if not rows:
                return 0
            order_ids = [str(row["id"]) for row in rows]
            fills_by_order = _fills_for_orders(db, order_ids)
            written = 0
            for row in rows:
                order = dict(row)
                if _upsert_venue_record(db, order, fills_by_order.get(str(order["id"]), [])):
                    written += 1
            return written
    except Exception:  # noqa: BLE001 - projection must never gate the list page
        logger.exception("venue order record projection failed")
        return 0


def _upsert_venue_record(
    db: Any, order: dict[str, Any], fills: list[dict[str, Any]]
) -> bool:
    order_id = str(order["id"])
    filled = sum((_decimal(fill.get("quantity")) or Decimal("0") for fill in fills), Decimal("0"))
    if filled <= 0:
        filled = _decimal(order.get("quantity")) or Decimal("0")
    average = _average_price(fills)
    if average is None:
        declared = _decimal(order.get("price"))
        average = declared if declared is not None and declared > 0 else None
    notional = filled * average if filled > 0 and average is not None else None
    fee_currency = _quote_currency(order.get("symbol"))
    total_fees, fee_breakdown = _fee_rollup(fills, fee_currency)
    started_at = _text(order.get("created_at")) or utc_now_iso()
    fill_times = [text for fill in fills if (text := _text(fill.get("occurred_at")))]
    finished_at = max(fill_times) if fill_times else (_text(order.get("updated_at")) or started_at)
    duration_ms: int | None = None
    try:
        started = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        finished = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
        duration_ms = max(0, int((finished - started).total_seconds() * 1000))
    except ValueError:
        duration_ms = None
    order_status = _text(order.get("status"))
    status = VENUE_STATUS_MAP.get(str(order_status or "").lower(), "completed")
    leg = {
        "role": VENUE_LEG_ROLE,
        "accountId": _text(order.get("account_id")),
        "symbol": _text(order.get("symbol")),
        "side": _text(order.get("side")),
        "requestedQuantity": _text(order.get("quantity")),
        "filledQuantity": str(filled),
        "averagePrice": str(average) if average is not None else None,
        "notional": str(notional) if notional is not None else None,
        "status": order_status,
        "orderId": order_id,
        "externalOrderId": _text(order.get("external_order_id")),
        "fees": str(total_fees) if total_fees else None,
        "feeCurrency": fee_currency,
        "feeBreakdown": fee_breakdown,
        "fillCount": len(fills),
        "failureReason": None,
    }
    payload = {
        "id": f"{VENUE_RECORD_PREFIX}{order_id}",
        "strategyKey": VENUE_STRATEGY_KEY,
        "strategyInstanceId": None,
        "batchId": order_id,
        "instructionId": None,
        "action": VENUE_ACTION,
        "direction": _text(order.get("side")),
        "status": status,
        "failureReason": None,
        "traceId": None,
        "primarySymbol": leg["symbol"],
        "primaryQuantity": str(filled) if filled > 0 else None,
        "primaryAveragePrice": leg["averagePrice"],
        "totalFees": str(total_fees) if total_fees else None,
        "feeCurrency": fee_currency,
        "feeBreakdown": fee_breakdown,
        "notional": str(notional) if notional is not None else None,
        "legCount": 1,
        "filledLegCount": 1 if filled > 0 else 0,
        "legDetails": [leg],
        "risk": None,
        "relatedRecordId": None,
        "startedAt": started_at,
        "finishedAt": finished_at,
        "durationMs": duration_ms,
    }
    _upsert_record(db, payload, created_at=started_at, leg_details=[leg])
    return True


def sync_pending_records(*, limit: int = 50) -> int:
    """Backfill projections for batches that are missing or not yet projected."""

    try:
        with connection() as db:
            rows = db.execute(
                """
                SELECT b.id FROM execution_batches b
                LEFT JOIN execution_records r ON r.batch_id = b.id
                WHERE r.id IS NULL
                   OR r.projected_at < b.updated_at
                ORDER BY b.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
    except Exception:  # noqa: BLE001
        logger.exception("execution record backfill query failed")
        return 0
    written = 0
    for row in rows:
        if sync_execution_record(str(row["id"])) is not None:
            written += 1
    return written


def record_account_snapshot(
    *,
    account_id: str,
    phase: str,
    batch_id: str | None = None,
    trace_id: str | None = None,
    instruction_id: str | None = None,
    currency: str | None = None,
    balance: Any = None,
    available: Any = None,
    equity: Any = None,
    positions: list[dict[str, Any]] | None = None,
    quality_state: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Append one point-in-time account snapshot. Fail-open by design."""

    if phase not in SNAPSHOT_PHASES:
        phase = "post_submit"
    try:
        positions_list = positions or []
        with connection() as db:
            db.execute(
                """
                INSERT INTO execution_account_snapshots (
                    id, trace_id, batch_id, instruction_id, account_id, phase,
                    currency, balance, available, equity, position_count,
                    positions_json, payload_json, quality_state, captured_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    trace_id,
                    batch_id,
                    instruction_id,
                    account_id,
                    phase,
                    currency,
                    _text(balance),
                    _text(available),
                    _text(equity),
                    len(positions_list),
                    _json_dumps(positions_list),
                    _json_dumps(payload),
                    quality_state,
                    utc_now_iso(),
                ),
            )
    except Exception:  # noqa: BLE001
        logger.exception(
            "execution account snapshot failed for %s phase %s", account_id, phase
        )


def capture_account_state(
    *,
    account_id: str,
    phase: str,
    batch_id: str | None = None,
    trace_id: str | None = None,
    instruction_id: str | None = None,
) -> None:
    """Snapshot the account from the last synced venue payload, without I/O.

    Reading the venue again here would put a network round-trip inside the order
    path. The platform already persists a full account snapshot per venue sync,
    so the historical row records what the platform knew at that moment and says
    so through `quality_state`.
    """

    try:
        with connection() as db:
            account = db.execute(
                "SELECT base_currency, environment FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            snapshot = db.execute(
                "SELECT payload_json, as_of, data_quality_state, source, venue "
                "FROM account_venue_snapshots WHERE account_id = ?",
                (account_id,),
            ).fetchone()
            position_rows = [
                dict(row)
                for row in db.execute(
                    "SELECT instrument_id, net_quantity, average_price, updated_at "
                    "FROM positions WHERE account_id = ?",
                    (account_id,),
                )
            ]
        payload = _json_loads(snapshot["payload_json"]) if snapshot is not None else {}
        balances = payload.get("balances") if isinstance(payload, dict) else None
        risk = payload.get("accountRisk") if isinstance(payload, dict) else None
        equity = None
        if isinstance(risk, dict):
            breakdown = risk.get("assetBreakdown")
            if isinstance(breakdown, list):
                for item in breakdown:
                    if not isinstance(item, dict):
                        continue
                    if item.get("accountType") == "UnifiedTradingAccount":
                        equity = item.get("totalEquity")
                        break
        available = None
        if isinstance(balances, list):
            for item in balances:
                if not isinstance(item, dict):
                    continue
                if str(item.get("coin") or item.get("currency") or "").upper() == "USDT":
                    available = item.get("available") or item.get("free") or item.get("walletBalance")
                    break
        elif isinstance(balances, dict):
            usdt = balances.get("USDT")
            if isinstance(usdt, dict):
                available = usdt.get("available") or usdt.get("free")
            elif usdt is not None:
                available = usdt
        record_account_snapshot(
            account_id=account_id,
            phase=phase,
            batch_id=batch_id,
            trace_id=trace_id,
            instruction_id=instruction_id,
            currency=(account["base_currency"] if account is not None else None) or "USDT",
            balance=available,
            available=available,
            equity=equity,
            positions=position_rows,
            quality_state=(
                str(snapshot["data_quality_state"])
                if snapshot is not None and snapshot["data_quality_state"]
                else "unavailable"
            ),
            payload={
                "venueSnapshotAsOf": str(snapshot["as_of"]) if snapshot is not None else None,
                "source": str(snapshot["source"]) if snapshot is not None else None,
                "venue": str(snapshot["venue"]) if snapshot is not None else None,
                "environment": str(account["environment"]) if account is not None else None,
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("account state capture failed for %s phase %s", account_id, phase)
        print(
            f"[exec-diag] capture failed {account_id} {phase}: {exc!r}",
            file=sys.stderr,
            flush=True,
        )


def _record_row(row: Any) -> dict[str, Any]:
    raw = dict(row)
    # leg_details_json is a JSON array; parsing it with the dict helper silently
    # degraded every record to {} and crashed the detail page on .map().
    leg_details = _json_list(raw.pop("leg_details_json", None))
    fee_breakdown = _json_list(raw.pop("fee_breakdown_json", None))
    risk = _json_loads(raw.pop("risk_json", None))
    accounting = _json_loads(raw.pop("accounting_json", None))
    record = {_camel(key): value for key, value in raw.items()}
    record["legDetails"] = leg_details
    record["feeBreakdown"] = fee_breakdown
    record["risk"] = risk
    record["accounting"] = accounting or None
    return record


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part[:1].upper() + part[1:] for part in rest)


def _camel_dict(row: dict[str, Any]) -> dict[str, Any]:
    return {_camel(key): value for key, value in row.items()}


def list_execution_records(
    *,
    strategy_key: str | None = None,
    action: str | None = None,
    status: str | None = None,
    symbol: str | None = None,
    started_from: str | None = None,
    started_to: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    sync_pending_records()
    sync_venue_order_records()
    clauses: list[str] = []
    params: list[Any] = []
    if strategy_key:
        clauses.append("strategy_key = ?")
        params.append(strategy_key)
    if action:
        clauses.append("action = ?")
        params.append(action)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if symbol:
        clauses.append("UPPER(primary_symbol) LIKE ?")
        params.append(f"%{symbol.upper()}%")
    if started_from:
        clauses.append("started_at >= ?")
        params.append(started_from)
    if started_to:
        clauses.append("started_at <= ?")
        params.append(started_to)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    with connection() as db:
        total = db.execute(
            f"SELECT COUNT(*) AS total FROM execution_records {where}", params
        ).fetchone()["total"]
        rows = db.execute(
            f"""
            SELECT * FROM execution_records {where}
            ORDER BY started_at DESC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()
    return {
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "items": [_record_row(row) for row in rows],
    }


def get_execution_record_detail(record_id: str) -> dict[str, Any] | None:
    """Aggregate the full chain for one record, re-reading durable evidence."""

    with connection() as db:
        row = db.execute(
            "SELECT * FROM execution_records WHERE id = ? OR batch_id = ?",
            (record_id, record_id),
        ).fetchone()
    if row is None:
        # The funding orchestration writes the batch terminal state directly, so
        # a real trade can exist with no projection row yet. Opening its detail
        # used to answer 404 for a trade the list could already show; project on
        # demand instead of pretending the record does not exist.
        if sync_execution_record(record_id) is not None:
            with connection() as db:
                row = db.execute(
                    "SELECT * FROM execution_records WHERE batch_id = ?", (record_id,)
                ).fetchone()
        if row is None:
            # A record id is also reachable through its instruction, which is
            # what the strategy pages link with.
            with connection() as db:
                row = db.execute(
                    "SELECT * FROM execution_records WHERE instruction_id = ? "
                    "ORDER BY started_at DESC LIMIT 1",
                    (record_id,),
                ).fetchone()
    if row is None:
        return None
    record = _record_row(row)
    batch_id = record["batchId"]
    # Re-project so late fills and fees are reflected even if the writer missed
    # the terminal transition (crashed worker, manual recovery, replay).
    refreshed = sync_execution_record(batch_id, trace_id=record.get("traceId"))
    if refreshed is not None:
        with connection() as db:
            row = db.execute(
                "SELECT * FROM execution_records WHERE batch_id = ?", (batch_id,)
            ).fetchone()
        if row is not None:
            record = _record_row(row)
    with connection() as db:
        batch = db.execute(
            "SELECT * FROM execution_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        instruction = None
        if record.get("instructionId"):
            instruction = db.execute(
                "SELECT * FROM strategy_runs WHERE id = ?", (record["instructionId"],)
            ).fetchone()
        legs = [
            dict(item)
            for item in db.execute(
                "SELECT * FROM execution_batch_legs WHERE batch_id = ? ORDER BY sequence, id",
                (batch_id,),
            )
        ]
        order_ids = [str(leg["order_id"]) for leg in legs if leg.get("order_id")]
        # A chase rewrites `execution_batch_legs.order_id` on every repost, so the
        # leg table only remembers the last attempt. The attempt and release
        # tables keep every order the instruction actually created.
        attempts = [
            dict(item)
            for item in db.execute(
                """
                SELECT id, batch_id, attempt_number, limit_price, requested_quantity,
                       trade_command_id, order_id, status, cancel_requested_at,
                       cancel_terminal_at, failure_reason, created_at, updated_at,
                       quote_bid, quote_ask, quote_at
                FROM funding_perpetual_attempts
                WHERE batch_id = ? ORDER BY attempt_number
                """,
                (batch_id,),
            )
        ]
        spot_releases = [
            dict(item)
            for item in db.execute(
                """
                SELECT child_id, batch_id, cumulative_perpetual_fill, release_quantity,
                       cumulative_spot_quantity, trade_command_id, order_id, status,
                       failure_reason, created_at, updated_at
                FROM funding_spot_release_commands
                WHERE batch_id = ? ORDER BY created_at, child_id
                """,
                (batch_id,),
            )
        ]
        order_ids = list(
            dict.fromkeys(
                [
                    *order_ids,
                    *[
                        str(item["order_id"])
                        for item in attempts
                        if item.get("order_id") is not None
                    ],
                    *[
                        str(item["order_id"])
                        for item in spot_releases
                        if item.get("order_id") is not None
                    ],
                ]
            )
        )
        if not order_ids and batch is None and record.get("strategyKey") == VENUE_STRATEGY_KEY:
            # A venue-sync record stands for exactly one venue order, whose id is
            # stored as `batch_id`; the batch/legs chain does not exist for it.
            order_ids = [str(record["batchId"])]
        orders: list[dict[str, Any]] = []
        fills: list[dict[str, Any]] = []
        if order_ids:
            placeholders = ",".join("?" for _ in order_ids)
            orders = [
                dict(item)
                for item in db.execute(
                    f"SELECT * FROM orders WHERE id IN ({placeholders}) ORDER BY created_at",
                    order_ids,
                )
            ]
            fills = [
                dict(item)
                for item in db.execute(
                    f"""
                    SELECT f.*, o.symbol AS order_symbol, o.side AS order_side
                    FROM fills f LEFT JOIN orders o ON o.id = f.order_id
                    WHERE f.order_id IN ({placeholders})
                    ORDER BY f.occurred_at, f.id
                    """,
                    order_ids,
                )
            ]
        snapshots = [
            {
                **_camel_dict(dict(item)),
                "positions": _json_list(item["positions_json"]),
                "payload": _json_loads(item["payload_json"]),
            }
            for item in db.execute(
                "SELECT * FROM execution_account_snapshots WHERE batch_id = ? "
                "ORDER BY captured_at",
                (batch_id,),
            )
        ]
        if not snapshots:
            # No batch-time snapshots were captured for this trade (older batch,
            # or the record hook never ran). Fall back to the venue balance
            # series so the account still has evidence on both sides of it.
            snapshots = _derived_account_snapshots(
                db,
                account_ids=[
                    str(item["account_id"]) for item in legs if item.get("account_id")
                ]
                or [
                    str(item["account_id"]) for item in orders if item.get("account_id")
                ],
                batch_id=batch_id,
                instruction_id=_text(record.get("instructionId")),
                trace_id=_text(record.get("traceId")),
                started_at=record.get("startedAt"),
                finished_at=record.get("finishedAt"),
            )
        related = None
        if record.get("relatedRecordId"):
            related_row = db.execute(
                "SELECT * FROM execution_records WHERE id = ?",
                (record["relatedRecordId"],),
            ).fetchone()
            related = _record_row(related_row) if related_row is not None else None
    from app.execution_steps import list_execution_steps

    command_ids = [str(item["command_id"]) for item in orders if item.get("command_id")]
    # Every leg dispatches under its own trace and the batch stages carry no
    # command, so the record's timeline is the union of the batch and its legs.
    # The pre-claim stages carry only the run trace (no batch id yet), so that
    # trace is unioned in as well; otherwise cross-spread timelines began at
    # the resource-claim step.
    timeline = list_execution_steps(
        batch_id=batch_id,
        command_ids=command_ids,
        order_ids=order_ids,
        unbound_trace_id=_text(record.get("traceId")),
    )
    if not timeline["steps"] and record.get("traceId"):
        timeline = list_execution_steps(trace_id=record["traceId"])
    plan = _json_loads(instruction["execution_plan_json"]) if instruction is not None else {}
    fills_by_order: dict[str, list[dict[str, Any]]] = {}
    for fill in fills:
        fills_by_order.setdefault(str(fill.get("order_id") or ""), []).append(fill)
    attempt_details = [_attempt_detail(item, fills_by_order) for item in attempts]
    release_details = [_release_detail(item, fills_by_order) for item in spot_releases]
    # Books are recomputed here rather than read from the cached column: the
    # counterpart may have been projected after this row, and the whole point is
    # to answer "what did it cost" from current evidence.
    accounting = None
    try:
        from app.funding_accounting import record_accounting

        with connection() as db:
            accounting = record_accounting(
                db, batch_id, (related or {}).get("batchId") if related else None
            )
    except Exception:  # noqa: BLE001 - a bookkeeping gap must not hide the record
        logger.exception("funding bookkeeping failed for batch %s", batch_id)
    if accounting:
        trip_result = (accounting.get("roundTrip") or {}).get("result") or {}
        record["fundingFees"] = (accounting.get("funding") or {}).get("amount")
        record["realizedPnl"] = trip_result.get("realized") or trip_result.get(
            "realizedExcludingFunding"
        )
    return {
        "record": record,
        "batch": dict(batch) if batch is not None else None,
        "instruction": (
            {
                **_camel_dict(dict(instruction)),
                "requestedParameters": _json_loads(instruction["requested_parameters_json"]),
                "executionPlan": _json_loads(instruction["execution_plan_json"]),
            }
            if instruction is not None
            else None
        ),
        "legs": legs,
        "orders": orders,
        "fills": fills,
        "accountSnapshots": snapshots,
        "timeline": timeline,
        "relatedRecord": related,
        # Everything below answers "was the frozen plan actually executed?",
        # which the leg/order tables alone cannot prove once a chase reposts.
        "planLegs": _plan_leg_details(plan),
        "attempts": attempt_details,
        "spotReleases": release_details,
        "accounting": accounting,
        "compliance": _execution_compliance(
            record=record,
            plan=plan,
            attempts=attempt_details,
            releases=release_details,
            fills=fills,
            risk=record.get("risk"),
        ),
    }


def _plan_leg_details(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the frozen per-leg execution parameters the instruction ran under."""
    rows: list[dict[str, Any]] = []
    for leg in plan.get("legs") or []:
        if not isinstance(leg, dict):
            continue
        rows.append(
            {
                "role": leg.get("role"),
                "symbol": leg.get("external_symbol") or leg.get("symbol"),
                "side": leg.get("side"),
                "executionPolicy": leg.get("execution_policy"),
                "maximumQuantity": _text(leg.get("maximum_quantity")),
                "limitPrice": _text(leg.get("limit_price")),
                "reduceOnly": leg.get("reduce_only"),
                "quantityStep": _text(leg.get("quantity_step")),
                "priceTick": _text(leg.get("price_tick")),
                "minimumQuantity": _text(leg.get("minimum_quantity")),
                "ttlSeconds": leg.get("ttl_seconds"),
                "checkIntervalSeconds": leg.get("check_interval_seconds"),
                "maxMutations": leg.get("max_mutations"),
                "dependsOn": leg.get("depends_on"),
                "releaseCondition": leg.get("release_condition"),
                "releaseRatio": _text(leg.get("release_ratio")),
                "releaseCap": _text(leg.get("release_cap")),
            }
        )
    return rows


def _fills_summary(fills: list[dict[str, Any]]) -> tuple[Decimal, Decimal | None, int]:
    filled = Decimal("0")
    notional = Decimal("0")
    count = 0
    for fill in fills:
        quantity = _decimal(fill.get("quantity"))
        price = _decimal(fill.get("price"))
        if quantity is None:
            continue
        filled += quantity
        if price is not None:
            notional += quantity * price
        count += 1
    average = (notional / filled) if filled > 0 and count else None
    return filled, average, count


def _attempt_detail(
    attempt: dict[str, Any], fills_by_order: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    order_id = _text(attempt.get("order_id"))
    filled, average, count = _fills_summary(fills_by_order.get(order_id or "", []))
    return {
        "attemptId": _text(attempt.get("id")),
        "attemptNumber": attempt.get("attempt_number"),
        "limitPrice": _text(attempt.get("limit_price")),
        "requestedQuantity": _text(attempt.get("requested_quantity")),
        "filledQuantity": str(filled),
        "averagePrice": str(average) if average is not None else None,
        "fillCount": count,
        "status": _text(attempt.get("status")),
        "orderId": order_id,
        "tradeCommandId": _text(attempt.get("trade_command_id")),
        "cancelRequestedAt": _text(attempt.get("cancel_requested_at")),
        "cancelTerminalAt": _text(attempt.get("cancel_terminal_at")),
        "failureReason": _text(attempt.get("failure_reason")),
        "quoteBid": _text(attempt.get("quote_bid")),
        "quoteAsk": _text(attempt.get("quote_ask")),
        "quoteAt": _text(attempt.get("quote_at")),
        "createdAt": _text(attempt.get("created_at")),
        "updatedAt": _text(attempt.get("updated_at")),
    }


def _release_detail(
    release: dict[str, Any], fills_by_order: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    order_id = _text(release.get("order_id"))
    filled, average, count = _fills_summary(fills_by_order.get(order_id or "", []))
    return {
        "childId": _text(release.get("child_id")),
        "cumulativePerpetualFill": _text(release.get("cumulative_perpetual_fill")),
        "releaseQuantity": _text(release.get("release_quantity")),
        "cumulativeSpotQuantity": _text(release.get("cumulative_spot_quantity")),
        "filledQuantity": str(filled),
        "averagePrice": str(average) if average is not None else None,
        "fillCount": count,
        "status": _text(release.get("status")),
        "orderId": order_id,
        "tradeCommandId": _text(release.get("trade_command_id")),
        "failureReason": _text(release.get("failure_reason")),
        "createdAt": _text(release.get("created_at")),
        "updatedAt": _text(release.get("updated_at")),
    }


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=UTC)


def _check(
    key: str,
    label: str,
    status: str,
    *,
    expected: Any = None,
    actual: Any = None,
    detail: str | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "status": status,
        "expected": None if expected is None else str(expected),
        "actual": None if actual is None else str(actual),
        "detail": detail,
    }


def _execution_compliance(
    *,
    record: dict[str, Any],
    plan: dict[str, Any],
    attempts: list[dict[str, Any]],
    releases: list[dict[str, Any]],
    fills: list[dict[str, Any]],
    risk: Any,
) -> dict[str, Any]:
    """Compare what happened against the frozen plan, check by check.

    Status vocabulary: `pass` (evidence proves compliance), `fail` (evidence
    contradicts the plan), `unverified` (evidence is missing, e.g. an attempt
    recorded before quote snapshots existed) and `not_applicable`.
    """
    legs = {
        str(leg.get("role")): leg
        for leg in (plan.get("legs") or [])
        if isinstance(leg, dict) and leg.get("role")
    }
    perp = legs.get("perpetual_leg")
    spot = legs.get("spot_leg")
    if perp is None:
        return {"applicable": False, "checks": [], "summary": None}

    checks: list[dict[str, Any]] = []
    perp_max = _decimal(perp.get("maximum_quantity")) or Decimal("0")
    ttl = int(perp.get("ttl_seconds") or 0)
    max_mutations = int(perp.get("max_mutations") or 0)
    interval = int(perp.get("check_interval_seconds") or 0)
    tick = _decimal(perp.get("price_tick")) or Decimal("0")
    policy = str(perp.get("execution_policy") or "")
    is_chase = policy == "post_only_chase"

    checks.append(
        _check(
            "plan_frozen",
            "指令计划已冻结",
            "pass" if plan.get("created_at") else "unverified",
            expected="plan with legs",
            actual=f"{len(legs)} legs / {policy}",
            detail=f"adapter {plan.get('adapter_version')}",
        )
    )

    attempt_count = len(attempts)
    budget = max_mutations + 1
    checks.append(
        _check(
            "attempt_budget",
            "永续委托次数不超过上限",
            "pass" if attempt_count <= budget else "fail",
            expected=f"<= {budget}",
            actual=attempt_count,
            detail=f"maxMutations={max_mutations}",
        )
    )

    first_attempt_at = _parse_time(attempts[0]["createdAt"]) if attempts else None
    # TTL bounds *re-quoting*, not the runner's final reconciliation pass. A last
    # attempt created inside the window but confirmed a moment later is still a
    # compliant chase; using `updatedAt` charged that settle time to the strategy.
    last_attempt_at = _parse_time(attempts[-1]["createdAt"]) if attempts else None
    if is_chase and first_attempt_at and last_attempt_at:
        elapsed = (last_attempt_at - first_attempt_at).total_seconds()
        checks.append(
            _check(
                "chase_ttl",
                "追价在 TTL 内结束",
                "pass" if elapsed <= ttl else "fail",
                expected=f"<= {ttl}s",
                actual=f"{elapsed:.1f}s",
                detail="按最后一次改单时间计，不含终态核对耗时",
            )
        )
    else:
        checks.append(
            _check(
                "chase_ttl",
                "追价在 TTL 内结束",
                "not_applicable",
                expected=f"<= {ttl}s",
                detail="仅挂单追价使用 TTL",
            )
        )

    if is_chase and attempt_count > 1:
        gaps = []
        for previous, current in zip(attempts, attempts[1:]):
            left, right = _parse_time(previous["createdAt"]), _parse_time(current["createdAt"])
            if left and right:
                gaps.append((right - left).total_seconds())
        worst = min(gaps) if gaps else None
        checks.append(
            _check(
                "chase_interval",
                "相邻改单间隔不短于评估间隔",
                "unverified" if worst is None else "pass" if worst >= interval else "fail",
                expected=f">= {interval}s",
                actual="—" if worst is None else f"最小 {worst:.1f}s",
            )
        )
        moves = []
        for previous, current in zip(attempts, attempts[1:]):
            left = _decimal(previous["limitPrice"])
            right = _decimal(current["limitPrice"])
            if left is not None and right is not None:
                moves.append(abs(right - left))
        smallest = min(moves) if moves else None
        checks.append(
            _check(
                "chase_tick",
                "每次改价至少移动一个 tick",
                "unverified"
                if smallest is None or tick <= 0
                else "pass"
                if smallest >= tick
                else "fail",
                expected=f">= {tick}",
                actual="—" if smallest is None else str(smallest),
            )
        )
    else:
        checks.append(
            _check(
                "chase_interval",
                "相邻改单间隔不短于评估间隔",
                "not_applicable",
                expected=f">= {interval}s",
                detail="未发生改单",
            )
        )
        checks.append(
            _check(
                "chase_tick",
                "每次改价至少移动一个 tick",
                "not_applicable",
                expected=f">= {tick}",
                detail="未发生改单",
            )
        )

    perp_filled_attempts = sum(
        (_decimal(item["filledQuantity"]) or Decimal("0")) for item in attempts
    )
    checks.append(
        _check(
            "quantity_cap",
            "永续累计请求不超过指令上限",
            "pass" if perp_filled_attempts <= perp_max else "fail",
            expected=f"<= {perp_max}",
            actual=perp_filled_attempts,
        )
    )

    if policy == "fok":
        # FOK is decided at submit. Three outcomes are legal-or-not, and only
        # two of them are errors: exactly-full is the contract, zero fill is the
        # venue declining the whole order (no spot leg may exist), and anything
        # in between is the case this policy exists to make impossible.
        zero_fill_clean = perp_filled_attempts == 0 and not releases
        exact = (
            attempt_count == 1
            and perp_filled_attempts == perp_max
            and str(attempts[0]["status"]) == "filled"
        )
        if exact:
            status, detail = "pass", None
        elif zero_fill_clean:
            status, detail = "pass", "零成交且未释放现货：场馆接受但未成交，属合规收摊"
        elif perp_filled_attempts == 0:
            status, detail = "fail", "永续零成交却释放了现货"
        else:
            status, detail = "fail", "FOK 出现部分成交，现货对冲已暂停"
        checks.append(
            _check(
                "fok_full_fill",
                "FOK 必须精确全成交才放现货",
                status,
                expected=f"1 次委托 / 成交 {perp_max} 或 0",
                actual=f"{attempt_count} 次 / 成交 {perp_filled_attempts} / 释放 {len(releases)} 次",
                detail=detail,
            )
        )
    else:
        checks.append(
            _check(
                "fok_full_fill",
                "FOK 必须精确全成交才放现货",
                "not_applicable",
                detail=f"当前策略 {policy or '未知'}",
            )
        )

    checks.append(
        _check(
            "reduce_only",
            "平仓腿只减仓",
            "pass"
            if str(record.get("action")) != CLOSE_ACTION or perp.get("reduce_only") is True
            else "fail",
            expected=True if str(record.get("action")) == CLOSE_ACTION else "n/a",
            actual=perp.get("reduce_only"),
        )
    )

    spot_at: datetime | None = None
    if spot is not None and releases:
        cap = _decimal(spot.get("release_cap")) or Decimal("0")
        spot_step = _decimal(spot.get("quantity_step")) or Decimal("0")
        violated = []
        for release in releases:
            cumulative = _decimal(release["cumulativePerpetualFill"]) or Decimal("0")
            allowed = cap
            if perp_max > 0 and spot_step > 0:
                proportional = cumulative * cap / perp_max
                steps = (proportional / spot_step).to_integral_value(rounding=ROUND_FLOOR)
                allowed = min(steps * spot_step, cap)
            released = _decimal(release["releaseQuantity"]) or Decimal("0")
            if released > allowed:
                violated.append(f"#{release['childId']}: {released} > {allowed}")
        checks.append(
            _check(
                "release_ratio",
                "现货释放不超过永续成交对应比例",
                "pass" if not violated else "fail",
                expected=f"<= {cap}",
                actual=f"{len(releases)} 次释放",
                detail="；".join(violated) or None,
            )
        )
        spot_at = _parse_time(releases[0]["createdAt"])

    perp_fill_times = [
        _parse_time(fill.get("occurred_at"))
        for fill in fills
        if str(fill.get("order_id") or "") in {str(item["orderId"]) for item in attempts}
    ]
    perp_fill_times = [stamp for stamp in perp_fill_times if stamp is not None]
    first_perp_fill = min(perp_fill_times) if perp_fill_times else None
    if first_perp_fill and spot_at:
        checks.append(
            _check(
                "perpetual_first",
                "永续先成交、现货后释放",
                "pass" if spot_at >= first_perp_fill else "fail",
                expected="现货晚于永续首笔成交",
                actual=(spot_at - first_perp_fill).total_seconds(),
                detail="秒",
            )
        )
    else:
        checks.append(
            _check(
                "perpetual_first",
                "永续先成交、现货后释放",
                "unverified",
                detail="缺少任一腿的成交时间证据",
            )
        )

    risk_map = dict(risk) if risk else {}
    max_delay = risk_map.get("max_leg_delay_seconds")
    if first_perp_fill and spot_at and max_delay is not None:
        delay = (spot_at - first_perp_fill).total_seconds()
        checks.append(
            _check(
                "leg_delay",
                "腿间延迟在策略上限内",
                "pass" if delay <= float(max_delay) else "fail",
                expected=f"<= {max_delay}s",
                actual=f"{delay:.3f}s",
            )
        )
    else:
        checks.append(
            _check(
                "leg_delay",
                "腿间延迟在策略上限内",
                "unverified",
                expected="—" if max_delay is None else f"<= {max_delay}s",
                detail="缺少成交时间或策略阈值",
            )
        )

    residual = _decimal(risk_map.get("residual_exposure_notional"))
    limit = _decimal(risk_map.get("max_residual_notional"))
    quality = _text(risk_map.get("data_quality_state"))
    terminal = str(record.get("status")) in TERMINAL_STATUSES
    if residual is None or limit is None:
        checks.append(
            _check("residual", "残余敞口未超策略上限", "unverified", detail="缺少风险结算行")
        )
    else:
        # Incomplete market data is a missing measurement, not a breach: the
        # policy escalates on it, but the execution itself cannot be called
        # non-compliant for a quote the venue never delivered.
        detail = None
        if residual > limit:
            status = "fail"
            detail = f"残余 {residual} > 上限 {limit}"
        elif quality != "complete":
            status = "unverified"
            detail = f"行情质量 {quality or '未知'}，策略已按超限处置，残余数值本身未超限"
        elif not terminal:
            status = "unverified"
            detail = "批次尚未进入终态"
        else:
            status = "pass"
            if residual > 0:
                detail = f"残余 {residual} {risk_map.get('residual_currency') or ''}".strip()
        checks.append(
            _check(
                "residual",
                "残余敞口未超策略上限",
                status,
                expected=f"<= {limit}",
                actual=str(residual),
                detail=detail,
            )
        )
    checks.append(
        _check(
            "data_quality",
            "行情质量为 complete",
            "pass" if quality == "complete" else "unverified",
            expected="complete",
            actual=quality or "未知",
            detail=None if quality == "complete" else "行情缺失属外部条件，不代表执行违规",
        )
    )

    # The whole point of releasing spot only on verified perpetual fills is that
    # a cancelled or expired order must not leave a naked perpetual short. Prove
    # the released quantity actually covers the confirmed increment.
    released_submitted = sum(
        (
            _decimal(item.get("releaseQuantity")) or Decimal("0")
            for item in releases
            if item.get("orderId")
        ),
        Decimal("0"),
    )
    confirmed_fill = perp_filled_attempts
    if spot is None or confirmed_fill <= 0 or perp_max <= 0:
        checks.append(
            _check(
                "release_covers_fill",
                "现货释放覆盖已核实成交",
                "not_applicable",
                detail="无可核实的永续成交",
            )
        )
    else:
        cap = _decimal(spot.get("release_cap")) or Decimal("0")
        spot_step = _decimal(spot.get("quantity_step")) or Decimal("0")
        required = cap
        if spot_step > 0:
            proportional = confirmed_fill * cap / perp_max
            steps = (proportional / spot_step).to_integral_value(rounding=ROUND_FLOOR)
            required = min(steps * spot_step, cap)
        shortfall = required - released_submitted
        if cap <= 0:
            # Without a release cap the plan never promised a hedge, so there is
            # nothing to compare against.
            checks.append(
                _check(
                    "release_covers_fill",
                    "现货释放覆盖已核实成交",
                    "unverified",
                    expected="releaseCap",
                    detail="执行计划缺少现货释放上限",
                )
            )
        elif required <= 0:
            # A fill smaller than one Spot step cannot be hedged at all; that is
            # a limit of the instrument, not of the strategy.
            checks.append(
                _check(
                    "release_covers_fill",
                    "现货释放覆盖已核实成交",
                    "not_applicable",
                    expected=f">= 1 步长 {spot_step}",
                    actual=str(released_submitted),
                    detail="成交不足一个现货步长，无法执行对冲",
                )
            )
        else:
            checks.append(
                _check(
                    "release_covers_fill",
                    "现货释放覆盖已核实成交",
                    "pass" if shortfall <= 0 else "fail",
                    expected=f">= {required}",
                    actual=str(released_submitted),
                    detail=(
                        None
                        if shortfall <= 0
                        else f"现货少释放 {shortfall}，永续敞口未被对冲"
                    ),
                )
            )

    missing_quotes = [item["attemptNumber"] for item in attempts if not item.get("quoteBid")]
    if not attempts:
        checks.append(
            _check("quote_snapshot", "每次委托都有盘口快照", "unverified", detail="无委托记录")
        )
    else:
        checks.append(
            _check(
                "quote_snapshot",
                "每次委托都有盘口快照",
                "pass" if not missing_quotes else "unverified",
                expected=f"{len(attempts)} 条快照",
                actual=f"{len(attempts) - len(missing_quotes)} 条",
                detail=(
                    None
                    if not missing_quotes
                    else f"第 {','.join(str(item) for item in missing_quotes)} 次委托早于快照落库"
                ),
            )
        )

    failed = [item for item in checks if item["status"] == "fail"]
    unverified = [item for item in checks if item["status"] == "unverified"]
    return {
        "applicable": True,
        "checks": checks,
        "summary": {
            "total": len(checks),
            "passed": sum(1 for item in checks if item["status"] == "pass"),
            "failed": len(failed),
            "unverified": len(unverified),
            "verdict": "fail" if failed else "unverified" if unverified else "pass",
        },
    }
