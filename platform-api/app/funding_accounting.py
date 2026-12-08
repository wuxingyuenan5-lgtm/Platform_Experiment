"""Funding carry bookkeeping: gross fill -> fee -> net inventory -> all-in price.

`execution_records` answers "was the frozen plan executed". This module answers
the next two questions the operator actually asks:

* For one batch - what did each leg really cost? Gross quantity and notional are
  not the cost, because the Spot buy pays its fee in the base asset (so the coin
  received is less than the coin bought) and the perpetual leg pays in the
  settlement asset.
* For a round trip - did the basis converge, and what is left after fees and
  funding? That needs both the open and the close batch, so it is only computed
  when the counterpart record exists and both legs are terminal.

Nothing here invents a number. When an input cannot be verified (a fee receipt
missing, no funding settlement yet, a counterpart that never happened) the field
is `None` and its name is listed in `missing`, so a gap stays visible instead of
being reported as zero.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from app.database import connection

ZERO = Decimal("0")
PERPETUAL_ROLE = "perpetual_leg"
SPOT_ROLE = "spot_leg"
QUOTE_CURRENCIES = ("USDT", "USDC", "USD")
TERMINAL_BATCH_STATUSES = frozenset(
    {"completed", "hedged", "failed", "rejected", "manual_intervention", "canceled"}
)


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        parsed = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    return parsed if parsed.is_finite() else None


def _s(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _quote_currency(symbol: Any) -> str:
    text = (_text(symbol) or "").upper().split(".")[0]
    for currency in QUOTE_CURRENCIES:
        if text.endswith(currency):
            return currency
    return "USDT"


def _parse_time(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def _order_ids(db: Any, batch_id: str) -> tuple[list[str], list[str]]:
    """Return (perpetual order ids, spot order ids) that actually carried fills.

    A chase rewrites `execution_batch_legs.order_id` on every repost, so the leg
    table only remembers the last attempt. The attempt and release tables keep
    every order the instruction created, and both must be summed or a partial
    fill on an earlier attempt disappears from the books.
    """

    perp: list[str] = []
    spot: list[str] = []
    for row in db.execute(
        "SELECT role, order_id FROM execution_batch_legs WHERE batch_id = ?", (batch_id,)
    ):
        if not row["order_id"]:
            continue
        target = perp if str(row["role"]) == PERPETUAL_ROLE else spot
        target.append(str(row["order_id"]))
    for row in db.execute(
        "SELECT order_id FROM funding_perpetual_attempts WHERE batch_id = ?", (batch_id,)
    ):
        if row["order_id"]:
            perp.append(str(row["order_id"]))
    for row in db.execute(
        "SELECT order_id FROM funding_spot_release_commands WHERE batch_id = ?", (batch_id,)
    ):
        if row["order_id"]:
            spot.append(str(row["order_id"]))
    return list(dict.fromkeys(perp)), list(dict.fromkeys(spot))


def _fills(db: Any, order_ids: list[str]) -> list[dict[str, Any]]:
    if not order_ids:
        return []
    placeholders = ",".join("?" for _ in order_ids)
    return [
        dict(row)
        for row in db.execute(
            f"""
            SELECT f.order_id, f.quantity, f.price, f.fee, f.fee_currency, f.occurred_at,
                   o.symbol AS symbol, o.side AS side
            FROM fills f LEFT JOIN orders o ON o.id = f.order_id
            WHERE f.order_id IN ({placeholders})
            ORDER BY f.occurred_at, f.id
            """,
            order_ids,
        )
    ]


def _base_currency(db: Any, order_ids: list[str], symbol: str | None) -> str | None:
    if order_ids:
        placeholders = ",".join("?" for _ in order_ids)
        row = db.execute(
            f"SELECT i.base_currency FROM orders o JOIN instruments i ON i.id = o.instrument_id "
            f"WHERE o.id IN ({placeholders}) AND i.base_currency IS NOT NULL LIMIT 1",
            order_ids,
        ).fetchone()
        if row is not None and row["base_currency"]:
            return str(row["base_currency"])
    text = (_text(symbol) or "").upper().split(".")[0]
    quote = _quote_currency(symbol)
    if text.endswith(quote) and len(text) > len(quote):
        return text[: -len(quote)]
    return None


def _leg_book(
    *,
    role: str,
    fills: list[dict[str, Any]],
    base_currency: str | None,
    quantity_step: Decimal | None,
) -> dict[str, Any] | None:
    """Turn one leg's fills into gross / fee / net / all-in price."""

    if not fills:
        return None
    symbol = next((_text(fill.get("symbol")) for fill in fills if fill.get("symbol")), None)
    side = next((_text(fill.get("side")) for fill in fills if fill.get("side")), None)
    settlement = _quote_currency(symbol)
    gross = ZERO
    notional = ZERO
    quote_fee = ZERO
    base_fee = ZERO
    fee_unknown = False
    fees_by_currency: dict[str, Decimal] = {}
    for fill in fills:
        quantity = _decimal(fill.get("quantity"))
        price = _decimal(fill.get("price"))
        if quantity is None or quantity <= 0 or price is None or price <= 0:
            continue
        gross += quantity
        notional += quantity * price
        fee = _decimal(fill.get("fee"))
        if fee is None:
            fee_unknown = True
            continue
        currency = (_text(fill.get("fee_currency")) or settlement).upper()
        fees_by_currency[currency] = fees_by_currency.get(currency, ZERO) + fee
        if currency == settlement:
            quote_fee += fee
        elif base_currency is not None and currency == base_currency:
            base_fee += fee
        else:
            # A fee denominated in a third asset cannot be valued from this leg
            # alone; keep it visible but stop claiming an all-in price.
            fee_unknown = True
    if gross <= 0:
        return None
    average = notional / gross
    net_quantity = gross - base_fee if base_currency is not None else gross
    if side == "sell":
        cash_flow = notional - quote_fee
    else:
        cash_flow = -(notional + quote_fee)
    all_in_unit_price = (
        abs(cash_flow) / net_quantity if net_quantity > 0 else None
    )
    return {
        "role": role,
        "symbol": symbol,
        "side": side,
        "baseCurrency": base_currency,
        "settlementCurrency": settlement,
        "grossQuantity": _s(gross),
        "averagePrice": _s(average),
        "grossNotional": _s(notional),
        "quoteFee": _s(quote_fee),
        "baseFee": _s(base_fee) if base_currency is not None else None,
        "feeByCurrency": [
            {"currency": currency, "amount": str(amount)}
            for currency, amount in fees_by_currency.items()
        ],
        "feeComplete": not fee_unknown,
        "netQuantity": _s(net_quantity),
        "cashFlow": _s(cash_flow),
        "allInUnitPrice": _s(all_in_unit_price),
        "fillCount": len(fills),
        # Sub-step remains are rounding, not a missing fill.
        "netQuantityStep": _s(quantity_step),
        "firstFillAt": _text(fills[0].get("occurred_at")),
        "lastFillAt": _text(fills[-1].get("occurred_at")),
    }


