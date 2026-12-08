from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import httpx
from fastapi import HTTPException

from app import execution_risk_repository as risk_repository
from app import runtime_transport
from app.config import get_settings
from app.database import connection
from app.execution_batches import (
    _claim_batch_execution_resources,
    _find_blocking_batch_for_resources,
    complete_funding_reconciliation,
    get_execution_batch,
    update_batch_status,
    update_leg_status,
)
from app.execution_risk import (
    assert_execution_allowed,
    complete_batch_risk,
    initialize_batch_risk,
    record_filled_leg,
)
from app.execution_schemas import ExecutionBatchResponse
from app.order_execution_intents import register_order_execution_intent
from app.schemas import CreateTradeCommandRequest
from app.strategies.domain import (
    ExecutionPlan,
    ExecutionPlanLeg,
    ExecutionPolicy,
    StrategyInstructionAction,
    StrategyInstructionStatus,
)
from app.strategy_financial_readmodel import canonical_fills
from app.trade_commands import create_trade_command
from app.trading import get_order_row, synchronize_order_with_authoritative_facts
from app.venue_identity_repository import canonical_operational_rows, load_order_identities

PERPETUAL_ROLE = "perpetual_leg"
SPOT_ROLE = "spot_leg"
LOGGER = logging.getLogger(__name__)
ACTIVE_ATTEMPT_STATUSES = {
    "declared",
    "acknowledged",
    "accepted",
    "partially_filled",
    "cancel_pending",
}
TERMINAL_ATTEMPT_STATUSES = {"filled", "canceled", "rejected", "result_unknown"}
PHASE_2_CAPABILITY_MESSAGE = (
    "Funding controlled-live execution requires Phase 2 post-only "
    "chase and authoritative incremental release"
)
FUNDING_RUNTIME_REQUIRED_CAPABILITIES = frozenset(
    {
        "post_only_single_attempt_submit",
        "order_query",
        "fill_query",
        "position_query",
        "account_risk_query",
        "cancel_order_gated",
    }
)


@dataclass(frozen=True, slots=True)
class FundingReleaseRow:
    child_id: str
    cumulative_perpetual_fill: Decimal
    release_quantity: Decimal
    cumulative_spot_quantity: Decimal
    status: str
    trade_command_id: str | None
    order_id: str | None
    failure_reason: str | None


@dataclass(frozen=True, slots=True)
class FundingAttemptRow:
    attempt_id: str
    attempt_number: int
    idempotency_key: str
    limit_price: Decimal
    requested_quantity: Decimal
    trade_command_id: str | None
    order_id: str | None
    status: str
    cancel_requested_at: str | None
    cancel_terminal_at: str | None
    failure_reason: str | None
    created_at: str


def execute_funding_instruction(
    instruction_id: str,
    *,
    instruction_row,
    plan: ExecutionPlan,
) -> ExecutionBatchResponse:
    strategy_instance_id = str(instruction_row["strategy_instance_id"])
    trading_mode = _strategy_trading_mode(strategy_instance_id)
    perpetual_leg = _leg(plan, PERPETUAL_ROLE)
    spot_leg = _leg(plan, SPOT_ROLE)
    is_chase = perpetual_leg.execution_policy == ExecutionPolicy.POST_ONLY_CHASE
    batch_id = str(instruction_row["execution_batch_id"])
    batch_status = _batch_status(batch_id)
    instruction_status = str(instruction_row["status"])

    if batch_status in {"failed", "manual_intervention", "completed"}:
        return get_execution_batch(batch_id)
    if (
        batch_status == "hedged"
        or instruction_status == StrategyInstructionStatus.RECONCILING.value
    ):
        return _complete_reconciliation(instruction_id, batch_id, perpetual_leg, spot_leg)

    if trading_mode != "simulation":
        readiness = get_funding_controlled_live_readiness(
            strategy_instance_id=strategy_instance_id,
            account_id=perpetual_leg.account_id,
        )
        if not readiness["ready"]:
            raise HTTPException(status_code=423, detail=PHASE_2_CAPABILITY_MESSAGE)
        if _latest_attempt_number(batch_id) is None:
            from app.strategies.funding_entry_guard import assert_funding_entry_spread
            from app.strategies.plan_service import validate_funding_plan_markets

            validate_funding_plan_markets(plan)
            if plan.action == StrategyInstructionAction.OPEN:
                # Capability and market rules were already checked. This asks the
                # economic question: does the basis still point at this position?
                # It runs once, before the batch is claimed, and never rewrites it.
                assert_funding_entry_spread(plan)

    _claim_funding_batch(
        instruction_id=instruction_id,
        batch_id=batch_id,
        strategy_instance_id=strategy_instance_id,
        account_ids=[perpetual_leg.account_id, spot_leg.account_id],
        legs=[perpetual_leg, spot_leg],
    )
    _set_instruction_status(instruction_id, StrategyInstructionStatus.EXECUTING)
    try:
        active_attempt = _active_attempt(batch_id)
        latest_attempt = _latest_attempt(batch_id)
        if (
            active_attempt is None
            and latest_attempt is not None
            and latest_attempt.status == "result_unknown"
        ):
            return _manual_intervention(
                instruction_id,
                batch_id,
                "Funding perpetual order result is unknown",
            )
        if active_attempt is None and latest_attempt is not None and not is_chase:
            active_attempt = latest_attempt
        created_attempt = False
        if active_attempt is None:
            next_number = (_latest_attempt_number(batch_id) or 0) + 1
            if _ttl_expired(batch_id, perpetual_leg):
                return _bounded_stop(
                    instruction_id,
                    batch_id,
                    "Funding perpetual chase TTL expired before the next attempt",
                )
            if next_number > perpetual_leg.max_mutations + 1:
                return _bounded_stop(
                    instruction_id,
                    batch_id,
                    "Funding perpetual chase maxMutations exhausted",
                )
            created_attempt = _create_attempt(
                batch_id=batch_id,
                strategy_instance_id=strategy_instance_id,
                request_idempotency_key=str(instruction_row["idempotency_key"]),
                leg=perpetual_leg,
                attempt_number=next_number,
            )
            active_attempt = _active_attempt(batch_id)
            if active_attempt is None:
                latest_attempt = _latest_attempt(batch_id)
                if latest_attempt is not None and latest_attempt.status == "result_unknown":
                    return _manual_intervention(
                        instruction_id,
                        batch_id,
                        "Funding perpetual order result is unknown",
                    )
                if (
                    latest_attempt is not None
                    and latest_attempt.status in TERMINAL_ATTEMPT_STATUSES
                ):
                    active_attempt = latest_attempt

        assert active_attempt is not None
        synced = _synchronize_attempt_from_authority(active_attempt)
        total_cumulative_fill = _latest_perpetual_cumulative_fill(batch_id)

        if synced.status == "result_unknown":
            return _manual_intervention(
                instruction_id,
                batch_id,
                "Funding perpetual order result is unknown",
            )

        if (
            perpetual_leg.execution_policy == ExecutionPolicy.FOK
            and total_cumulative_fill > 0
            and (
                synced.status != "filled" or total_cumulative_fill != perpetual_leg.maximum_quantity
            )
        ):
            return _manual_intervention(
                instruction_id, batch_id, "FOK 永续成交数量异常，现货对冲已暂停，请核对成交"
            )

        if synced.order_id is not None:
            _update_batch_leg_order(
                batch_id=batch_id,
                role=PERPETUAL_ROLE,
                order_id=synced.order_id,
                status=synced.status,
                price=synced.limit_price,
            )

        if (
            is_chase
            and synced.status in {"declared", "acknowledged", "accepted", "partially_filled"}
            and synced.attempt_number >= perpetual_leg.max_mutations + 1
            and _quote_move_requires_new_attempt(synced, perpetual_leg)
        ):
            return _bounded_stop(
                instruction_id,
                batch_id,
                "Funding perpetual chase maxMutations exhausted",
            )

        if _has_release_side_effect_failure(batch_id):
            first = next(
                row for row in _release_rows(batch_id) if row.status in {"failed", "result_unknown"}
            )
            return _manual_intervention(
                instruction_id,
                batch_id,
                first.failure_reason or "Funding Spot release requires manual intervention",
            )

        risk_reason = _incremental_risk_breach(batch_id, total_cumulative_fill, synced)
        if risk_reason:
            if synced.status in {"acknowledged", "accepted", "partially_filled"}:
                _request_cancel(synced)
                _mark_attempt_cancel_pending(synced.attempt_id)
                synced = _synchronize_attempt_from_authority(synced)
            _manual_intervention(instruction_id, batch_id, risk_reason)
            return get_execution_batch(batch_id)

        release = _claim_spot_release(
            batch_id=batch_id,
            perpetual_leg=perpetual_leg,
            spot_leg=spot_leg,
            cumulative_perpetual_fill=total_cumulative_fill,
        )
        if release is not None and release.status == "claimed":
            _submit_spot_release(
                instruction_id=instruction_id,
                batch_id=batch_id,
                strategy_instance_id=strategy_instance_id,
                request_idempotency_key=str(instruction_row["idempotency_key"]),
                spot_leg=spot_leg,
                child_id=release.child_id,
                quantity=release.release_quantity,
            )

        if synced.status == "filled":
            return _refresh_batch_after_release(instruction_id, batch_id, perpetual_leg, spot_leg)

        if synced.status in {"canceled", "rejected"}:
            if not is_chase:
                if total_cumulative_fill == 0 and not _release_rows(batch_id):
                    return _finish_confirmed_zero_fill(instruction_id, batch_id)
                return _manual_intervention(
                    instruction_id, batch_id, "永续委托部分成交，已按成交量对冲，请核对剩余数量"
                )
            if _ttl_expired(batch_id, perpetual_leg):
                return _bounded_stop(
                    instruction_id,
                    batch_id,
                    "Funding perpetual chase TTL expired after terminal cancel",
                )
            next_number = synced.attempt_number + 1
            if next_number > perpetual_leg.max_mutations + 1:
                return _bounded_stop(
                    instruction_id,
                    batch_id,
                    "Funding perpetual chase maxMutations exhausted",
                )
            created_attempt = _create_attempt(
                batch_id=batch_id,
                strategy_instance_id=strategy_instance_id,
                request_idempotency_key=str(instruction_row["idempotency_key"]),
                leg=perpetual_leg,
                attempt_number=next_number,
            )
            update_batch_status(batch_id, "executing")
            return get_execution_batch(batch_id)

        if not is_chase:
            if _ttl_expired(batch_id, perpetual_leg):
                return _manual_intervention(
                    instruction_id, batch_id, "永续委托结果尚未确认，请核对原订单；不会重复下单"
                )
            return _refresh_batch_after_release(instruction_id, batch_id, perpetual_leg, spot_leg)

        if created_attempt:
            update_batch_status(batch_id, "executing")
            return _refresh_batch_after_release(instruction_id, batch_id, perpetual_leg, spot_leg)

        if _check_due(synced, perpetual_leg):
            if synced.cancel_requested_at is None:
                _request_cancel(synced)
                _mark_attempt_cancel_pending(synced.attempt_id)
            return get_execution_batch(batch_id)

        update_batch_status(batch_id, "executing")
        return _refresh_batch_after_release(instruction_id, batch_id, perpetual_leg, spot_leg)
    except HTTPException as exc:
        return _failed_without_side_effects(instruction_id, batch_id, str(exc.detail))


