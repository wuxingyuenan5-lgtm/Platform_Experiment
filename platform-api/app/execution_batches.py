from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from sqlite3 import Connection, OperationalError
from typing import TypedDict
from uuid import uuid4

import httpx
from fastapi import HTTPException

from app import execution_risk_repository as risk_repository
from app import runtime_transport
from app.config import get_settings
from app.database import connection
from app.execution_risk import (
    assert_execution_allowed,
    check_leg_deadline,
    complete_batch_risk,
    direction_opens_exposure,
    handle_batch_failure,
    initialize_batch_risk,
    record_filled_leg,
)
from app.execution_steps import BLOCKED
from app.execution_steps import FAILED
from app.execution_steps import PASSED
from app.execution_steps import StepRecorder
from app.execution_steps import active_recorder
from app.schemas import (
    BatchLegResponse,
    CreateExecutionBatchRequest,
    CreateTradeCommandRequest,
    ExecutionBatchResponse,
)
from app.security import assert_live_account_execution_allowed
from app.trade_commands import create_trade_command, validate_trade_command_catalog

CROSS_SPREAD_STRATEGY_KEY = "cross_venue_spread"
BYBIT_LEG_ROLE = "bybit_leg"
MT5_LEG_ROLE = "mt5_leg"
logger = logging.getLogger(__name__)
GLOBAL_LEASE_STATUSES = (
    "pending",
    "executing",
    "partially_executed",
    "manual_intervention",
)
UNCERTAIN_EXTERNAL_LEG_STATUSES = (
    "submitting",
    "accepted",
    "processing",
    "acknowledged",
    "result_unknown",
)
LEASE_RELEASED_BATCH_STATUSES = (
    "hedged",
    "completed",
)
# Statuses that end a batch's life. Reaching one freezes the execution record,
# so the record must exist by then even if nobody opens the list page.
RECORDED_TERMINAL_BATCH_STATUSES = (
    "hedged",
    "completed",
    "failed",
    "rejected",
    "manual_intervention",
    "canceled",
)
INSTRUMENT_TYPE_ALIASES = {
    "spot": "crypto_spot",
    "crypto_spot": "crypto_spot",
    "perp": "crypto_perp",
    "crypto_perp": "crypto_perp",
}


class BlockingBatchLeg(TypedDict):
    account_id: str
    symbol: str
    leg_status: str


class BlockingBatch(TypedDict):
    id: str
    status: str
    account_id: str
    legs: list[BlockingBatchLeg]


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def normalize_instrument_type(instrument_type: str) -> str:
    return INSTRUMENT_TYPE_ALIASES.get(instrument_type.strip().lower(), instrument_type.strip())