def _funding_income(
    db: Any, batch_id: str, symbol: str | None, started_at: str | None, finished_at: str | None
) -> dict[str, Any]:
    """Real funding settlement for this batch, or an explicit gap.

    Attribution is evidence-driven: an explicit batch id on the financial fact
    wins, otherwise a venue funding event on the same symbol inside the batch
    window is used only when it is the single unambiguous candidate.
    """

    facts = db.execute(
        "SELECT amount, currency FROM financial_facts WHERE fact_type = 'funding' "
        "AND json_extract(payload_json, '$.batchId') = ?",
        (batch_id,),
    ).fetchall()
    if facts:
        if not all(str(row["currency"]) == "USDT" for row in facts):
            return {"amount": None, "source": "mixed_currency", "events": len(facts)}
        total = sum((_decimal(row["amount"]) or ZERO for row in facts), ZERO)
        return {"amount": _s(total), "source": "financial_fact", "events": len(facts)}
    if not symbol or not started_at:
        return {"amount": None, "source": "unavailable", "events": 0}
    rows = db.execute(
        """
        SELECT e.amount, e.currency, e.occurred_at
        FROM venue_account_events e
        WHERE e.event_type = 'funding'
          AND e.occurred_at >= ? AND e.occurred_at <= ?
          AND e.instrument_id IN (SELECT DISTINCT instrument_id FROM orders WHERE symbol = ?)
        """,
        (started_at, finished_at or "9999-12-31", symbol),
    ).fetchall()
    if not rows:
        return {"amount": None, "source": "unsettled", "events": 0}
    if len(rows) > 1 or any(str(row["currency"]) != "USDT" for row in rows):
        # Several settlements cannot be split across positions without an
        # explicit attribution; report the gap instead of guessing a share.
        return {"amount": None, "source": "ambiguous", "events": len(rows)}
    return {
        "amount": _s(_decimal(rows[0]["amount"]) or ZERO),
        "source": "venue_event",
        "events": 1,
    }