def _claim_funding_batch(
    *,
    instruction_id: str,
    batch_id: str,
    strategy_instance_id: str,
    account_ids: list[str],
    legs: list[ExecutionPlanLeg],
) -> None:
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT strategy_instruction_id, strategy_instance_id, status
            FROM execution_batches
            WHERE id = ?
            """,
            (batch_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=409, detail="Funding execution batch is unavailable")
        if str(row["strategy_instruction_id"]) != instruction_id:
            raise HTTPException(
                status_code=409,
                detail="Funding instruction batch relation is invalid",
            )
        if str(row["strategy_instance_id"]) != strategy_instance_id:
            raise HTTPException(
                status_code=409,
                detail="Funding execution batch strategy is invalid",
            )
        blocking = _find_blocking_batch_for_resources(
            db,
            [(leg.account_id, leg.external_symbol) for leg in legs],
        )
        if blocking is not None and str(blocking["id"]) != batch_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Active execution batch blocks new strategy instruction: "
                    f"{blocking['id']} ({blocking['status']})"
                ),
            )
        _claim_batch_execution_resources(
            db,
            batch_id=batch_id,
            strategy_instance_id=strategy_instance_id,
            legs=[
                SimpleNamespace(
                    role=leg.role,
                    account_id=leg.account_id,
                    instrument_id=leg.instrument_id,
                    symbol=leg.external_symbol,
                    side=leg.side,
                    price=leg.limit_price,
                    quantity=leg.maximum_quantity,
                )
                for leg in legs
            ],
            default_account_id=legs[0].account_id,
        )
        if str(row["status"]) == "pending":
            claimed = db.execute(
                """
                UPDATE execution_batches
                SET status = 'executing', updated_at = ?
                WHERE id = ? AND status = 'pending'
                """,
                (_utc_now(), batch_id),
            )
            if claimed.rowcount != 1:
                raise HTTPException(status_code=409, detail="Funding batch claim lost")
    assert_execution_allowed(strategy_instance_id, list(dict.fromkeys(account_ids)))
    initialize_batch_risk(batch_id, strategy_instance_id)


def _refresh_batch_after_release(
    instruction_id: str,
    batch_id: str,
    perpetual_leg: ExecutionPlanLeg,
    spot_leg: ExecutionPlanLeg,
) -> ExecutionBatchResponse:
    cumulative_fill = _latest_perpetual_cumulative_fill(batch_id)
    cumulative_spot = _filled_cumulative_spot(batch_id)
    if _has_release_side_effect_failure(batch_id):
        return _manual_intervention(
            instruction_id,
            batch_id,
            "Funding Spot release requires manual intervention",
        )
    if cumulative_fill == perpetual_leg.maximum_quantity and cumulative_spot == (
        spot_leg.release_cap or Decimal("0")
    ):
        update_batch_status(batch_id, "hedged")
        complete_batch_risk(batch_id)
        _set_instruction_status(instruction_id, StrategyInstructionStatus.RECONCILING)
        return get_execution_batch(batch_id)
    if cumulative_fill <= 0 and cumulative_spot <= 0:
        update_batch_status(batch_id, "executing")
        update_leg_status(batch_id, SPOT_ROLE, "pending")
        return get_execution_batch(batch_id)
    update_batch_status(batch_id, "partially_executed")
    update_leg_status(batch_id, SPOT_ROLE, "filled" if cumulative_spot > 0 else "pending")
    return get_execution_batch(batch_id)


def _create_attempt(
    *,
    batch_id: str,
    strategy_instance_id: str,
    request_idempotency_key: str,
    leg: ExecutionPlanLeg,
    attempt_number: int,
) -> bool:
    requested_quantity = _remaining_perpetual_quantity(batch_id, leg)
    if requested_quantity <= 0:
        return False
    if requested_quantity < leg.minimum_quantity:
        return False
    quote = _authoritative_quote(account_id=leg.account_id, symbol=leg.external_symbol)
    limit_price = leg.limit_price or _aligned_limit_price(leg, bid=quote["bid"], ask=quote["ask"])
    latest_attempt = _latest_attempt(batch_id)
    if (
        latest_attempt is not None
        and latest_attempt.status in {"canceled", "rejected"}
        and limit_price == latest_attempt.limit_price
    ):
        return False
    attempt_id = str(uuid4())
    idempotency_key = _attempt_idempotency_key(
        request_idempotency_key=request_idempotency_key,
        attempt_number=attempt_number,
    )
    with connection() as db:
        db.execute(
            """
            INSERT OR IGNORE INTO funding_perpetual_attempts (
                id, batch_id, attempt_number, idempotency_key, limit_price, requested_quantity,
                trade_command_id, order_id, status, cancel_requested_at,
                cancel_terminal_at, failure_reason, created_at, updated_at,
                quote_bid, quote_ask, quote_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, 'declared', NULL, NULL, NULL, ?, ?, ?, ?, ?)
            """,
            (
                attempt_id,
                batch_id,
                attempt_number,
                idempotency_key,
                _decimal_text(limit_price),
                _decimal_text(requested_quantity),
                _utc_now(),
                _utc_now(),
                _decimal_text(quote["bid"]),
                _decimal_text(quote["ask"]),
                _utc_now(),
            ),
        )
        row = db.execute(
            """
            SELECT id, trade_command_id, order_id, status
            FROM funding_perpetual_attempts
            WHERE batch_id = ? AND attempt_number = ?
            """,
            (batch_id, attempt_number),
        ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=409,
            detail="Funding perpetual attempt claim is unavailable",
        )
    if row["order_id"] is not None or row["status"] != "declared":
        return False
    _assert_attempt_within_maximum(
        batch_id=batch_id,
        requested_quantity=requested_quantity,
        maximum_quantity=leg.maximum_quantity,
    )
    register_order_execution_intent(
        idempotency_key,
        reduce_only=leg.reduce_only,
        execution_policy=(
            "post_only_single_attempt"
            if leg.execution_policy == ExecutionPolicy.POST_ONLY_CHASE
            else "fok"
            if leg.execution_policy == ExecutionPolicy.FOK
            else "default"
        ),
    )
    try:
        command = create_trade_command(
            CreateTradeCommandRequest(
                idempotencyKey=idempotency_key,
                strategyInstanceId=strategy_instance_id,
                accountId=leg.account_id,
                instrumentId=leg.instrument_id,
                symbol=leg.external_symbol,
                side=leg.side,
                orderType="market" if leg.execution_policy == ExecutionPolicy.MARKET else "limit",
                quantity=requested_quantity,
                price=None if leg.execution_policy == ExecutionPolicy.MARKET else limit_price,
            )
        )
        with connection() as db:
            db.execute(
                """
                UPDATE funding_perpetual_attempts
                SET trade_command_id = ?, order_id = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    command.trade_command_id,
                    command.platform_order_id,
                    command.status,
                    _utc_now(),
                    str(row["id"]),
                ),
            )
        _update_batch_leg_order(
            batch_id=batch_id,
            role=PERPETUAL_ROLE,
            order_id=command.platform_order_id,
            status=command.status,
            price=limit_price,
        )
        return True
    except HTTPException as exc:
        unknown_order_id = _result_unknown_order_for_idempotency_key(idempotency_key)
        if unknown_order_id is None:
            raise
        with connection() as db:
            db.execute(
                """
                UPDATE funding_perpetual_attempts
                SET order_id = ?, status = 'result_unknown', failure_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (unknown_order_id, str(exc.detail), _utc_now(), str(row["id"])),
            )
        _update_batch_leg_order(
            batch_id=batch_id,
            role=PERPETUAL_ROLE,
            order_id=unknown_order_id,
            status="result_unknown",
            price=limit_price,
        )
        return True


def _synchronize_attempt_from_authority(attempt: FundingAttemptRow) -> FundingAttemptRow:
    if attempt.order_id is None:
        return attempt
    external_order = _runtime_get(
        f"/venue/orders/by-platform/{attempt.order_id}",
        allow_not_found=True,
    )
    if external_order is None:
        return attempt
    external_fills = _runtime_get("/venue/fills", params={"platformOrderId": attempt.order_id})
    if not isinstance(external_order, dict) or not isinstance(external_fills, list):
        raise HTTPException(
            status_code=502,
            detail="Funding runtime authority response is malformed",
        )
    synchronize_order_with_authoritative_facts(
        str(attempt.order_id),
        external_order=dict(external_order),
        external_fills=[dict(item) for item in external_fills if isinstance(item, dict)],
    )
    local = get_order_row(str(attempt.order_id))
    normalized = _attempt_status_from_order_status(str(local["status"]))
    cancel_terminal_at = (
        _utc_now() if normalized in {"canceled", "rejected"} else attempt.cancel_terminal_at
    )
    with connection() as db:
        db.execute(
            """
            UPDATE funding_perpetual_attempts
            SET status = ?, cancel_terminal_at = COALESCE(?, cancel_terminal_at), updated_at = ?
            WHERE id = ?
            """,
            (normalized, cancel_terminal_at, _utc_now(), attempt.attempt_id),
        )
        row = db.execute(
            """
            SELECT *
            FROM funding_perpetual_attempts
            WHERE id = ?
            """,
            (attempt.attempt_id,),
        ).fetchone()
    assert row is not None
    return _attempt_from_row(row)


def _request_cancel(attempt: FundingAttemptRow) -> None:
    if attempt.order_id is None:
        return
    external_order = _runtime_get(f"/venue/orders/by-platform/{attempt.order_id}")
    if not isinstance(external_order, dict):
        raise HTTPException(status_code=502, detail="Funding cancel authority is malformed")
    external_order_id = external_order.get("externalOrderId")
    if not external_order_id:
        raise HTTPException(
            status_code=409,
            detail="Funding external order identity is unavailable",
        )
    _runtime_post(
        f"/venue/orders/{external_order_id}/cancel",
        {
            "idempotencyKey": f"{attempt.idempotency_key}:cancel",
            "reason": "funding post-only chase",
        },
    )


def _mark_attempt_cancel_pending(attempt_id: str) -> None:
    with connection() as db:
        db.execute(
            """
            UPDATE funding_perpetual_attempts
            SET status = 'cancel_pending',
                cancel_requested_at = COALESCE(cancel_requested_at, ?),
                updated_at = ?
            WHERE id = ?
            """,
            (_utc_now(), _utc_now(), attempt_id),
        )


@dataclass(frozen=True, slots=True)
class ReleaseClaim:
    status: str
    child_id: str
    release_quantity: Decimal


def _claim_spot_release(
    *,
    batch_id: str,
    perpetual_leg: ExecutionPlanLeg,
    spot_leg: ExecutionPlanLeg,
    cumulative_perpetual_fill: Decimal,
) -> ReleaseClaim | None:
    if cumulative_perpetual_fill > perpetual_leg.maximum_quantity:
        raise HTTPException(
            status_code=502,
            detail="Perpetual cumulative fill exceeds maximumQuantity",
        )
    allowed_cumulative_spot = _allowed_cumulative_spot(
        perpetual_cumulative_fill=cumulative_perpetual_fill,
        perpetual_maximum_quantity=perpetual_leg.maximum_quantity,
        spot_leg=spot_leg,
    )
    child_id = f"{batch_id}:spot:{_decimal_key(allowed_cumulative_spot)}"
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        authoritative_fill = _sum_decimal_rows(
            db.execute(
                """
                SELECT quantity FROM fills
                WHERE order_id IN (
                    SELECT order_id FROM funding_perpetual_attempts WHERE batch_id = ?
                )
                """,
                (batch_id,),
            ).fetchall(),
            key="quantity",
        )
        if authoritative_fill > perpetual_leg.maximum_quantity:
            raise HTTPException(
                status_code=502,
                detail="Perpetual cumulative fill exceeds maximumQuantity",
            )
        existing = db.execute(
            """
            SELECT child_id, release_quantity, status, trade_command_id
            FROM funding_spot_release_commands
            WHERE child_id = ?
            """,
            (child_id,),
        ).fetchone()
        if existing is not None:
            return ReleaseClaim(
                status=(
                    "claimed"
                    if existing["status"] == "declared" and existing["trade_command_id"] is None
                    else "existing"
                ),
                child_id=str(existing["child_id"]),
                release_quantity=Decimal(str(existing["release_quantity"])),
            )
        already_declared = _sum_decimal_rows(
            db.execute(
                """
                SELECT release_quantity FROM funding_spot_release_commands
                WHERE batch_id = ?
                """,
                (batch_id,),
            ).fetchall(),
            key="release_quantity",
        )
        delta = allowed_cumulative_spot - already_declared
        if delta <= 0:
            return None
        if spot_leg.release_cap is not None and already_declared + delta > spot_leg.release_cap:
            raise HTTPException(status_code=502, detail="Funding Spot release exceeds releaseCap")
        db.execute(
            """
            INSERT OR IGNORE INTO funding_spot_release_commands (
                child_id, batch_id, cumulative_perpetual_fill, release_quantity,
                cumulative_spot_quantity, trade_command_id, order_id, status,
                failure_reason, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, NULL, 'declared', NULL, ?, ?)
            """,
            (
                child_id,
                batch_id,
                _decimal_text(authoritative_fill),
                _decimal_text(delta),
                _decimal_text(allowed_cumulative_spot),
                _utc_now(),
                _utc_now(),
            ),
        )
        claimed = db.execute(
            """
            SELECT child_id, release_quantity, trade_command_id
            FROM funding_spot_release_commands
            WHERE child_id = ?
            """,
            (child_id,),
        ).fetchone()
    if claimed is None:
        return None
    return ReleaseClaim(
        status="claimed" if claimed["trade_command_id"] is None else "existing",
        child_id=str(claimed["child_id"]),
        release_quantity=Decimal(str(claimed["release_quantity"])),
    )


def _submit_spot_release(
    *,
    instruction_id: str,
    batch_id: str,
    strategy_instance_id: str,
    request_idempotency_key: str,
    spot_leg: ExecutionPlanLeg,
    child_id: str,
    quantity: Decimal,
) -> None:
    idempotency_key = _spot_child_idempotency_key(
        request_idempotency_key=request_idempotency_key,
        child_id=child_id,
    )
    with connection() as db:
        existing = db.execute(
            """
            SELECT trade_command_id, order_id, status
            FROM funding_spot_release_commands
            WHERE child_id = ?
            """,
            (child_id,),
        ).fetchone()
        if existing is not None and existing["trade_command_id"] is not None:
            return
    register_order_execution_intent(idempotency_key, reduce_only=False)
    try:
        command = create_trade_command(
            CreateTradeCommandRequest(
                idempotencyKey=idempotency_key,
                strategyInstanceId=strategy_instance_id,
                accountId=spot_leg.account_id,
                instrumentId=spot_leg.instrument_id,
                symbol=spot_leg.external_symbol,
                side=spot_leg.side,
                orderType="market",
                quantity=quantity,
            )
        )
    except HTTPException as exc:
        unknown_order_id = _result_unknown_order_for_idempotency_key(idempotency_key)
        if unknown_order_id is not None:
            _mark_release_status(
                child_id,
                "result_unknown",
                order_id=unknown_order_id,
                failure_reason=str(exc.detail),
            )
            update_leg_status(batch_id, SPOT_ROLE, "result_unknown", order_id=unknown_order_id)
            return
        _mark_release_status(child_id, "failed", failure_reason=str(exc.detail))
        if not _has_any_external_side_effect(batch_id):
            raise
        return

    release_status = "filled" if command.status == "filled" else command.status
    if release_status not in {"filled", "result_unknown"}:
        release_status = "failed"
    _mark_release_status(
        child_id,
        release_status,
        trade_command_id=command.trade_command_id,
        order_id=command.platform_order_id,
        failure_reason=(
            None
            if release_status == "filled"
            else f"Funding Spot release stopped with status {command.status}"
        ),
    )
    update_leg_status(batch_id, SPOT_ROLE, command.status, order_id=command.platform_order_id)
    if release_status == "result_unknown":
        _manual_intervention(
            instruction_id,
            batch_id,
            "Funding Spot release result is unknown",
        )


def _hedge_confirmed_fills_before_stop(*, instruction_id: str, batch_id: str) -> Decimal:
    """Buy the Spot hedge for fills that already happened, before stopping.

    A venue cancel, an expired TTL or a risk stop used to abandon the fills it
    had already produced: the perpetual short stayed open while no Spot was
    bought, so a bounded execution failure became a naked directional position.
    Covering a fill that definitely happened reduces risk; it is not a new
    position. Returns the quantity handed to the Spot leg (0 when nothing was
    owed), and never raises - the caller is already on the failure path.

    FOK is excluded on purpose: a partial FOK fill means the venue broke an
    all-or-nothing deal, and that breach must stay visible instead of being
    papered over with a hedge.
    """

    cumulative = _latest_perpetual_cumulative_fill(batch_id)
    if cumulative <= 0 or _has_release_side_effect_failure(batch_id):
        return Decimal("0")
    with connection() as db:
        row = db.execute(
            "SELECT idempotency_key, strategy_instance_id, execution_plan_json "
            "FROM strategy_runs WHERE id = ?",
            (instruction_id,),
        ).fetchone()
        if row is None or not row["execution_plan_json"]:
            return Decimal("0")
        declared = _sum_decimal_rows(
            db.execute(
                "SELECT release_quantity FROM funding_spot_release_commands WHERE batch_id = ?",
                (batch_id,),
            ).fetchall(),
            key="release_quantity",
        )
    try:
        plan = ExecutionPlan.model_validate_json(row["execution_plan_json"])
        legs = {leg.role: leg for leg in plan.legs}
        perpetual_leg, spot_leg = legs[PERPETUAL_ROLE], legs[SPOT_ROLE]
        if (
            perpetual_leg.execution_policy == ExecutionPolicy.FOK
            and cumulative < perpetual_leg.maximum_quantity
        ):
            # A partial FOK fill is a venue breach, not a bounded residual: FOK is
            # all-or-nothing by contract, so anything short of the maximum means
            # the venue broke the deal. Buying Spot here would turn a reported
            # breach into a normal-looking hedged batch and hide the evidence, so
            # the hedge stays un-released and the operator decides.
            LOGGER.warning(
                "Funding FOK partial fill %s of %s on batch %s: hedge left unreleased",
                cumulative,
                perpetual_leg.maximum_quantity,
                batch_id,
            )
            return Decimal("0")
        allowed = _allowed_cumulative_spot(
            perpetual_cumulative_fill=cumulative,
            perpetual_maximum_quantity=perpetual_leg.maximum_quantity,
            spot_leg=spot_leg,
        )
        if allowed - declared <= 0:
            return Decimal("0")
        claim = _claim_spot_release(
            batch_id=batch_id,
            perpetual_leg=perpetual_leg,
            spot_leg=spot_leg,
            cumulative_perpetual_fill=cumulative,
        )
        if claim is None or claim.status != "claimed":
            return Decimal("0")
        _submit_spot_release(
            instruction_id=instruction_id,
            batch_id=batch_id,
            strategy_instance_id=str(row["strategy_instance_id"]),
            request_idempotency_key=str(row["idempotency_key"]),
            spot_leg=spot_leg,
            child_id=claim.child_id,
            quantity=claim.release_quantity,
        )
    except Exception:  # noqa: BLE001 - the stop reason must survive this attempt
        LOGGER.exception("Funding hedge-before-stop failed for batch %s", batch_id)
        return Decimal("0")
    LOGGER.warning(
        "Funding stop covered %s perpetual fill with a Spot release on batch %s",
        cumulative,
        batch_id,
    )
    return claim.release_quantity


def _manual_intervention(instruction_id: str, batch_id: str, reason: str):
    # Cover the confirmed fills first. Without this, "stopped" also meant
    # "one-legged": the operator inherited an unhedged perpetual position that
    # the strategy itself could still have neutralised.
    covered = _hedge_confirmed_fills_before_stop(instruction_id=instruction_id, batch_id=batch_id)
    if covered > 0:
        reason = f"{reason}（已按已成交数量补现货 {covered} 以对冲）"
    update_batch_status(
        batch_id,
        "manual_intervention",
        failure_reason=reason,
        requires_manual_intervention=True,
    )
    _set_instruction_status(
        instruction_id,
        StrategyInstructionStatus.MANUAL_INTERVENTION,
        failure_reason=reason,
    )
    # Native read failure must not leave an already filled leg labelled risk-clear.
    risk = risk_repository.recheck_batch_risk(batch_id, reason=reason)
    # Automatic reduction is authorized by this batch's frozen policy only.
    # Unknown outcomes stay paused; failed closes keep their original direction.
    if risk is not None and risk.failure_action == "auto_flatten":
        with connection() as db:
            action = db.execute(
                "SELECT action FROM strategy_runs WHERE id=?", (instruction_id,)
            ).fetchone()
        if action is not None and action[0] == "open":
            from app.execution_risk import handle_batch_failure

            risk_repository.cancel_pending_legs(batch_id, reason)
            risk = risk_repository.recheck_batch_risk(batch_id, reason=reason)
            if risk is not None and risk.data_quality_state == "complete":
                handle_batch_failure(batch_id, reason)
    return get_execution_batch(batch_id)


def _failed_without_side_effects(instruction_id: str, batch_id: str, reason: str):
    if _has_any_external_side_effect(batch_id):
        return _manual_intervention(instruction_id, batch_id, reason)
    update_batch_status(batch_id, "failed", failure_reason=reason)
    _set_instruction_status(
        instruction_id,
        StrategyInstructionStatus.FAILED,
        failure_reason=reason,
    )
    return get_execution_batch(batch_id)


def _finish_confirmed_zero_fill(instruction_id: str, batch_id: str) -> ExecutionBatchResponse:
    """Release only an authoritatively terminal, zero-fill single-attempt instruction."""
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        attempts = db.execute(
            "SELECT a.status, o.status AS order_status FROM funding_perpetual_attempts a "
            "LEFT JOIN orders o ON o.id=a.order_id WHERE a.batch_id=?",
            (batch_id,),
        ).fetchall()
        fills = db.execute(
            "SELECT 1 FROM fills WHERE order_id IN "
            "(SELECT order_id FROM funding_perpetual_attempts WHERE batch_id=?) LIMIT 1",
            (batch_id,),
        ).fetchone()
        releases = db.execute(
            "SELECT 1 FROM funding_spot_release_commands WHERE batch_id=? LIMIT 1", (batch_id,)
        ).fetchone()
        if (
            not attempts
            or any(
                row["status"] not in {"canceled", "rejected"}
                or row["order_status"] not in {"canceled", "rejected"}
                for row in attempts
            )
            or fills is not None
            or releases is not None
        ):
            raise HTTPException(409, "委托未成交的结果尚未核实，保留资金预约")
        reason = "永续委托未成交，现货未下单"
        changed = db.execute(
            "UPDATE strategy_runs SET status='failed',failure_reason=?,updated_at=? "
            "WHERE id=? AND execution_batch_id=? AND status='executing'",
            (reason, _utc_now(), instruction_id, batch_id),
        )
        if changed.rowcount != 1:
            raise HTTPException(409, "Funding instruction changed before terminal confirmation")
        db.execute(
            "UPDATE execution_batches SET status='failed',failure_reason=?,updated_at=? WHERE id=?",
            (reason, _utc_now(), batch_id),
        )
        risk_repository.release_claims_for_owner("batch", batch_id, db=db)
        risk_repository.release_reservations_for_owner("batch", batch_id, db=db)
    return get_execution_batch(batch_id)


def _bounded_stop(instruction_id: str, batch_id: str, reason: str) -> ExecutionBatchResponse:
    if _has_any_external_side_effect(batch_id):
        return _manual_intervention(instruction_id, batch_id, reason)
    return _failed_without_side_effects(instruction_id, batch_id, reason)


def _incremental_risk_breach(
    batch_id: str, cumulative_fill: Decimal, attempt: FundingAttemptRow
) -> str | None:
    if cumulative_fill <= 0:
        return None
    from app.execution_exposure import exposure_evidence
    from app.execution_risk import check_leg_deadline, get_batch_risk
    from app.execution_risk_policy import evaluate_residual_exposure
    from app.venue_reconciliation_service import reconcile_order_with_venue

    # Bring native Spot fees into confirmed inventory before evaluating the next
    # release. Missing evidence stops dispatch instead of treating fees as zero.
    for release in _release_rows(batch_id):
        if release.status == "filled" and release.order_id:
            if reconcile_order_with_venue(release.order_id).difference_ids:
                return "Funding Spot fill evidence is not reconciled"
    record_filled_leg(batch_id)
    risk = get_batch_risk(batch_id)
    with connection() as db:
        residual, currency, quality, _ = exposure_evidence(
            db, batch_id, working_order_id=attempt.order_id
        )
    evaluated = evaluate_residual_exposure(residual, currency, quality, risk.max_residual_notional)
    if evaluated.exceeded:
        return evaluated.reason
    # Apply the frozen inter-leg deadline only while there is an unreleased fill.
    if _claimable_spot_delta(batch_id) > 0:
        allowed, reason = check_leg_deadline(batch_id)
        if not allowed:
            return reason
    return None


def _claimable_spot_delta(batch_id: str) -> Decimal:
    with connection() as db:
        row = db.execute(
            "SELECT execution_plan_json FROM strategy_runs WHERE execution_batch_id=?", (batch_id,)
        ).fetchone()
    plan = ExecutionPlan.model_validate_json(row[0])
    legs = {leg.role: leg for leg in plan.legs}
    perp, spot = legs[PERPETUAL_ROLE], legs[SPOT_ROLE]
    target = _allowed_cumulative_spot(
        perpetual_cumulative_fill=_latest_perpetual_cumulative_fill(batch_id),
        perpetual_maximum_quantity=perp.maximum_quantity,
        spot_leg=spot,
    )
    return max(Decimal(0), target - _filled_cumulative_spot(batch_id))


def _strategy_trading_mode(strategy_instance_id: str) -> str:
    with connection() as db:
        row = db.execute(
            "SELECT trading_mode FROM strategy_instances WHERE id = ?",
            (strategy_instance_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Strategy instance is not runnable")
    return str(row["trading_mode"])


def get_funding_controlled_live_readiness(
    *,
    strategy_instance_id: str,
    account_id: str,
) -> dict[str, Any]:
    settings = get_settings()
    checks: dict[str, Any] = {
        "liveTradingEnabled": settings.live_trading_enabled,
        "sharedClaims": True,
        "balanceReservations": True,
    }
    checks["killSwitchClear"] = (
        risk_repository.first_enabled_kill_switch(strategy_instance_id, [account_id]) is None
    )
    adapter: dict[str, Any] | None = None
    try:
        response = runtime_transport.get(f"{settings.runtime_base_url}/gateway/capabilities")
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        payload = None
    if isinstance(payload, dict):
        checks["runtimeLiveWriteEnabled"] = bool(payload.get("liveWriteEnabled"))
        adapters = payload.get("adapters")
        if isinstance(adapters, list):
            for item in adapters:
                if not isinstance(item, dict):
                    continue
                account_ids = item.get("accountIds")
                if isinstance(account_ids, list) and account_id in account_ids:
                    adapter = item
                    break
    if adapter is None:
        checks.update(
            {
                "adapterConfigured": False,
                "adapterOperational": False,
                "runtimeCapabilities": [],
                "hasRequiredRuntimeCapabilities": False,
                "ready": False,
            }
        )
        return checks
    account_statuses = adapter.get("accountStatuses")
    account_status = (
        next(
            (
                item
                for item in account_statuses
                if isinstance(item, dict) and item.get("accountId") == account_id
            ),
            None,
        )
        if isinstance(account_statuses, list)
        else None
    )
    if isinstance(account_statuses, list) and account_statuses and account_status is None:
        checks.update(
            {
                "adapterConfigured": False,
                "adapterOperational": False,
                "runtimeCapabilities": [],
                "hasRequiredRuntimeCapabilities": False,
                "ready": False,
                "blockedReason": "funding_account_readiness_missing",
            }
        )
        return checks
    readiness = account_status or adapter
    runtime_capabilities = {
        str(item) for item in adapter.get("capabilities", []) if isinstance(item, str)
    }
    checks["adapterConfigured"] = bool(readiness.get("configured"))
    checks["adapterOperational"] = bool(readiness.get("operational"))
    checks["adapterWriteEnabled"] = bool(readiness.get("writeEnabled"))
    checks["adapterMissingRequirements"] = readiness.get("missingRequirements", [])
    checks["runtimeCapabilities"] = sorted(runtime_capabilities)
    checks["hasRequiredRuntimeCapabilities"] = FUNDING_RUNTIME_REQUIRED_CAPABILITIES.issubset(
        runtime_capabilities
    )
    checks["ready"] = bool(
        checks["liveTradingEnabled"]
        and checks["killSwitchClear"]
        and checks.get("runtimeLiveWriteEnabled")
        and checks["adapterConfigured"]
        and checks["adapterOperational"]
        and checks["adapterWriteEnabled"]
        and checks["hasRequiredRuntimeCapabilities"]
        and checks["sharedClaims"]
        and checks["balanceReservations"]
    )
    if not checks["liveTradingEnabled"] or not checks.get("runtimeLiveWriteEnabled", False):
        checks["blockedReason"] = "funding_live_write_disabled"
        checks["blockedMessage"] = "资费实盘写入未启用；与 MT5 休市无关"
    elif not checks["killSwitchClear"]:
        checks["blockedReason"] = "kill_switch_active"
        checks["blockedMessage"] = "风控开关已暂停资费交易"
    elif not checks["adapterConfigured"] or not checks["adapterOperational"]:
        checks["blockedReason"] = "funding_adapter_unavailable"
        checks["blockedMessage"] = "Bybit 资费账户连接或适配器不可用"
    return checks


def _leg(plan: ExecutionPlan, role: str) -> ExecutionPlanLeg:
    for leg in plan.legs:
        if leg.role == role:
            return leg
    raise HTTPException(status_code=423, detail=f"Funding plan leg {role} is unavailable")


def _active_attempt(batch_id: str) -> FundingAttemptRow | None:
    with connection() as db:
        row = db.execute(
            """
            SELECT *
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
              AND status IN (
                  'declared',
                  'acknowledged',
                  'accepted',
                  'partially_filled',
                  'cancel_pending'
              )
            ORDER BY attempt_number DESC
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
    return None if row is None else _attempt_from_row(row)


def _latest_attempt_number(batch_id: str) -> int | None:
    with connection() as db:
        row = db.execute(
            (
                "SELECT MAX(attempt_number) AS attempt_number "
                "FROM funding_perpetual_attempts WHERE batch_id = ?"
            ),
            (batch_id,),
        ).fetchone()
    if row is None or row["attempt_number"] is None:
        return None
    return int(row["attempt_number"])


def _latest_attempt(batch_id: str) -> FundingAttemptRow | None:
    with connection() as db:
        row = db.execute(
            """
            SELECT *
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
            ORDER BY attempt_number DESC
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
    return None if row is None else _attempt_from_row(row)


def _attempt_from_row(row) -> FundingAttemptRow:
    return FundingAttemptRow(
        attempt_id=str(row["id"]),
        attempt_number=int(row["attempt_number"]),
        idempotency_key=str(row["idempotency_key"]),
        limit_price=Decimal(str(row["limit_price"])),
        requested_quantity=Decimal(str(row["requested_quantity"] or "0")),
        trade_command_id=row["trade_command_id"],
        order_id=row["order_id"],
        status=str(row["status"]),
        cancel_requested_at=row["cancel_requested_at"],
        cancel_terminal_at=row["cancel_terminal_at"],
        failure_reason=row["failure_reason"],
        created_at=str(row["created_at"]),
    )


def _attempt_status_from_order_status(status: str) -> str:
    return {
        "acknowledged": "acknowledged",
        "accepted": "accepted",
        "partially_filled": "partially_filled",
        "filled": "filled",
        "canceled": "canceled",
        "rejected": "rejected",
        "result_unknown": "result_unknown",
    }.get(status, "result_unknown")


def _remaining_perpetual_quantity(batch_id: str, leg: ExecutionPlanLeg) -> Decimal:
    remaining = leg.maximum_quantity - _latest_perpetual_cumulative_fill(batch_id)
    if remaining <= 0:
        return Decimal("0")
    with localcontext() as context:
        context.prec = 28
        steps = (remaining / leg.quantity_step).to_integral_value(rounding=ROUND_FLOOR)
        quantized = steps * leg.quantity_step
    return max(quantized, Decimal("0"))


def _assert_attempt_within_maximum(
    *,
    batch_id: str,
    requested_quantity: Decimal,
    maximum_quantity: Decimal,
) -> None:
    cumulative_fill = _latest_perpetual_cumulative_fill(batch_id)
    if cumulative_fill + requested_quantity > maximum_quantity:
        raise HTTPException(
            status_code=502,
            detail="Funding perpetual attempt would exceed maximumQuantity",
        )


def _batch_status(batch_id: str) -> str:
    with connection() as db:
        row = db.execute(
            "SELECT status FROM execution_batches WHERE id = ?",
            (batch_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Funding execution batch is unavailable")
    return str(row["status"])


def _complete_reconciliation(
    instruction_id: str,
    batch_id: str,
    perpetual_leg: ExecutionPlanLeg,
    spot_leg: ExecutionPlanLeg,
) -> ExecutionBatchResponse:
    cumulative_fill = _latest_perpetual_cumulative_fill(batch_id)
    cumulative_spot = _filled_cumulative_spot(batch_id)
    expected_spot = spot_leg.release_cap or Decimal("0")
    if _has_release_side_effect_failure(batch_id):
        return _manual_intervention(
            instruction_id,
            batch_id,
            "Funding Spot release requires manual intervention",
        )
    if cumulative_fill != perpetual_leg.maximum_quantity or cumulative_spot != expected_spot:
        return _manual_intervention(
            instruction_id,
            batch_id,
            "Funding reconciliation is incomplete",
        )
    reconciliation_status = _authoritative_reconciliation_status(
        batch_id,
        perpetual_leg,
        spot_leg,
    )
    if reconciliation_status == "unavailable":
        return get_execution_batch(batch_id)
    if reconciliation_status == "mismatch":
        return _manual_intervention(
            instruction_id,
            batch_id,
            "Funding authoritative position evidence mismatches plan",
        )
    complete_batch_risk(batch_id)
    complete_funding_reconciliation(batch_id, instruction_id)
    return get_execution_batch(batch_id)


def _authoritative_reconciliation_status(
    batch_id: str,
    perpetual_leg: ExecutionPlanLeg,
    spot_leg: ExecutionPlanLeg,
) -> str:
    from app.strategies.funding_close_recovery import (
        confirmed_native_rejection,
        unsubmitted_release_rejection,
    )

    attempts = _attempts(batch_id)
    if not attempts or any(attempt.order_id is None for attempt in attempts):
        return "unavailable"
    raw_fills: list[dict[str, Any]] = []
    try:
        for leg, order_ids in (
            (perpetual_leg, [attempt.order_id for attempt in attempts]),
            (
                spot_leg,
                [
                    row.order_id
                    for row in _release_rows(batch_id)
                    if not unsubmitted_release_rejection(batch_id, row)
                ],
            ),
        ):
            if not order_ids or any(order_id is None for order_id in order_ids):
                return "unavailable"
            for order_id in order_ids:
                assert order_id is not None
                if confirmed_native_rejection(order_id):
                    continue
                order = _runtime_get(f"/venue/orders/by-platform/{order_id}")
                fills = _runtime_get("/venue/fills", params={"platformOrderId": order_id})
                if not isinstance(order, dict) or not isinstance(fills, list):
                    return "unavailable"
                if order.get("status") not in {"filled", "canceled", "rejected"}:
                    return "unavailable"
                for record in [order, *fills]:
                    if (
                        not isinstance(record, dict)
                        or record.get("accountId") != leg.account_id
                        or record.get("instrumentId") != leg.instrument_id
                        or record.get("platformOrderId") != order_id
                    ):
                        return "mismatch"
                observed = sum((Decimal(str(fill["quantity"])) for fill in fills), Decimal("0"))
                if observed != Decimal(
                    str(order["filledQuantity"])
                ) or observed != _order_cumulative_fill(str(order_id)):
                    return "mismatch"
                synchronize_order_with_authoritative_facts(
                    order_id, external_order=order, external_fills=fills
                )
                raw_fills.extend(fills)
        positions = _runtime_get("/venue/positions", params={"accountId": perpetual_leg.account_id})
        account_risk = _runtime_get(
            "/venue/account-risk", params={"accountId": perpetual_leg.account_id}
        )
        if (
            not isinstance(positions, list)
            or not isinstance(account_risk, dict)
            or account_risk.get("accountId") != perpetual_leg.account_id
            or account_risk.get("dataQualityState") != "complete"
        ):
            return "unavailable"
        actual: dict[str, Decimal] = {}
        for position in positions:
            if (
                not isinstance(position, dict)
                or position.get("accountId") != perpetual_leg.account_id
            ):
                return "mismatch"
            instrument = str(position["instrumentId"])
            actual[instrument] = actual.get(instrument, Decimal("0")) + Decimal(
                str(position["netQuantity"])
            )
        # Position snapshots describe the account's remaining position, not the
        # current batch's buy/sell delta. Include prior opens and partial closes.
        expected_perp, _, _ = _account_fill_position(perpetual_leg, raw_fills)
        if actual.get(perpetual_leg.instrument_id, Decimal("0")) != expected_perp:
            return "mismatch"
        expected_spot, base_fees, base_currency = _account_fill_position(spot_leg, raw_fills)
        if spot_leg.side == "buy":
            with connection() as db:
                live_account = db.execute(
                    "SELECT environment FROM accounts WHERE id=?", (spot_leg.account_id,)
                ).fetchone()
            if live_account is not None and live_account["environment"] == "live":
                spot_fills = [
                    fill for fill in raw_fills if fill["instrumentId"] == spot_leg.instrument_id
                ]
                if any(fill.get("fee") is None or not fill.get("currency") for fill in spot_fills):
                    return "unavailable"
                # Opening hedge follows actual received inventory, not gross
                # execution quantity. USDT fees never reduce the coin hedge.
                net_spot = sum(
                    (
                        Decimal(str(fill["quantity"]))
                        - (
                            Decimal(str(fill["fee"]))
                            if fill["currency"] == base_currency
                            else Decimal("0")
                        )
                        for fill in spot_fills
                    ),
                    Decimal("0"),
                )
                from app.strategies.adapters.funding_carry import funding_open_quantities

                _, hedged_perp, _ = funding_open_quantities(
                    net_spot,
                    fee_rate=Decimal(0),
                    perpetual_step=perpetual_leg.quantity_step,
                    perpetual_minimum=perpetual_leg.minimum_quantity,
                )
                if hedged_perp != perpetual_leg.maximum_quantity:
                    return "mismatch"
        if spot_leg.instrument_id in actual:
            if actual[spot_leg.instrument_id] != expected_spot:
                return "mismatch"
        else:
            # Bybit spot holdings are wallet coins; the derivatives Position API
            # intentionally has no Spot row. Existing unrelated cash may coexist.
            balances = _runtime_get("/venue/balances", params={"accountId": spot_leg.account_id})
            if not isinstance(balances, list) or base_fees is None:
                return "unavailable"
            cash = Decimal("0")
            for coin in balances:
                if not isinstance(coin, dict) or coin.get("accountId") != spot_leg.account_id:
                    return "mismatch"
                if coin.get("currency") == base_currency:
                    cash = Decimal(str(coin.get("walletBalance") or coin["equity"]))
            if cash < max(Decimal("0"), expected_spot - base_fees):
                return "mismatch"
    except (HTTPException, KeyError, TypeError, ValueError, ArithmeticError):
        return "unavailable"
    return "ready"


def _account_fill_position(
    leg: ExecutionPlanLeg,
    current_fills: list[dict[str, Any]],
) -> tuple[Decimal, Decimal | None, str]:
    with connection() as db:
        rows = db.execute(
            "SELECT f.*, f.id AS fill_id, o.quantity AS requested_quantity "
            "FROM fills f JOIN orders o ON o.id=f.order_id "
            "WHERE f.account_id=? AND f.instrument_id=? ORDER BY f.occurred_at,f.id",
            (leg.account_id, leg.instrument_id),
        ).fetchall()
        base = db.execute(
            "SELECT base_currency FROM instruments WHERE id=?", (leg.instrument_id,)
        ).fetchone()[0]
        events = db.execute(
            "SELECT payload_json FROM venue_account_events WHERE account_id=? "
            "AND instrument_id=? AND event_type='trade_fill'",
            (leg.account_id, leg.instrument_id),
        ).fetchall()
        rows = canonical_operational_rows(rows, load_order_identities(db))
    quantity = sum(
        (
            Decimal(row["quantity"]) * (1 if row["side"] == "buy" else -1)
            for row in canonical_fills(rows)
        ),
        Decimal("0"),
    )
    native = {json.loads(row[0])["externalFillId"]: json.loads(row[0]) for row in events}
    native.update(
        {
            row["externalFillId"]: row
            for row in current_fills
            if row["instrumentId"] == leg.instrument_id
        }
    )
    fees = Decimal("0")
    for fill in native.values():
        fee = Decimal(str(fill.get("fee") or "0"))
        if fee and fill.get("currency") in {None, "UNKNOWN"}:
            return quantity, None, base
        if fill.get("currency") == base:
            fees += fee
    return quantity, fees, base


def _attempts(batch_id: str) -> list[FundingAttemptRow]:
    with connection() as db:
        rows = db.execute(
            """
            SELECT *
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
            ORDER BY attempt_number
            """,
            (batch_id,),
        ).fetchall()
    return [_attempt_from_row(row) for row in rows]


def _order_cumulative_fill(order_id: str) -> Decimal:
    with connection() as db:
        rows = db.execute("SELECT quantity FROM fills WHERE order_id = ?", (order_id,)).fetchall()
    return _sum_decimal_rows(rows, key="quantity")


def _latest_perpetual_cumulative_fill(batch_id: str) -> Decimal:
    with connection() as db:
        rows = db.execute(
            """
            SELECT quantity
            FROM fills
            WHERE order_id IN (
                SELECT order_id FROM funding_perpetual_attempts WHERE batch_id = ?
            )
            """,
            (batch_id,),
        ).fetchall()
    return _sum_decimal_rows(rows, key="quantity")


def _allowed_cumulative_spot(
    *,
    perpetual_cumulative_fill: Decimal,
    perpetual_maximum_quantity: Decimal,
    spot_leg: ExecutionPlanLeg,
) -> Decimal:
    assert spot_leg.release_ratio is not None
    assert spot_leg.release_cap is not None
    with localcontext() as context:
        context.prec = 28
        # Divide last using the frozen quantities. A rounded ratio (e.g. 1/3)
        # must not strand a whole Spot step when the perpetual leg fills fully.
        proportional = perpetual_cumulative_fill * spot_leg.release_cap / perpetual_maximum_quantity
        steps = (proportional / spot_leg.quantity_step).to_integral_value(rounding=ROUND_FLOOR)
        releasable = steps * spot_leg.quantity_step
    return min(releasable, spot_leg.release_cap)


def _release_rows(batch_id: str) -> list[FundingReleaseRow]:
    with connection() as db:
        rows = db.execute(
            """
            SELECT child_id, cumulative_perpetual_fill, release_quantity, cumulative_spot_quantity,
                   status, trade_command_id, order_id, failure_reason
            FROM funding_spot_release_commands
            WHERE batch_id = ?
            ORDER BY created_at, child_id
            """,
            (batch_id,),
        ).fetchall()
    return [
        FundingReleaseRow(
            child_id=str(row["child_id"]),
            cumulative_perpetual_fill=Decimal(str(row["cumulative_perpetual_fill"])),
            release_quantity=Decimal(str(row["release_quantity"])),
            cumulative_spot_quantity=Decimal(str(row["cumulative_spot_quantity"])),
            status=str(row["status"]),
            trade_command_id=row["trade_command_id"],
            order_id=row["order_id"],
            failure_reason=row["failure_reason"],
        )
        for row in rows
    ]


def _filled_cumulative_spot(batch_id: str) -> Decimal:
    with connection() as db:
        rows = db.execute(
            "SELECT f.*, f.id AS fill_id, o.quantity AS requested_quantity "
            "FROM fills f JOIN orders o ON o.id=f.order_id WHERE o.id IN "
            "(SELECT order_id FROM funding_spot_release_commands WHERE batch_id=?) "
            "ORDER BY f.occurred_at,f.id",
            (batch_id,),
        ).fetchall()
    return sum((Decimal(str(row["quantity"])) for row in canonical_fills(rows)), Decimal("0"))


def _mark_release_status(
    child_id: str,
    status: str,
    *,
    trade_command_id: str | None = None,
    order_id: str | None = None,
    failure_reason: str | None = None,
) -> None:
    with connection() as db:
        db.execute(
            """
            UPDATE funding_spot_release_commands
            SET trade_command_id = COALESCE(?, trade_command_id),
                order_id = COALESCE(?, order_id),
                status = ?, failure_reason = ?, updated_at = ?
            WHERE child_id = ?
            """,
            (trade_command_id, order_id, status, failure_reason, _utc_now(), child_id),
        )


def _update_batch_leg_order(
    *,
    batch_id: str,
    role: str,
    order_id: str | None,
    status: str,
    price: Decimal | None = None,
) -> None:
    with connection() as db:
        db.execute(
            """
            UPDATE execution_batch_legs
            SET order_id = COALESCE(?, order_id),
                status = ?,
                price = COALESCE(?, price),
                updated_at = ?
            WHERE batch_id = ? AND role = ?
            """,
            (
                order_id,
                status,
                _decimal_text(price) if price is not None else None,
                _utc_now(),
                batch_id,
                role,
            ),
        )


def _set_instruction_status(
    instruction_id: str,
    status: StrategyInstructionStatus,
    failure_reason: str | None = None,
) -> None:
    with connection() as db:
        db.execute(
            """
            UPDATE strategy_runs
            SET status = ?, failure_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (status.value, failure_reason, _utc_now(), instruction_id),
        )


def _authoritative_quote(*, account_id: str, symbol: str) -> dict[str, Decimal]:
    payload = _runtime_get(f"/venue/quotes/{symbol}", params={"accountId": account_id})
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="Funding runtime quote is malformed")
    try:
        return {
            "bid": Decimal(str(payload["bid"])),
            "ask": Decimal(str(payload["ask"])),
        }
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Funding runtime quote is incomplete") from exc