def find_batch_by_idempotency_key(idempotency_key: str) -> str | None:
    with connection() as db:
        row = db.execute(
            "SELECT id FROM execution_batches WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
    return row["id"] if row is not None else None


def list_execution_batches(
    strategy_instance_id: str | None = None,
) -> list[ExecutionBatchResponse]:
    parameters: tuple[str, ...] = ()
    where_clause = ""
    if strategy_instance_id is not None:
        where_clause = "WHERE strategy_instance_id = ?"
        parameters = (strategy_instance_id,)

    with connection() as db:
        rows = db.execute(
            f"""
            SELECT id
            FROM execution_batches
            {where_clause}
            ORDER BY created_at DESC
            """,
            parameters,
        ).fetchall()
    return [get_execution_batch(row["id"]) for row in rows]


def resolve_strategy_key(request: CreateExecutionBatchRequest) -> str:
    if request.strategy_instance_id is None:
        raise HTTPException(
            status_code=422,
            detail="Execution batch requires strategyInstanceId",
        )

    with connection() as db:
        row = db.execute(
            """
            SELECT sd.strategy_key
            FROM strategy_instances si
            JOIN strategy_definitions sd ON sd.id = si.strategy_definition_id
            WHERE si.id = ?
            """,
            (request.strategy_instance_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Strategy instance not found")
    if row["strategy_key"] != request.strategy_key:
        raise HTTPException(status_code=422, detail="Strategy key does not match strategy instance")
    return row["strategy_key"]


def create_execution_batch(
    request: CreateExecutionBatchRequest,
    *,
    recorder: StepRecorder | None = None,
) -> ExecutionBatchResponse:
    steps = recorder if recorder is not None else active_recorder() or StepRecorder()
    with steps.step(
        "BATCH_REQUEST_VALIDATED",
        payload={
            "strategyInstanceId": request.strategy_instance_id,
            "strategyKey": request.strategy_key,
            "direction": request.direction,
            "idempotencyKey": request.idempotency_key,
            "legCount": len(request.legs),
        },
    ):
        if request.idempotency_key is None:
            raise HTTPException(
                status_code=422,
                detail="Execution batch requires idempotencyKey",
            )
        if request.strategy_instance_id is None:
            raise HTTPException(
                status_code=422,
                detail="Execution batch requires strategyInstanceId",
            )

    strategy_key = resolve_strategy_key(request)
    default_account_id = request.account_id or request.legs[0].account_id
    if default_account_id is None:
        raise HTTPException(status_code=422, detail="Execution batch account is required")

    command_requests: list[tuple[str, CreateTradeCommandRequest]] = []
    account_ids: list[str] = []
    for leg in request.legs:
        leg_account_id = leg.account_id or default_account_id
        command_request = CreateTradeCommandRequest(
            idempotencyKey=f"{request.idempotency_key}:{leg.role}",
            strategyInstanceId=request.strategy_instance_id,
            accountId=leg_account_id,
            instrumentId=leg.instrument_id,
            symbol=leg.symbol,
            side=leg.side,
            orderType=leg.order_type,
            quantity=leg.quantity,
            price=leg.price,
        )
        try:
            validate_trade_command_catalog(command_request)
        except HTTPException as exc:
            steps.block(
                "BATCH_REQUEST_VALIDATED",
                reason_code="LEG_CATALOG_INVALID",
                detail=str(exc.detail),
                status_code=exc.status_code,
                payload={"legRole": leg.role, "accountId": leg_account_id},
            )
            raise
        command_requests.append((leg.role, command_request))
        account_ids.append(leg_account_id)
    steps.record(
        "BATCH_REQUEST_VALIDATED",
        payload={"legs": ",".join(role for role, _ in command_requests)},
    )

    with steps.step(
        "BATCH_RISK_PREFLIGHT",
        payload={
            "strategyInstanceId": request.strategy_instance_id,
            "direction": request.direction,
            "killSwitchScoped": direction_opens_exposure(request.direction),
        },
    ):
        if direction_opens_exposure(request.direction):
            assert_execution_allowed(request.strategy_instance_id, account_ids)
    for account_id in sorted(set(account_ids)):
        with steps.step(
            "BATCH_ACCOUNT_AUTHORIZED",
            payload={"accountId": account_id, "strategyInstanceId": request.strategy_instance_id},
        ):
            assert_live_account_execution_allowed(
                account_id,
                request.strategy_instance_id,
                recorder=steps,
                direction=request.direction,
            )

    batch_id = str(uuid4())
    created_at = now_iso()
    execute_batch_id: str | None = None
    idempotency_state = "new"
    claim_stage = "BATCH_IDEMPOTENCY_CHECKED"
    existing_id: str | None = None
    try:
        with connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, status FROM execution_batches WHERE idempotency_key = ?",
                (request.idempotency_key,),
            ).fetchone()
            if existing is not None:
                existing_id = existing["id"]
                idempotency_state = "replayed"
                claim_stage = "BATCH_RESOURCES_CLAIMED"
                assert_batch_request_matches_in_connection(db, existing_id, request)
                if existing["status"] == "pending":
                    _claim_batch_execution_resources(
                        db,
                        batch_id=existing_id,
                        strategy_instance_id=request.strategy_instance_id,
                        legs=request.legs,
                        default_account_id=default_account_id,
                    )
                    claimed = db.execute(
                        """
                        UPDATE execution_batches
                        SET status = 'executing', updated_at = ?
                        WHERE id = ? AND status = 'pending'
                        """,
                        (created_at, existing_id),
                    )
                    if claimed.rowcount == 1:
                        execute_batch_id = existing_id
            else:
                claim_stage = "BATCH_RESOURCES_CLAIMED"
                blocking_batch = _find_blocking_batch_for_resources(
                    db,
                    [(leg.account_id or default_account_id, leg.symbol) for leg in request.legs],
                )
                if blocking_batch is not None:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Active execution batch blocks new strategy instruction: "
                            f"{blocking_batch['id']} ({blocking_batch['status']})"
                        ),
                    )
                existing_id = None
                db.execute(
                    """
                    INSERT INTO execution_batches (
                        id, idempotency_key, strategy_instance_id, account_id,
                        strategy_key, direction, status,
                        requires_manual_intervention, failure_reason, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        batch_id,
                        request.idempotency_key,
                        request.strategy_instance_id,
                        default_account_id,
                        strategy_key,
                        request.direction,
                        "pending",
                        0,
                        None,
                        created_at,
                        created_at,
                    ),
                )
                for sequence, leg in enumerate(request.legs, start=1):
                    db.execute(
                        """
                        INSERT INTO execution_batch_legs (
                            id, batch_id, sequence, role, account_id, instrument_id, symbol, side,
                            order_type, quantity, price, order_id, status,
                            failure_reason, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid4()),
                            batch_id,
                            sequence,
                            leg.role,
                            leg.account_id or default_account_id,
                            leg.instrument_id,
                            leg.symbol,
                            leg.side,
                            leg.order_type,
                            format(leg.quantity, "f"),
                            format(leg.price, "f") if leg.price is not None else None,
                            None,
                            "pending",
                            None,
                            created_at,
                            created_at,
                        ),
                    )
                _claim_batch_execution_resources(
                    db,
                    batch_id=batch_id,
                    strategy_instance_id=request.strategy_instance_id,
                    legs=request.legs,
                    default_account_id=default_account_id,
                )
                claimed = db.execute(
                    """
                    UPDATE execution_batches
                    SET status = 'executing', updated_at = ?
                    WHERE id = ? AND status = 'pending'
                    """,
                    (created_at, batch_id),
                )
                if claimed.rowcount != 1:
                    raise HTTPException(
                        status_code=409,
                        detail="New execution batch could not be claimed for dispatch",
                    )
                execute_batch_id = batch_id
    except HTTPException as exc:
        steps.block(
            claim_stage,
            reason_code=(
                "BATCH_BLOCKED_BY_ACTIVE_BATCH"
                if "blocks new strategy instruction" in str(exc.detail)
                else "BATCH_CLAIM_REJECTED"
            ),
            detail=str(exc.detail),
            status_code=exc.status_code,
            payload={"idempotencyKey": request.idempotency_key},
        )
        raise

    if execute_batch_id is None:
        assert existing_id is not None
        steps.bind(batch_id=existing_id)
        steps.record(
            "BATCH_IDEMPOTENCY_CHECKED",
            payload={"state": "replayed_without_dispatch", "batchId": existing_id},
        )
        return _finish_batch(steps, existing_id)

    batch_id = execute_batch_id
    steps.bind(batch_id=batch_id)
    steps.record(
        "BATCH_RESOURCES_CLAIMED",
        payload={
            "batchId": batch_id,
            "idempotencyState": idempotency_state,
            "legCount": len(command_requests),
        },
    )
    _capture_pre_submit_snapshots(steps, batch_id, account_ids)
    initialize_batch_risk(batch_id, request.strategy_instance_id)
    filled_count = 0

    for index, (role, command_request) in enumerate(command_requests):
        if filled_count:
            deadline_ok, deadline_reason = check_leg_deadline(batch_id)
            if not deadline_ok:
                reason = deadline_reason or "Execution leg deadline exceeded"
                steps.record(
                    "BATCH_LEG_DEADLINE",
                    BLOCKED,
                    reason_code="LEG_DEADLINE_EXCEEDED",
                    reason_detail=reason,
                    payload={"legRole": role},
                )
                update_leg_status(batch_id, role, "blocked", failure_reason=reason)
                update_batch_status(
                    batch_id,
                    "manual_intervention",
                    failure_reason=reason,
                    requires_manual_intervention=True,
                )
                handle_batch_failure(batch_id, reason)
                return _finish_batch(steps, batch_id)
            steps.record("BATCH_LEG_DEADLINE", payload={"legRole": role})

        try:
            with steps.step(
                "BATCH_RISK_PREFLIGHT",
                payload={
                    "legRole": role,
                    "direction": request.direction,
                    "killSwitchScoped": direction_opens_exposure(request.direction),
                },
            ):
                if direction_opens_exposure(request.direction):
                    assert_execution_allowed(request.strategy_instance_id, account_ids)
        except HTTPException as exc:
            reason = str(exc.detail)
            status = "manual_intervention" if filled_count else "failed"
            update_leg_status(batch_id, role, "blocked", failure_reason=reason)
            update_batch_status(
                batch_id,
                status,
                failure_reason=reason,
                requires_manual_intervention=status == "manual_intervention",
            )
            handle_batch_failure(batch_id, reason)
            return _finish_batch(steps, batch_id)

        steps.record(
            "BATCH_LEG_SUBMITTING",
            payload={"legRole": role, "commandIdempotencyKey": command_request.idempotency_key},
        )
        update_leg_status(batch_id, role, "submitting")
        try:
            command = create_trade_command(command_request, recorder=steps)
        except HTTPException as exc:
            reason = str(exc.detail)
            unknown_order_id = _result_unknown_order_for_command(command_request.idempotency_key)
            if unknown_order_id is not None:
                steps.record(
                    "BATCH_LEG_RESULT",
                    BLOCKED,
                    reason_code="RESULT_UNKNOWN",
                    reason_detail=reason,
                    status_code=exc.status_code,
                    payload={"legRole": role, "orderId": unknown_order_id},
                )
                update_leg_status(
                    batch_id,
                    role,
                    "result_unknown",
                    order_id=unknown_order_id,
                    failure_reason=reason,
                )
                update_batch_status(
                    batch_id,
                    "manual_intervention",
                    failure_reason=reason,
                    requires_manual_intervention=True,
                )
                handle_batch_failure(batch_id, reason)
                return _finish_batch(steps, batch_id)
            status = "manual_intervention" if filled_count else "failed"
            steps.record(
                "BATCH_LEG_RESULT",
                FAILED,
                reason_code="LEG_COMMAND_REJECTED",
                reason_detail=reason,
                status_code=exc.status_code,
                payload={"legRole": role, "batchStatus": status},
            )
            update_leg_status(batch_id, role, "failed", failure_reason=reason)
            update_batch_status(
                batch_id,
                status,
                failure_reason=reason,
                requires_manual_intervention=status == "manual_intervention",
            )
            handle_batch_failure(batch_id, reason)
            return _finish_batch(steps, batch_id)

        steps.record(
            "BATCH_LEG_RESULT",
            PASSED if command.status == "filled" else BLOCKED,
            reason_code=None if command.status == "filled" else "LEG_STATUS_INCOMPLETE",
            reason_detail=(
                None if command.status == "filled" else f"Command status {command.status}"
            ),
            payload={
                "legRole": role,
                "commandStatus": command.status,
                "orderId": command.platform_order_id,
            },
        )
        update_leg_status(
            batch_id,
            role,
            command.status,
            order_id=command.platform_order_id,
        )

        terminal_partial = (
            command.status in {"partially_filled", "canceled"}
            and strategy_key == CROSS_SPREAD_STRATEGY_KEY
            and role == BYBIT_LEG_ROLE
            and command.platform_order_id is not None
            and _confirmed_terminal_chase_fill(command.platform_order_id)
        )
        if command.status == "filled" or terminal_partial:
            if (
                strategy_key == CROSS_SPREAD_STRATEGY_KEY
                and role == BYBIT_LEG_ROLE
                and command.platform_order_id is not None
            ):
                try:
                    command_requests = resize_cross_spread_mt5_hedge(
                        command_requests,
                        bybit_index=index,
                        bybit_filled_quantity=get_order_filled_quantity(command.platform_order_id),
                    )
                except ValueError as exc:
                    reason = str(exc)
                    steps.record(
                        "BATCH_HEDGE_RESIZED",
                        FAILED,
                        reason_code="HEDGE_RESIZE_REJECTED",
                        reason_detail=reason,
                        payload={"legRole": MT5_LEG_ROLE, "bybitOrderId": command.platform_order_id},
                    )
                    update_leg_status(
                        batch_id,
                        MT5_LEG_ROLE,
                        "blocked",
                        failure_reason=reason,
                    )
                    update_batch_status(
                        batch_id,
                        "manual_intervention",
                        failure_reason=reason,
                        requires_manual_intervention=True,
                    )
                    handle_batch_failure(batch_id, reason)
                    return _finish_batch(steps, batch_id)
                steps.record(
                    "BATCH_HEDGE_RESIZED",
                    payload={
                        "bybitOrderId": command.platform_order_id,
                        "mt5HedgeQuantity": (
                            format(command_requests[index + 1][1].quantity, "f")
                            if index + 1 < len(command_requests)
                            else None
                        ),
                    },
                )

            if terminal_partial:
                # The order retains its actual partial-fill status and original
                # requested quantity. The batch leg has completed its bounded
                # execution; only the confirmed quantity releases the hedge.
                update_leg_status(batch_id, role, "filled", order_id=command.platform_order_id)
            filled_count += 1
            risk_ok, risk_reason = record_filled_leg(batch_id)
            if not risk_ok and filled_count < len(command_requests):
                reason = risk_reason or "Residual exposure policy blocked the next leg"
                steps.record(
                    "BATCH_RISK_SETTLED",
                    BLOCKED,
                    reason_code="RESIDUAL_EXPOSURE_BLOCKED",
                    reason_detail=reason,
                    payload={"filledLegs": filled_count, "legRole": role},
                )
                update_batch_status(
                    batch_id,
                    "manual_intervention",
                    failure_reason=reason,
                    requires_manual_intervention=True,
                )
                handle_batch_failure(batch_id, reason)
                return _finish_batch(steps, batch_id)
            if filled_count < len(command_requests):
                update_batch_status(batch_id, "partially_executed")
            continue

        reason = f"Leg {role} completed with command status {command.status}"
        uncertain = command.status in {
            "accepted",
            "processing",
            "acknowledged",
            "partially_filled",
            "result_unknown",
        }
        status = "manual_intervention" if filled_count or uncertain else "failed"
        steps.record(
            "BATCH_LEG_RESULT",
            BLOCKED if uncertain else FAILED,
            reason_code="LEG_STATUS_INCOMPLETE",
            reason_detail=reason,
            payload={
                "legRole": role,
                "commandStatus": command.status,
                "orderId": command.platform_order_id,
                "batchStatus": status,
            },
        )
        update_leg_status(
            batch_id,
            role,
            command.status,
            order_id=command.platform_order_id,
            failure_reason=reason,
        )
        update_batch_status(
            batch_id,
            status,
            failure_reason=reason,
            requires_manual_intervention=status == "manual_intervention",
        )
        handle_batch_failure(batch_id, reason)
        return _finish_batch(steps, batch_id)

    risk = complete_batch_risk(batch_id)
    if risk.risk_status == "clear":
        steps.record(
            "BATCH_RISK_SETTLED",
            payload={
                "riskStatus": risk.risk_status,
                "filledLegs": filled_count,
                "residualNotional": (
                    str(risk.max_residual_notional)
                    if getattr(risk, "max_residual_notional", None) is not None
                    else None
                ),
            },
        )
        update_batch_status(batch_id, "hedged")
    else:
        reason = risk.risk_reason or "Batch finished with unresolved residual exposure"
        steps.record(
            "BATCH_RISK_SETTLED",
            BLOCKED,
            reason_code="RISK_RESIDUAL_UNRESOLVED",
            reason_detail=reason,
            payload={
                "riskStatus": risk.risk_status,
                "filledLegs": filled_count,
                "residualNotional": (
                    str(risk.max_residual_notional)
                    if getattr(risk, "max_residual_notional", None) is not None
                    else None
                ),
            },
        )
        update_batch_status(
            batch_id,
            "manual_intervention",
            failure_reason=reason,
            requires_manual_intervention=True,
        )
        handle_batch_failure(batch_id, reason)
    return _finish_batch(steps, batch_id)