def batch_book(db: Any, batch_id: str) -> dict[str, Any] | None:
    """Book one execution batch. Returns None when the batch has no fills at all."""

    batch = db.execute(
        "SELECT id, strategy_instruction_id, status, created_at, updated_at, direction "
        "FROM execution_batches WHERE id = ?",
        (batch_id,),
    ).fetchone()
    if batch is None:
        return None
    instruction = None
    plan: dict[str, Any] = {}
    requested: dict[str, Any] = {}
    action = None
    if batch["strategy_instruction_id"]:
        instruction = db.execute(
            "SELECT action, requested_parameters_json, execution_plan_json FROM strategy_runs "
            "WHERE id = ?",
            (batch["strategy_instruction_id"],),
        ).fetchone()
    if instruction is not None:
        action = _text(instruction["action"])
        try:
            plan = json.loads(instruction["execution_plan_json"] or "{}")
        except (TypeError, ValueError):
            plan = {}
        try:
            requested = json.loads(instruction["requested_parameters_json"] or "{}")
        except (TypeError, ValueError):
            requested = {}
    if action is None:
        action = "close" if requested.get("targetOpenInstructionId") else "open"

    perp_order_ids, spot_order_ids = _order_ids(db, batch_id)
    perp_fills = _fills(db, perp_order_ids)
    spot_fills = _fills(db, spot_order_ids)
    if not perp_fills and not spot_fills:
        return None

    plan_legs = {
        str(leg.get("role")): leg
        for leg in (plan.get("legs") or [])
        if isinstance(leg, dict) and leg.get("role")
    }
    perp_leg = plan_legs.get(PERPETUAL_ROLE) or {}
    spot_leg = plan_legs.get(SPOT_ROLE) or {}
    perp_base = _base_currency(db, perp_order_ids, _text(perp_leg.get("external_symbol")))
    spot_base = _base_currency(db, spot_order_ids, _text(spot_leg.get("external_symbol")))

    perpetual = _leg_book(
        role="perpetual",
        fills=perp_fills,
        base_currency=perp_base,
        quantity_step=_decimal(perp_leg.get("quantity_step")),
    )
    spot = _leg_book(
        role="spot",
        fills=spot_fills,
        base_currency=spot_base,
        quantity_step=_decimal(spot_leg.get("quantity_step")),
    )

    missing: list[str] = []
    if perpetual is None:
        missing.append("perpetualFills")
    elif not perpetual["feeComplete"]:
        missing.append("perpetualFee")
    if spot is None:
        missing.append("spotFills")
    elif not spot["feeComplete"]:
        missing.append("spotFee")

    settlement = (spot or perpetual or {}).get("settlementCurrency") or "USDT"
    cash_flow = ZERO
    for leg in (perpetual, spot):
        if leg and leg["cashFlow"] is not None:
            cash_flow += _decimal(leg["cashFlow"]) or ZERO
    funding = _funding_income(
        db,
        batch_id,
        (spot or {}).get("symbol") or (perpetual or {}).get("symbol"),
        _text(batch["created_at"]),
        _text(batch["updated_at"]) if str(batch["status"]) in TERMINAL_BATCH_STATUSES else None,
    )

    return {
        "batchId": batch_id,
        "action": action,
        "status": _text(batch["status"]),
        "settlementCurrency": settlement,
        "perpetual": perpetual,
        "spot": spot,
        "cashFlow": _s(cash_flow),
        "funding": funding,
        "missing": missing,
        "complete": not missing and funding["amount"] is not None,
    }


def _ledger_rows(open_book: dict[str, Any], close_book: dict[str, Any] | None) -> list[dict[str, Any]]:
    """One row per cash movement, ordered the way the position was built."""

    rows: list[dict[str, Any]] = []
    sequence = 1
    for book in (open_book, close_book):
        if not book:
            continue
        for role in ("spot", "perpetual"):
            leg = book.get(role)
            if not leg:
                continue
            rows.append(
                {
                    "sequence": sequence,
                    "phase": book["action"],
                    "batchId": book["batchId"],
                    "leg": role,
                    "side": leg["side"],
                    "symbol": leg["symbol"],
                    "quantity": leg["grossQuantity"],
                    "averagePrice": leg["averagePrice"],
                    "notional": leg["grossNotional"],
                    "quoteFee": leg["quoteFee"],
                    "baseFee": leg["baseFee"],
                    "netQuantity": leg["netQuantity"],
                    "cashFlow": leg["cashFlow"],
                    "allInUnitPrice": leg["allInUnitPrice"],
                    "settlementCurrency": leg["settlementCurrency"],
                }
            )
            sequence += 1
    return rows