def _aligned_limit_price(leg: ExecutionPlanLeg, *, bid: Decimal, ask: Decimal) -> Decimal:
    reference = bid if leg.side == "buy" else ask
    rounding = ROUND_FLOOR if leg.side == "buy" else ROUND_CEILING
    with localcontext() as context:
        context.prec = 28
        ticks = (reference / leg.price_tick).to_integral_value(rounding=rounding)
        price = ticks * leg.price_tick
    if price <= 0:
        raise HTTPException(status_code=423, detail="Funding simulation reference price is invalid")
    return price


def _check_due(attempt: FundingAttemptRow, leg: ExecutionPlanLeg) -> bool:
    created = datetime.fromisoformat(attempt.created_at)
    return datetime.now(UTC) >= created + timedelta(seconds=leg.check_interval_seconds)


def _ttl_expired(batch_id: str, leg: ExecutionPlanLeg) -> bool:
    with connection() as db:
        row = db.execute(
            """
            SELECT MIN(created_at) AS created_at
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
            """,
            (batch_id,),
        ).fetchone()
    if row is None or row["created_at"] is None:
        return False
    started = datetime.fromisoformat(str(row["created_at"]))
    return datetime.now(UTC) >= started + timedelta(seconds=leg.ttl_seconds)


def _quote_move_requires_new_attempt(attempt: FundingAttemptRow, leg: ExecutionPlanLeg) -> bool:
    quote = _authoritative_quote(account_id=leg.account_id, symbol=leg.external_symbol)
    return _aligned_limit_price(leg, bid=quote["bid"], ask=quote["ask"]) != attempt.limit_price