def _finish_batch(steps: StepRecorder, batch_id: str) -> ExecutionBatchResponse:
    """Read the persisted batch back and record its terminal step."""

    batch = get_execution_batch(batch_id)
    detail = batch.failure_reason or next(
        (leg.failure_reason for leg in batch.legs if leg.failure_reason),
        None,
    )
    payload = {
        "batchId": batch.batch_id,
        "status": batch.status,
        "requiresManualIntervention": batch.requires_manual_intervention,
        "legStatuses": ",".join(f"{leg.role}:{leg.status}" for leg in batch.legs),
    }
    if batch.status in {"hedged", "completed"}:
        steps.record("BATCH_FINAL", PASSED, payload=payload)
    elif batch.status in {"failed", "manual_intervention"}:
        steps.record(
            "BATCH_FINAL",
            FAILED,
            reason_code="BATCH_TERMINAL_FAILURE",
            reason_detail=detail or f"Batch finished with status {batch.status}",
            payload=payload,
        )
    else:
        steps.record(
            "BATCH_FINAL",
            BLOCKED,
            reason_code="BATCH_NOT_COMPLETED",
            reason_detail=detail or f"Batch finished with status {batch.status}",
            payload=payload,
        )
    _project_execution_record(steps, batch)
    return batch


def _capture_pre_submit_snapshots(
    steps: StepRecorder, batch_id: str, account_ids: list[str]
) -> None:
    """Record what each leg account looked like before the first dispatch."""

    from app.execution_records import capture_account_state

    # The batch-time snapshot is best-effort evidence. When it cannot run (for
    # example a replay whose recorder is bound elsewhere) the detail view falls
    # back to the balance series, so this stays a debug line, never a warning.
    logger.debug(
        "pre-submit snapshot hook batch=%s accounts=%s trace=%s enabled=%s",
        batch_id,
        account_ids,
        steps.trace_id,
        steps.enabled,
    )
    for account_id in sorted(set(account_ids)):
        try:
            capture_account_state(
                account_id=account_id,
                phase="pre_submit",
                batch_id=batch_id,
                trace_id=steps.trace_id,
            )
        except Exception:  # noqa: BLE001
            logger.exception("pre-submit snapshot failed for %s", account_id)