def round_trip(open_book: dict[str, Any], close_book: dict[str, Any]) -> dict[str, Any]:
    """Compare the open and the close: basis convergence and realised result."""

    open_perp, open_spot = open_book.get("perpetual"), open_book.get("spot")
    close_perp, close_spot = close_book.get("perpetual"), close_book.get("spot")
    missing: list[str] = []

    def _avg(leg: dict[str, Any] | None) -> Decimal | None:
        return _decimal(leg.get("averagePrice")) if leg else None

    open_basis = (
        _avg(open_spot) - _avg(open_perp)
        if _avg(open_spot) is not None and _avg(open_perp) is not None
        else None
    )
    close_basis = (
        _avg(close_spot) - _avg(close_perp)
        if _avg(close_spot) is not None and _avg(close_perp) is not None
        else None
    )
    if open_basis is None:
        missing.append("openBasis")
    if close_basis is None:
        missing.append("closeBasis")
    convergence = (
        open_basis - close_basis
        if open_basis is not None and close_basis is not None
        else None
    )

    perp_quantity = _decimal((close_perp or {}).get("grossQuantity")) or _decimal(
        (open_perp or {}).get("grossQuantity")
    )
    convergence_notional = (
        convergence * perp_quantity
        if convergence is not None and perp_quantity is not None
        else None
    )

    spot_cash = ZERO
    perp_cash = ZERO
    for book in (open_book, close_book):
        leg = book.get("spot")
        if leg and leg.get("cashFlow") is not None:
            spot_cash += _decimal(leg["cashFlow"]) or ZERO
        leg = book.get("perpetual")
        if leg and leg.get("cashFlow") is not None:
            perp_cash += _decimal(leg["cashFlow"]) or ZERO
    if open_spot is None or close_spot is None:
        missing.append("spotCashFlow")
    if open_perp is None or close_perp is None:
        missing.append("perpetualCashFlow")

    # Whatever Spot inventory the two legs did not buy and sell back is a
    # sub-step remainder. It is valued at the close price so it is not silently
    # dropped, and flagged so it can be written off as dust.
    dust_quantity: Decimal | None = None
    dust_value: Decimal | None = None
    if open_spot and close_spot:
        bought = _decimal(open_spot.get("netQuantity"))
        sold = _decimal(close_spot.get("grossQuantity"))
        close_price = _avg(close_spot)
        if bought is not None and sold is not None:
            dust_quantity = bought - sold
            step = _decimal(open_spot.get("netQuantityStep"))
            if dust_quantity is not None and close_price is not None:
                dust_value = dust_quantity * close_price
            if step is not None and dust_quantity is not None:
                # The buy paid its fee in the base asset, so the leg received
                # `gross - fee` while the close sells the gross quantity. A
                # residual equal to that withheld fee is the fee itself, not a
                # missing fill, so it must not invalidate the whole result.
                withheld = abs(_decimal(open_spot.get("baseFee")) or ZERO)
                if abs(dust_quantity) > step + withheld:
                    missing.append("spotInventoryNotFlat")

    funding_amount = _decimal((close_book.get("funding") or {}).get("amount"))
    if funding_amount is None:
        funding_amount = _decimal((open_book.get("funding") or {}).get("amount"))
    funding_settled = funding_amount is not None
    if not funding_settled:
        missing.append("fundingSettlement")

    # Only quote-currency fees are cash. A base-asset fee already shows up as
    # fewer coins in `netQuantity`, so adding its valuation to profit as well
    # would charge it twice and stop the books from adding up.
    quote_fees = ZERO
    base_fee_quantity = ZERO
    base_fee_value = ZERO
    base_fee_currency: str | None = None
    for book in (open_book, close_book):
        for role in ("spot", "perpetual"):
            leg = book.get(role)
            if not leg:
                continue
            quote_fees += _decimal(leg.get("quoteFee")) or ZERO
            fee_quantity = _decimal(leg.get("baseFee")) or ZERO
            if fee_quantity:
                base_fee_quantity += fee_quantity
                base_fee_currency = base_fee_currency or leg.get("baseCurrency")
                base_fee_value += fee_quantity * (_decimal(leg.get("averagePrice")) or ZERO)

    # Structural gaps (a missing leg, a non-flat inventory) make any profit
    # figure meaningless. A pending funding settlement does not: it is a known
    # adjustment, so the result is reported explicitly excluding it.
    structural = [name for name in missing if name != "fundingSettlement"]
    without_funding = spot_cash + perp_cash
    if dust_value is not None:
        without_funding += dust_value
    realized = without_funding + (funding_amount or ZERO)

    return {
        "openBatchId": open_book["batchId"],
        "closeBatchId": close_book["batchId"],
        "perpetualQuantity": _s(perp_quantity),
        "settlementCurrency": open_book.get("settlementCurrency"),
        "basis": {
            "open": _s(open_basis),
            "close": _s(close_basis),
            "convergence": _s(convergence),
            "convergenceNotional": _s(convergence_notional),
            "definition": (
                "basis = spot price - perpetual price; "
                "convergence = open basis - close basis; "
                "price result = -convergence x quantity"
            ),
        },
        "result": {
            "spotLeg": _s(spot_cash),
            "perpetualLeg": _s(perp_cash),
            "tradingFees": _s(quote_fees),
            "feesInBaseAsset": (
                {
                    "quantity": _s(base_fee_quantity),
                    "currency": base_fee_currency,
                    "estimatedValue": _s(base_fee_value),
                    "note": "已体现在净持币数量上，不重复计入盈亏",
                }
                if base_fee_quantity
                else None
            ),
            "funding": _s(funding_amount),
            "dustQuantity": _s(dust_quantity),
            "dustValue": _s(dust_value),
            "realized": _s(realized) if not structural else None,
            "realizedExcludingFunding": _s(without_funding) if not structural else None,
            "pnlBasis": (
                "structural_gap"
                if structural
                else "complete"
                if funding_settled
                else "excludes_funding"
            ),
        },
        "fundingSource": (close_book.get("funding") or open_book.get("funding") or {}).get("source"),
        "missing": missing,
        "complete": not structural and funding_settled,
        "ledger": _ledger_rows(open_book, close_book),
    }