def _has_release_side_effect_failure(batch_id: str) -> bool:
    failed = any(row.status in {"failed", "result_unknown"} for row in _release_rows(batch_id))
    if failed:
        from app.strategies.funding_close_recovery import has_completed_close_recovery

        return not has_completed_close_recovery(batch_id)
    return False


def _has_any_external_side_effect(batch_id: str) -> bool:
    with connection() as db:
        attempt = db.execute(
            (
                "SELECT 1 FROM funding_perpetual_attempts "
                "WHERE batch_id = ? AND order_id IS NOT NULL LIMIT 1"
            ),
            (batch_id,),
        ).fetchone()
        release = db.execute(
            """
            SELECT 1 FROM funding_spot_release_commands
            WHERE batch_id = ? AND (order_id IS NOT NULL OR trade_command_id IS NOT NULL)
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
    return attempt is not None or release is not None


def _sum_decimal_rows(rows, *, key: str) -> Decimal:
    return sum((Decimal(str(row[key])) for row in rows), Decimal("0"))


def _attempt_idempotency_key(*, request_idempotency_key: str, attempt_number: int) -> str:
    digest = hashlib.sha256(
        f"{request_idempotency_key}|attempt|{attempt_number}".encode()
    ).hexdigest()
    prefix = request_idempotency_key[:48]
    return f"funding-perp:{prefix}:{attempt_number}:{digest[:16]}"


def _spot_child_idempotency_key(*, request_idempotency_key: str, child_id: str) -> str:
    digest = hashlib.sha256(f"{request_idempotency_key}|{child_id}".encode()).hexdigest()
    prefix = request_idempotency_key[:48]
    return f"funding-spot:{prefix}:{digest[:32]}"


def _decimal_text(value: Decimal) -> str:
    return format(value, "f")


def _decimal_key(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _result_unknown_order_for_idempotency_key(idempotency_key: str) -> str | None:
    with connection() as db:
        row = db.execute(
            """
            SELECT o.id
            FROM trade_commands command
            JOIN orders o ON o.command_id = command.id
            WHERE command.idempotency_key = ? AND o.status = 'result_unknown'
            """,
            (idempotency_key,),
        ).fetchone()
    return str(row["id"]) if row is not None else None


def _runtime_get(
    path: str,
    params: dict[str, str] | None = None,
    *,
    allow_not_found: bool = False,
) -> object | None:
    settings = get_settings()
    try:
        response = runtime_transport.get(f"{settings.runtime_base_url}{path}", params=params)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        if allow_not_found and exc.response.status_code == 404:
            return None
        raise HTTPException(status_code=502, detail=_runtime_error_detail(exc.response)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Funding runtime query is unavailable: {path}",
        ) from exc


def _runtime_post(path: str, payload: dict[str, object]) -> object:
    settings = get_settings()
    try:
        response = runtime_transport.post(f"{settings.runtime_base_url}{path}", json=payload)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=_runtime_error_detail(exc.response)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Funding runtime write is unavailable: {path}",
        ) from exc


def _runtime_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict) and payload.get("detail"):
        return str(payload["detail"])
    text = response.text.strip()
    return text or f"HTTP {response.status_code}"