def _project_execution_record(steps: StepRecorder, batch: ExecutionBatchResponse) -> None:
    """Freeze this batch into the durable execution record and account snapshot.

    Projection is evidence-only: any failure here is logged and swallowed so a
    bookkeeping problem can never turn a filled trade into an error response.
    """

    from app.execution_records import capture_account_state, sync_execution_record

    logger.debug(
        "execution record hook batch=%s status=%s legs=%s trace=%s",
        batch.batch_id,
        batch.status,
        len(batch.legs),
        steps.trace_id,
    )
    try:
        sync_execution_record(batch.batch_id, trace_id=steps.trace_id)
        account_id = next((leg.account_id for leg in batch.legs if leg.account_id), None)
        if account_id:
            capture_account_state(
                account_id=account_id,
                phase="final",
                batch_id=batch.batch_id,
                trace_id=steps.trace_id,
            )
    except Exception:  # noqa: BLE001
        logger.exception("execution record projection hook failed for %s", batch.batch_id)


def _confirmed_terminal_chase_fill(order_id: str) -> bool:
    """Only persisted terminal Chase evidence may release a partial hedge."""
    with connection() as db:
        row = db.execute(
            """SELECT terminal.filled_quantity, o.quantity
            FROM runtime_order_terminals terminal
            JOIN orders o ON o.id=terminal.order_id
            JOIN trade_commands command ON command.id=o.command_id
            JOIN order_execution_intents intent ON intent.idempotency_key=command.idempotency_key
            WHERE o.id=? AND o.status IN ('partially_filled','canceled')
              AND command.strategy_instance_id='strategy_cross_venue_spread_instance_default'
              AND intent.execution_policy='post_only_chase'""",
            (order_id,),
        ).fetchone()
        if row is None:
            return False
        actual = sum(
            (
                Decimal(r[0])
                for r in db.execute(
                    "SELECT quantity FROM fills WHERE order_id=?",
                    (order_id,),
                )
            ),
            Decimal("0"),
        )
        return Decimal(row[0]) == actual and Decimal("0") < actual < Decimal(row[1])


def _result_unknown_order_for_command(idempotency_key: str) -> str | None:
    """Preserve an order's unknown external result when command dispatch raises."""
    with connection() as db:
        row = db.execute(
            """
            SELECT o.id
            FROM trade_commands AS command
            JOIN orders AS o ON o.command_id = command.id
            WHERE command.idempotency_key = ? AND o.status = 'result_unknown'
            """,
            (idempotency_key,),
        ).fetchone()
        if row is not None:
            db.execute(
                """
                UPDATE trade_commands SET status = 'result_unknown', updated_at = ?
                WHERE idempotency_key = ?
                """,
                (now_iso(), idempotency_key),
            )
    return row["id"] if row is not None else None


def _find_blocking_batch_for_accounts(
    db: Connection,
    account_ids: list[str],
):
    requested_accounts = tuple(dict.fromkeys(account_ids))
    if not requested_accounts:
        return None
    placeholders = ", ".join("?" for _ in requested_accounts)
    parameters = (
        *requested_accounts,
        *GLOBAL_LEASE_STATUSES,
        *LEASE_RELEASED_BATCH_STATUSES,
        *requested_accounts,
        *UNCERTAIN_EXTERNAL_LEG_STATUSES,
    )
    return db.execute(
        f"""
        SELECT batch.id, batch.status
        FROM execution_batches AS batch
        WHERE (
                batch.account_id IN ({placeholders})
                AND batch.status IN (?, ?, ?, ?)
            )
           OR EXISTS (
                SELECT 1
                FROM execution_batch_legs AS leg
                WHERE leg.batch_id = batch.id
                  AND batch.status NOT IN (?, ?)
                  AND leg.account_id IN ({placeholders})
                  AND leg.status IN (?, ?, ?, ?, ?)
           )
        ORDER BY batch.created_at, batch.id
        LIMIT 1
        """,
        parameters,
    ).fetchone()


def _find_blocking_batch_for_resources(
    db: Connection,
    resources: list[tuple[str, str]],
) -> BlockingBatch | None:
    requested = {(account_id, symbol.upper()) for account_id, symbol in resources}
    if not requested:
        return None
    rows = db.execute(
        """
        SELECT batch.id, batch.status, batch.account_id,
               leg.account_id AS leg_account_id, leg.symbol, leg.status AS leg_status
        FROM execution_batches AS batch
        JOIN execution_batch_legs AS leg ON leg.batch_id = batch.id
        ORDER BY batch.created_at, batch.id, leg.sequence
        """
    ).fetchall()
    grouped: dict[str, BlockingBatch] = {}
    for row in rows:
        batch_id = str(row["id"])
        batch = grouped.setdefault(
            batch_id,
            {
                "id": batch_id,
                "status": str(row["status"]),
                "account_id": str(row["account_id"]),
                "legs": [],
            },
        )
        batch["legs"].append(
            {
                "account_id": str(row["leg_account_id"]),
                "symbol": str(row["symbol"]).upper(),
                "leg_status": str(row["leg_status"]),
            }
        )
    for batch in grouped.values():
        batch_status = str(batch["status"])
        account_id = str(batch["account_id"])
        legs = batch["legs"]
        if batch_status in GLOBAL_LEASE_STATUSES:
            if any((str(leg["account_id"]), str(leg["symbol"])) in requested for leg in legs):
                return batch
            continue
        if batch_status == "failed":
            if any(
                str(leg["leg_status"]) in UNCERTAIN_EXTERNAL_LEG_STATUSES
                and (str(leg["account_id"]), str(leg["symbol"])) in requested
                for leg in legs
            ):
                return batch
            if any(
                str(leg["leg_status"]) == "result_unknown" and account_id == account
                for account, _symbol in requested
                for leg in legs
            ):
                return batch
    return None