def record_accounting(
    db: Any, batch_id: str, related_batch_id: str | None
) -> dict[str, Any] | None:
    """Everything the execution-record detail needs, for one record."""

    book = batch_book(db, batch_id)
    if book is None:
        return None
    block: dict[str, Any] = {
        **book,
        "ledger": _ledger_rows(book, None),
        "roundTrip": None,
    }
    if related_batch_id and related_batch_id != batch_id:
        other = batch_book(db, related_batch_id)
        if other is not None:
            open_book, close_book = (
                (book, other) if book["action"] == "open" else (other, book)
            )
            block["roundTrip"] = round_trip(open_book, close_book)
    return block


def realized_for_batch(db: Any, batch_id: str, related_batch_id: str | None) -> dict[str, Any]:
    """The two record-level columns: funds settled and realised result."""

    block = record_accounting(db, batch_id, related_batch_id)
    if block is None:
        return {"realizedPnl": None, "fundingFees": None, "accountingComplete": False}
    funding = block.get("funding") or {}
    trip = block.get("roundTrip") or {}
    result = trip.get("result") or {}
    return {
        # A pending funding settlement is a known adjustment, not a structural
        # gap, so the result is still reported and labelled by `pnlBasis`.
        "realizedPnl": result.get("realized") or result.get("realizedExcludingFunding"),
        "pnlBasis": result.get("pnlBasis"),
        "fundingFees": funding.get("amount"),
        "accountingComplete": bool(trip.get("complete")) if trip else False,
    }


def batch_ids_for_instructions(instruction_ids: list[str]) -> dict[str, str]:
    """Map instruction id -> batch id, used when a caller only has the former."""

    ids = [value for value in instruction_ids if value]
    if not ids:
        return {}
    placeholders = ",".join("?" for _ in ids)
    with connection() as db:
        return {
            str(row["strategy_instruction_id"]): str(row["id"])
            for row in db.execute(
                "SELECT id, strategy_instruction_id FROM execution_batches "
                f"WHERE strategy_instruction_id IN ({placeholders})",
                ids,
            )
            if row["strategy_instruction_id"]
        }