def _claim_batch_execution_resources(
    db: Connection,
    *,
    batch_id: str,
    strategy_instance_id: str,
    legs,
    default_account_id: str,
) -> None:
    resources: dict[str, tuple[str, str, str, str]] = {}
    reservation_keys: set[tuple[str, str]] = set()
    prepared_legs = []
    reservation_timestamps = now_iso()
    batch_key_row = db.execute(
        "SELECT idempotency_key FROM execution_batches WHERE id = ?", (batch_id,)
    ).fetchone()
    batch_key = str(batch_key_row["idempotency_key"]) if batch_key_row else None
    for leg in legs:
        account_id = leg.account_id or default_account_id
        spec = db.execute(
            """
            SELECT account.venue_id,
                   account.environment AS account_environment,
                   instrument.instrument_type,
                   instrument.base_currency,
                   instrument.quote_currency,
                   specification.contract_multiplier
            FROM accounts AS account
            JOIN instruments AS instrument ON instrument.id = ?
            LEFT JOIN contract_specifications AS specification
              ON specification.instrument_id = instrument.id
            WHERE account.id = ?
            """,
            (leg.instrument_id, account_id),
        ).fetchone()
        if spec is None:
            raise HTTPException(
                status_code=409,
                detail="Execution resource metadata is unavailable",
            )
        normalized_type = normalize_instrument_type(str(spec["instrument_type"]))
        resource_key = f"{account_id}|{spec['venue_id']}|{normalized_type}|{leg.symbol.upper()}"
        resources[resource_key] = (
            account_id,
            str(spec["venue_id"]),
            normalized_type,
            leg.symbol.upper(),
        )
        base_currency = str(spec["base_currency"])
        quote_currency = str(spec["quote_currency"])
        intent = (
            db.execute(
                "SELECT reduce_only FROM order_execution_intents WHERE idempotency_key = ?",
                (f"{batch_key}:{leg.role}",),
            ).fetchone()
            if batch_key
            else None
        )
        reduce_only = bool(intent["reduce_only"]) if intent else False
        # A venue-enforced derivatives reduction cannot increase exposure or
        # initial margin. The venue still verifies the live position at submit.
        needs_balance_reservation = not (reduce_only and normalized_type != "crypto_spot")
        if needs_balance_reservation:
            reservation_keys.add(
                (
                    account_id,
                    base_currency
                    if normalized_type == "crypto_spot" and leg.side == "sell"
                    else quote_currency,
                )
            )
        prepared_legs.append(
            (
                leg,
                account_id,
                normalized_type,
                base_currency,
                quote_currency,
                (
                    Decimal(str(spec["contract_multiplier"]))
                    if spec["contract_multiplier"] is not None
                    else None
                ),
                str(spec["account_environment"]).lower() == "live",
                needs_balance_reservation,
            )
        )

    existing_claims = db.execute(
        """
        SELECT resource_key, account_id, venue_id, resource_category, symbol, status
        FROM execution_resource_claims
        WHERE owner_type = 'batch' AND owner_id = ?
        """,
        (batch_id,),
    ).fetchall()
    existing_reservations = db.execute(
        """
        SELECT account_id, strategy_instance_id, currency, reserved_amount, status
        FROM execution_balance_reservations
        WHERE owner_type = 'batch' AND owner_id = ?
        """,
        (batch_id,),
    ).fetchall()
    if existing_claims or existing_reservations:
        persisted_claims = {
            str(row["resource_key"]): (
                str(row["account_id"]),
                str(row["venue_id"]),
                str(row["resource_category"]),
                str(row["symbol"]),
                str(row["status"]),
            )
            for row in existing_claims
        }
        expected_claims = {key: (*value, "active") for key, value in resources.items()}
        persisted_reservations = {
            (str(row["account_id"]), str(row["currency"])): (
                str(row["strategy_instance_id"]),
                str(row["status"]),
            )
            for row in existing_reservations
        }
        expected_reservations = {key: (strategy_instance_id, "active") for key in reservation_keys}
        if (
            len(existing_claims) == len(expected_claims)
            and len(existing_reservations) == len(expected_reservations)
            and persisted_claims == expected_claims
            and persisted_reservations == expected_reservations
            and all(Decimal(str(row["reserved_amount"])) > 0 for row in existing_reservations)
        ):
            return
        raise HTTPException(
            status_code=409,
            detail="Execution batch claims or balance reservations are incomplete",
        )

    reservations: dict[tuple[str, str], Decimal] = {}
    for (
        leg,
        account_id,
        normalized_type,
        base_currency,
        quote_currency,
        contract_multiplier,
        use_venue_margin,
        needs_balance_reservation,
    ) in prepared_legs:
        if not needs_balance_reservation:
            continue
        reservation_key, amount = _reservation_requirement_for_leg(
            leg,
            account_id=account_id,
            instrument_type=normalized_type,
            base_currency=base_currency,
            quote_currency=quote_currency,
            contract_multiplier=contract_multiplier,
            use_venue_margin=use_venue_margin,
        )
        reservations[reservation_key] = reservations.get(reservation_key, Decimal("0")) + amount

    for resource_key, (account_id, venue_id, category, symbol) in resources.items():
        blocking_claim = risk_repository.active_claim_for_resource(
            resource_key,
            account_id=account_id,
            db=db,
        )
        if (
            blocking_claim is not None
            and blocking_claim["owner_type"] == "batch"
            and _cross_open_rejected_without_fill(db, blocking_claim["owner_id"])
        ):
            owner_id = blocking_claim["owner_id"]
            risk_repository.release_claims_for_owner("batch", owner_id, db=db)
            risk_repository.release_reservations_for_owner("batch", owner_id, db=db)
            blocking_claim = risk_repository.active_claim_for_resource(
                resource_key, account_id=account_id, db=db
            )
        if blocking_claim is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Active execution resource claim blocks new strategy instruction: "
                    f"{blocking_claim['resource_key']}"
                ),
            )
        db.execute(
            """
            INSERT INTO execution_resource_claims (
                id, resource_key, owner_type, owner_id, account_id, venue_id,
                resource_category, symbol, status, created_at, updated_at
            ) VALUES (?, ?, 'batch', ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                str(uuid4()),
                resource_key,
                batch_id,
                account_id,
                venue_id,
                category,
                symbol,
                reservation_timestamps,
                reservation_timestamps,
            ),
        )

    for (account_id, currency), amount in reservations.items():
        available = _latest_available_balance(db, account_id=account_id, currency=currency)
        if available is None:
            raise HTTPException(
                status_code=409,
                detail=f"Available balance evidence is unavailable for {account_id} {currency}",
            )
        active_reserved = risk_repository.active_reserved_amount(account_id, currency, db=db)
        if active_reserved + amount > available:
            raise HTTPException(
                status_code=409,
                detail=f"Available balance reservation is insufficient for {account_id} {currency}",
            )
        db.execute(
            """
            INSERT INTO execution_balance_reservations (
                id, owner_type, owner_id, account_id, strategy_instance_id, instruction_id,
                currency, reserved_amount, status, created_at, updated_at
            ) VALUES (?, 'batch', ?, ?, ?, NULL, ?, ?, 'active', ?, ?)
            """,
            (
                str(uuid4()),
                batch_id,
                account_id,
                strategy_instance_id,
                currency,
                format(amount, "f"),
                reservation_timestamps,
                reservation_timestamps,
            ),
        )


def _reservation_requirement_for_leg(
    leg,
    *,
    account_id: str,
    instrument_type: str,
    base_currency: str,
    quote_currency: str,
    contract_multiplier: Decimal | None,
    use_venue_margin: bool = False,
) -> tuple[tuple[str, str], Decimal]:
    normalized_type = normalize_instrument_type(instrument_type)
    if normalized_type == "crypto_spot" and leg.side == "sell":
        return (account_id, base_currency), leg.quantity
    reference_price = leg.price or _reservation_reference_price(
        account_id=account_id,
        symbol=leg.symbol,
        side=leg.side,
        instrument_type=normalized_type,
    )
    if normalized_type == "crypto_spot":
        return (account_id, quote_currency), leg.quantity * reference_price
    if use_venue_margin:
        currency, margin = _reservation_margin_estimate(
            account_id=account_id,
            symbol=leg.symbol,
            side=leg.side,
            quantity=leg.quantity,
            reference_price=reference_price,
        )
        return (account_id, currency), margin
    multiplier = contract_multiplier or Decimal("1")
    return (account_id, quote_currency), leg.quantity * reference_price * multiplier


def _reservation_reference_price(
    *,
    account_id: str,
    symbol: str,
    side: str,
    instrument_type: str | None = None,
) -> Decimal:
    settings = get_settings()
    try:
        response = runtime_transport.get(
            f"{settings.runtime_base_url}/venue/quotes/{symbol}",
            params={
                "accountId": account_id,
                **({"instrumentType": instrument_type} if instrument_type else {}),
            },
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Reference price is unavailable for reservation of {symbol}",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=409,
            detail=f"Reference price is unavailable for reservation of {symbol}",
        )
    field = "ask" if side == "buy" else "bid"
    fallback_field = "bid" if field == "ask" else "ask"
    raw = payload.get(field)
    if raw is None:
        raw = payload.get(fallback_field)
    try:
        price = Decimal(str(raw))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=409,
            detail=f"Reference price is unavailable for reservation of {symbol}",
        ) from exc
    if not price.is_finite() or price <= 0:
        raise HTTPException(
            status_code=409,
            detail=f"Reference price is unavailable for reservation of {symbol}",
        )
    return price


def _reservation_margin_estimate(
    *,
    account_id: str,
    symbol: str,
    side: str,
    quantity: Decimal,
    reference_price: Decimal,
) -> tuple[str, Decimal]:
    settings = get_settings()
    try:
        response = runtime_transport.get(
            f"{settings.runtime_base_url}/venue/order-margin-estimate/{symbol}",
            params={
                "accountId": account_id,
                "side": side,
                "quantity": format(quantity, "f"),
                "referencePrice": format(reference_price, "f"),
            },
        )
        response.raise_for_status()
        payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Initial margin estimate is unavailable for reservation of {symbol}",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=409,
            detail=f"Initial margin estimate is unavailable for reservation of {symbol}",
        )
    try:
        margin = Decimal(str(payload["estimatedInitialMargin"]))
        currency = str(payload["currency"]).upper()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=409,
            detail=f"Initial margin estimate is unavailable for reservation of {symbol}",
        ) from exc
    if margin <= 0 or not currency:
        raise HTTPException(
            status_code=409,
            detail=f"Initial margin estimate is unavailable for reservation of {symbol}",
        )
    return currency, margin


def _latest_available_balance(
    db: Connection,
    *,
    account_id: str,
    currency: str,
) -> Decimal | None:
    row = db.execute(
        """
        SELECT available_balance, data_quality_state, as_of
        FROM balance_snapshots
        WHERE account_id = ? AND currency = ?
        ORDER BY as_of DESC
        LIMIT 1
        """,
        (account_id, currency),
    ).fetchone()
    if row is None or row["available_balance"] is None or row["data_quality_state"] != "complete":
        return None
    account = db.execute("SELECT environment FROM accounts WHERE id=?", (account_id,)).fetchone()
    if account is not None and str(account["environment"]).lower() == "live":
        age = (
            datetime.now(UTC) - datetime.fromisoformat(str(row["as_of"]).replace("Z", "+00:00"))
        ).total_seconds()
        if age > 90 or age < -5:
            return None
    return Decimal(str(row["available_balance"]))


def _release_batch_claims_and_reservations_if_safe(batch_id: str, status: str) -> None:
    if status in LEASE_RELEASED_BATCH_STATUSES:
        with connection() as db:
            if not _batch_terminal_release_is_safe(db, batch_id=batch_id, status=status):
                return
            risk_repository.release_claims_for_owner("batch", batch_id, db=db)
            risk_repository.release_reservations_for_owner("batch", batch_id, db=db)
        return
    if status != "failed":
        return
    with connection() as db:
        has_external_orders = db.execute(
            """
            SELECT 1
            FROM execution_batch_legs
            WHERE batch_id = ? AND order_id IS NOT NULL
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
        has_fills = db.execute(
            """
            SELECT 1
            FROM fills
            WHERE order_id IN (
                SELECT order_id FROM execution_batch_legs WHERE batch_id = ?
            )
            LIMIT 1
            """,
            (batch_id,),
        ).fetchone()
        if has_fills is not None:
            return
        if has_external_orders is None or _cross_open_rejected_without_fill(db, batch_id):
            risk_repository.release_claims_for_owner("batch", batch_id, db=db)
            risk_repository.release_reservations_for_owner("batch", batch_id, db=db)
            return
        # Local evidence is inconclusive: a venue may have consumed an order
        # whose fill report never arrived. Only the venues can settle that, so
        # release the claim when both legs report a zero net position.
        if _cross_batch_has_no_venue_exposure(db, batch_id):
            risk_repository.release_claims_for_owner("batch", batch_id, db=db)
            risk_repository.release_reservations_for_owner("batch", batch_id, db=db)


def _cross_batch_has_no_venue_exposure(db: Connection, batch_id: str) -> bool:
    """Prove a failed cross-spread batch left nothing open at either venue.

    A missing fill row is not evidence of no exposure: the request may have
    reached the venue and the fill report may have been lost. When the local
    record is inconclusive, the venue is the authority -- query each leg's net
    position and refuse to release while any of them is still non-zero, or
    while any leg is in an unknown external state.
    """
    batch = db.execute(
        """
        SELECT strategy_key, status, requires_manual_intervention
        FROM execution_batches
        WHERE id = ?
        """,
        (batch_id,),
    ).fetchone()
    if (
        batch is None
        or str(batch["strategy_key"]) != "cross_venue_spread"
        or str(batch["status"]) != "failed"
        or int(batch["requires_manual_intervention"] or 0) != 0
    ):
        return False
    legs = db.execute(
        """
        SELECT role, account_id, instrument_id, status
        FROM execution_batch_legs
        WHERE batch_id = ?
        """,
        (batch_id,),
    ).fetchall()
    if len(legs) != 2:
        return False
    identities: dict[str, str] = {}
    for leg in legs:
        if str(leg["status"]) in UNCERTAIN_EXTERNAL_LEG_STATUSES:
            return False
        account_id = leg["account_id"]
        instrument_id = leg["instrument_id"]
        if not account_id or not instrument_id:
            return False
        identities[str(account_id)] = str(instrument_id)
    try:
        from app.cross_spread_live_read_client import CrossSpreadLiveReadError, list_positions
    except Exception:
        return False
    for account_id, instrument_id in identities.items():
        try:
            positions = list_positions(account_id)
        except CrossSpreadLiveReadError:
            return False
        except Exception:
            return False
        for position in positions:
            if (
                position.account_id == account_id
                and position.instrument_id == instrument_id
                and position.net_quantity != 0
            ):
                return False
    return True


def _cross_open_rejected_without_fill(db: Connection, batch_id: str) -> bool:
    # A local order ID alone does not imply any exposure. Match the finalized
    # Bybit rejection to its command and prove the MT5 command was never created.
    row = db.execute(
        """
        SELECT 1
        FROM execution_batches AS b
        JOIN execution_batch_legs AS first ON first.batch_id = b.id AND first.role = 'bybit_leg'
        JOIN execution_batch_legs AS hedge ON hedge.batch_id = b.id AND hedge.role = 'mt5_leg'
        JOIN orders AS o ON o.id = first.order_id
        JOIN trade_commands AS c ON c.id = o.command_id
        WHERE b.id = ? AND b.strategy_key = 'cross_venue_spread' AND lower(b.direction) = 'open'
          AND b.status = 'failed' AND b.requires_manual_intervention = 0
          AND first.status = 'rejected' AND o.status = 'rejected' AND c.status = 'rejected'
          AND c.idempotency_key = b.idempotency_key || ':bybit_leg'
          AND hedge.status = 'pending' AND hedge.order_id IS NULL
          AND (SELECT COUNT(*) FROM execution_batch_legs WHERE batch_id = b.id) = 2
          AND NOT EXISTS (SELECT 1 FROM fills WHERE order_id = o.id)
          AND NOT EXISTS (
              SELECT 1 FROM trade_commands WHERE idempotency_key = b.idempotency_key || ':mt5_leg'
          )
        """,
        (batch_id,),
    ).fetchone()
    return row is not None


def _batch_terminal_release_is_safe(
    db: Connection,
    *,
    batch_id: str,
    status: str,
) -> bool:
    if status not in LEASE_RELEASED_BATCH_STATUSES:
        return False
    try:
        row = db.execute(
            """
            SELECT batch.strategy_key,
                   batch.strategy_instruction_id,
                   instruction.status AS instruction_status
            FROM execution_batches AS batch
            LEFT JOIN strategy_runs AS instruction
              ON instruction.id = batch.strategy_instruction_id
            WHERE batch.id = ?
            """,
            (batch_id,),
        ).fetchone()
    except OperationalError as exc:
        if "strategy_instruction_id" in str(exc):
            return _legacy_batch_terminal_release_is_safe(db, batch_id=batch_id, status=status)
        raise
    if row is None:
        return False
    if row["strategy_instruction_id"] is None:
        return True
    if row["strategy_key"] != "funding_arbitrage":
        return True
    return row["instruction_status"] == "completed"


def _legacy_batch_terminal_release_is_safe(
    db: Connection,
    *,
    batch_id: str,
    status: str,
) -> bool:
    if status not in LEASE_RELEASED_BATCH_STATUSES:
        return False
    row = db.execute(
        """
        SELECT strategy_key, status
        FROM execution_batches
        WHERE id = ?
        """,
        (batch_id,),
    ).fetchone()
    if row is None:
        return False
    persisted_status = str(row["status"])
    if persisted_status not in LEASE_RELEASED_BATCH_STATUSES:
        return False
    if row["strategy_key"] == "funding_arbitrage":
        return persisted_status == "completed"
    return True


def complete_funding_reconciliation(batch_id: str, instruction_id: str) -> None:
    """Atomically complete Funding truth and release its shared-account resources."""

    timestamp = now_iso()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT batch.status AS batch_status,
                   batch.strategy_key,
                   batch.strategy_instruction_id,
                   instruction.status AS instruction_status
            FROM execution_batches AS batch
            JOIN strategy_runs AS instruction
              ON instruction.id = batch.strategy_instruction_id
            WHERE batch.id = ? AND instruction.id = ?
            """,
            (batch_id, instruction_id),
        ).fetchone()
        if row is None or row["strategy_key"] != "funding_arbitrage":
            raise HTTPException(
                status_code=409,
                detail="Funding reconciliation identity is invalid",
            )
        if row["batch_status"] == "completed" and row["instruction_status"] == "completed":
            risk_repository.release_claims_for_owner("batch", batch_id, db=db)
            risk_repository.release_reservations_for_owner("batch", batch_id, db=db)
            return
        if row["batch_status"] != "hedged" or row["instruction_status"] != "reconciling":
            raise HTTPException(
                status_code=409,
                detail="Funding reconciliation is not ready for completion",
            )
        db.execute(
            """
            UPDATE strategy_runs
            SET status = 'completed', failure_reason = NULL, updated_at = ?
            WHERE id = ? AND status = 'reconciling'
            """,
            (timestamp, instruction_id),
        )
        db.execute(
            """
            UPDATE execution_batches
            SET status = 'completed', requires_manual_intervention = 0,
                failure_reason = NULL, updated_at = ?
            WHERE id = ? AND status = 'hedged'
            """,
            (timestamp, batch_id),
        )
        db.execute(
            """
            UPDATE execution_batch_legs
            SET status = 'filled', failure_reason = NULL, updated_at = ?
            WHERE batch_id = ? AND order_id IS NOT NULL
              AND status IN (?, ?, ?, ?, ?)
            """,
            (timestamp, batch_id, *UNCERTAIN_EXTERNAL_LEG_STATUSES),
        )
        risk_repository.release_claims_for_owner("batch", batch_id, db=db)
        risk_repository.release_reservations_for_owner("batch", batch_id, db=db)


def get_order_filled_quantity(order_id: str) -> Decimal:
    with connection() as db:
        rows = db.execute(
            "SELECT quantity FROM fills WHERE order_id = ? ORDER BY occurred_at, id",
            (order_id,),
        ).fetchall()
    return sum((Decimal(row["quantity"]) for row in rows), Decimal("0"))


def resize_cross_spread_mt5_hedge(
    command_requests: list[tuple[str, CreateTradeCommandRequest]],
    *,
    bybit_index: int,
    bybit_filled_quantity: Decimal,
) -> list[tuple[str, CreateTradeCommandRequest]]:
    if bybit_filled_quantity <= 0:
        raise ValueError("Confirmed Bybit fill quantity is unavailable; MT5 hedge is blocked")

    bybit_role, bybit_request = command_requests[bybit_index]
    if bybit_role != BYBIT_LEG_ROLE:
        raise ValueError("Cross-spread execution order must place the Bybit leg first")
    if bybit_filled_quantity > bybit_request.quantity:
        raise ValueError(
            "Confirmed Bybit fill exceeds the requested quantity; MT5 hedge is blocked"
        )

    mt5_index = next(
        (index for index, (role, _) in enumerate(command_requests) if role == MT5_LEG_ROLE),
        None,
    )
    if mt5_index is None or mt5_index <= bybit_index:
        raise ValueError("Cross-spread MT5 hedge leg is missing or ordered before Bybit")

    mt5_role, mt5_request = command_requests[mt5_index]
    adjusted_quantity = bybit_filled_quantity * mt5_request.quantity / bybit_request.quantity
    validate_contract_quantity(
        adjusted_quantity,
        instrument_id=mt5_request.instrument_id,
        label=mt5_request.symbol,
    )

    command_requests[mt5_index] = (
        mt5_role,
        mt5_request.model_copy(update={"quantity": adjusted_quantity}),
    )
    return command_requests


def validate_contract_quantity(
    quantity: Decimal,
    *,
    instrument_id: str,
    label: str,
) -> None:
    with connection() as db:
        row = db.execute(
            """
            SELECT min_order_quantity, quantity_step
            FROM contract_specifications
            WHERE instrument_id = ?
            """,
            (instrument_id,),
        ).fetchone()
    if row is None:
        raise ValueError(f"{label} contract specification is unavailable")
    minimum = Decimal(row["min_order_quantity"])
    step = Decimal(row["quantity_step"])
    if quantity < minimum:
        raise ValueError(f"Confirmed Bybit fill is below the {label} hedge minimum")
    steps = (quantity - minimum) / step
    if steps != steps.to_integral_value():
        raise ValueError(f"Confirmed Bybit fill does not map to the {label} hedge step")


def assert_batch_request_matches(
    batch_id: str,
    request: CreateExecutionBatchRequest,
) -> None:
    with connection() as db:
        assert_batch_request_matches_in_connection(db, batch_id, request)


def assert_batch_request_matches_in_connection(
    db: Connection,
    batch_id: str,
    request: CreateExecutionBatchRequest,
) -> None:
    batch = db.execute(
        """
        SELECT strategy_instance_id, account_id, strategy_key, direction
        FROM execution_batches
        WHERE id = ?
        """,
        (batch_id,),
    ).fetchone()
    legs = db.execute(
        """
        SELECT sequence, role, account_id, instrument_id, symbol, side,
               order_type, quantity, price
        FROM execution_batch_legs
        WHERE batch_id = ?
        """,
        (batch_id,),
    ).fetchall()

    if batch is None:
        raise HTTPException(status_code=409, detail="Existing execution batch is unavailable")

    default_account_id = request.account_id or request.legs[0].account_id
    batch_matches = (
        batch["strategy_instance_id"] == request.strategy_instance_id
        and batch["account_id"] == default_account_id
        and batch["strategy_key"] == request.strategy_key
        and batch["direction"] == request.direction
    )
    stored_legs = {row["role"]: row for row in legs}
    requested_roles = {leg.role for leg in request.legs}
    if not batch_matches or set(stored_legs) != requested_roles:
        raise_batch_idempotency_conflict()

    for sequence, leg in enumerate(request.legs, start=1):
        row = stored_legs[leg.role]
        requested_account_id = leg.account_id or default_account_id
        stored_price = Decimal(row["price"]) if row["price"] is not None else None
        leg_matches = (
            row["sequence"] == sequence
            and row["account_id"] == requested_account_id
            and row["instrument_id"] == leg.instrument_id
            and row["symbol"] == leg.symbol
            and row["side"] == leg.side
            and row["order_type"] == leg.order_type
            and Decimal(row["quantity"]) == leg.quantity
            and stored_price == leg.price
        )
        if not leg_matches:
            raise_batch_idempotency_conflict()


def raise_batch_idempotency_conflict() -> None:
    raise HTTPException(
        status_code=409,
        detail="Idempotency key is already used by a different execution batch payload",
    )


def update_batch_status(
    batch_id: str,
    status: str,
    *,
    failure_reason: str | None = None,
    requires_manual_intervention: bool = False,
) -> None:
    with connection() as db:
        updated_at = now_iso()
        db.execute(
            """
            UPDATE execution_batches
            SET status = ?, requires_manual_intervention = ?, failure_reason = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                int(requires_manual_intervention),
                failure_reason,
                updated_at,
                batch_id,
            ),
        )
        if status in LEASE_RELEASED_BATCH_STATUSES:
            db.execute(
                """
                UPDATE execution_batch_legs
                SET status = 'filled',
                    failure_reason = NULL,
                    updated_at = ?
                WHERE batch_id = ?
                  AND order_id IS NOT NULL
                  AND status IN (?, ?, ?, ?, ?)
                """,
                (
                    updated_at,
                    batch_id,
                    *UNCERTAIN_EXTERNAL_LEG_STATUSES,
                ),
            )
    _release_batch_claims_and_reservations_if_safe(batch_id, status)
    if status in RECORDED_TERMINAL_BATCH_STATUSES:
        # The funding orchestration drives its own batches and only ever calls
        # this function, never `_finish_batch`, so its trades reached a terminal
        # state without an execution record. The list page could project it
        # later, but until then the record detail answered 404 for a trade that
        # had already settled on the venue.
        _project_record_after_terminal(batch_id)


def _project_record_after_terminal(batch_id: str) -> None:
    from app.execution_records import sync_execution_record

    try:
        sync_execution_record(batch_id)
    except Exception:  # noqa: BLE001 - bookkeeping must never block a trade
        logger.exception("terminal execution record projection failed for %s", batch_id)


def update_leg_status(
    batch_id: str,
    role: str,
    status: str,
    *,
    order_id: str | None = None,
    failure_reason: str | None = None,
) -> None:
    with connection() as db:
        db.execute(
            """
            UPDATE execution_batch_legs
            SET status = ?,
                order_id = COALESCE(?, order_id),
                failure_reason = ?,
                updated_at = ?
            WHERE batch_id = ? AND role = ?
            """,
            (status, order_id, failure_reason, now_iso(), batch_id, role),
        )


def get_execution_batch(batch_id: str) -> ExecutionBatchResponse:
    with connection() as db:
        batch = db.execute(
            """
            SELECT id, idempotency_key, strategy_instance_id, account_id,
                   strategy_key, direction, status,
                   requires_manual_intervention, failure_reason, created_at, updated_at
            FROM execution_batches
            WHERE id = ?
            """,
            (batch_id,),
        ).fetchone()
        legs = db.execute(
            """
            SELECT role, account_id, order_id, status, failure_reason
            FROM execution_batch_legs
            WHERE batch_id = ?
            ORDER BY sequence
            """,
            (batch_id,),
        ).fetchall()

    if batch is None:
        raise HTTPException(status_code=404, detail="Execution batch not found")

    return ExecutionBatchResponse(
        batchId=batch["id"],
        idempotencyKey=batch["idempotency_key"],
        strategyInstanceId=batch["strategy_instance_id"],
        accountId=batch["account_id"],
        strategyKey=batch["strategy_key"],
        direction=batch["direction"],
        status=batch["status"],
        requiresManualIntervention=bool(batch["requires_manual_intervention"]),
        failureReason=batch["failure_reason"],
        createdAt=batch["created_at"],
        updatedAt=batch["updated_at"],
        legs=[
            BatchLegResponse(
                role=row["role"],
                accountId=row["account_id"],
                orderId=row["order_id"],
                status=row["status"],
                failureReason=row["failure_reason"],
            )
            for row in legs
        ],
    )
