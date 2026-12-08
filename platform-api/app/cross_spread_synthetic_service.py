from __future__ import annotations

import asyncio
import json
from decimal import Decimal

from fastapi import HTTPException

from app import cross_spread_exit_service as market_helpers
from app import monitor_health
from app.config import get_settings
from app.cross_spread import (
    STRATEGY_INSTANCE_ID,
    assert_cross_spread_live_execution_enabled,
    assert_cross_spread_market_executable,
    assert_cross_spread_native_trading_rules,
    cross_spread_open_balances_ready,
    get_cross_spread_snapshot,
    submit_cross_spread_market_command,
)
from app.cross_spread_exit_policy import (
    evaluate_exit_threshold,
    select_executable_close_spread,
)
from app.cross_spread_exit_repository import (
    claim_exit_plan,
    configure_exit_plan_execution_modes,
    find_close_batch,
    find_plan_by_open_batch,
    get_exit_plan,
    has_accepted_missing_external_order_difference,
    has_close_instruction,
    list_exit_plans,
    load_batch_fill_summaries,
    mark_plan_closed,
    mark_plan_closing,
    mark_plan_manual_intervention,
    reclaim_manual_exit_plan,
    release_exit_plan_claim,
)
from app.cross_spread_exit_schemas import (
    CrossSpreadCloseResult,
    CrossSpreadExitEvaluationResponse,
    CrossSpreadExitPlanResponse,
    CrossSpreadLimitExecutionResponse,
    CrossSpreadMarketOpenRequest,
    CrossSpreadOpenResult,
    CrossSpreadOrderIntentResponse,
    CrossSpreadPendingOpenTriggerResponse,
    LimitStrategy,
)
from app.cross_spread_limit_execution import (
    get_bybit_catalog_tick_size,
    submit_cross_spread_fok_command,
    submit_cross_spread_postonly_command,
)
from app.cross_spread_limit_policy import (
    CrossSpreadFokPrice,
    derive_cross_spread_fok_price,
)
from app.cross_spread_open_trigger_repository import (
    claim_open_trigger,
    create_open_trigger,
    finish_open_trigger,
    find_open_trigger_by_idempotency,
    list_pending_open_triggers,
)
from app.cross_spread_order_intent import (
    SyntheticOrderIntent,
    build_close_intent,
    build_open_intent,
    command_action,
)
from app.cross_spread_position_reconciliation import assert_close_positions
from app.execution_batches import find_batch_by_idempotency_key, get_execution_batch
from app.schemas import CrossSpreadMarketCommandRequest


def open_cross_spread_market(request: CrossSpreadMarketOpenRequest) -> CrossSpreadOpenResult:
    intent = build_open_intent(
        request.direction,
        request.execution_mode,
        trigger_reason="MANUAL",
    )
    recovered = _recover_open_by_idempotency(request, intent)
    if recovered is not None:
        return recovered
    market_helpers._assert_open_execution_resolved()
    limit_execution = _prepare_limit_execution(intent, request.limit_spread, allow_unmet=True)
    if (
        intent.execution_type != "MARKET"
        and limit_execution is not None
        and (
            not limit_execution.currently_executable
            or not cross_spread_open_balances_ready()
        )
    ):
        key = request.idempotency_key or (
            f"open-trigger:{request.direction}:{request.quantity_oz}:"
            f"{request.limit_spread}:{request.limit_strategy}"
        )
        pending = create_open_trigger(
            idempotency_key=key,
            direction=request.direction,
            quantity_oz=str(request.quantity_oz),
            limit_spread=str(request.limit_spread),
            limit_strategy=request.limit_strategy,
            request_json=request.model_dump_json(by_alias=True),
        )
        return CrossSpreadOpenResult(
            executionBatch=None,
            orderIntent=_intent_response(intent),
            limitExecution=_limit_response(limit_execution, request.limit_strategy),
            exitPlan=None,
            pendingTrigger=CrossSpreadPendingOpenTriggerResponse(
                triggerId=pending["id"],
                direction=request.direction,
                quantityOz=request.quantity_oz,
                limitSpread=limit_execution.limit_spread,
                limitStrategy=request.limit_strategy,
                status="pending",
                createdAt=pending["created_at"],
            ),
        )
    return _dispatch_open(request, intent, limit_execution)


def _dispatch_open(
    request: CrossSpreadMarketOpenRequest,
    intent: SyntheticOrderIntent,
    limit_execution: CrossSpreadFokPrice | None,
) -> CrossSpreadOpenResult:
    command_request = CrossSpreadMarketCommandRequest(
        action=command_action(intent),
        quantityOz=request.quantity_oz,
    )
    try:
        if intent.execution_type == "MARKET":
            batch = submit_cross_spread_market_command(
                command_request,
                idempotency_key=request.idempotency_key,
            )
        else:
            assert limit_execution is not None
            batch = _submit_limit_batch(
                command_request,
                limit_strategy=request.limit_strategy,
                bybit_limit_price=limit_execution.bybit_limit_price,
                max_adverse_spread=request.max_adverse_spread,
                target_spread=limit_execution.limit_spread,
                idempotency_key=request.idempotency_key,
            )
    except HTTPException as exc:
        if not request.idempotency_key or not 400 <= exc.status_code < 500:
            raise
        batch_id = find_batch_by_idempotency_key(f"instruction:{request.idempotency_key}")
        if batch_id is None:
            raise
        batch = get_execution_batch(batch_id)
        if batch.status != "failed" or batch.strategy_instance_id != STRATEGY_INSTANCE_ID:
            raise

    return _open_result_from_batch(
        batch,
        request=request,
        intent=intent,
        limit_execution=limit_execution,
    )


def _open_result_from_batch(
    batch,
    *,
    request: CrossSpreadMarketOpenRequest,
    intent: SyntheticOrderIntent,
    limit_execution: CrossSpreadFokPrice | None,
) -> CrossSpreadOpenResult:
    if batch.status != "hedged":
        handled = market_helpers._handle_definitive_open_failure(batch)
        return CrossSpreadOpenResult(
            executionBatch=handled,
            orderIntent=_intent_response(intent),
            limitExecution=_limit_response(limit_execution, request.limit_strategy),
            exitPlan=None,
        )

    try:
        plan = find_plan_by_open_batch(batch.batch_id) or (
            market_helpers._create_exit_plan_for_open_batch(
                batch.batch_id,
                direction=request.direction,
                take_profit_spread=request.take_profit_spread,
                stop_loss_spread=request.stop_loss_spread,
                take_profit_max_adverse_spread=request.take_profit_max_adverse_spread,
                stop_loss_max_adverse_spread=request.stop_loss_max_adverse_spread,
            )
        )
        plan = _configure_open_plan(plan, request)
    except HTTPException as exc:
        market_helpers.update_batch_status(
            batch.batch_id,
            "manual_intervention",
            failure_reason=f"Exit plan creation failed: {exc.detail}",
            requires_manual_intervention=True,
        )
        return CrossSpreadOpenResult(
            executionBatch=get_execution_batch(batch.batch_id),
            orderIntent=_intent_response(intent),
            limitExecution=_limit_response(limit_execution, request.limit_strategy),
            exitPlan=None,
        )
    return CrossSpreadOpenResult(
        executionBatch=batch,
        orderIntent=_intent_response(intent),
        limitExecution=_limit_response(limit_execution, request.limit_strategy),
        exitPlan=plan,
    )


def close_cross_spread_market(
    plan_id: str,
    *,
    execution_mode: str,
    limit_spread: Decimal | None = None,
    limit_strategy: LimitStrategy = "fok",
    idempotency_key: str | None = None,
    quantity_oz: Decimal | None = None,
    max_adverse_spread: Decimal = Decimal("0"),
) -> CrossSpreadCloseResult:
    current_plan = get_exit_plan(plan_id)
    close_quantity = quantity_oz or current_plan.quantity_oz
    if close_quantity > current_plan.quantity_oz:
        raise HTTPException(
            status_code=422,
            detail="Close quantity exceeds remaining group quantity",
        )
    if current_plan.status == "closed":
        completed = (
            get_execution_batch(current_plan.close_batch_id)
            if current_plan.close_batch_id is not None
            else None
        )
        if completed is None or completed.status != "hedged":
            raise HTTPException(409, "Exit plan is already closed by venue reconciliation")
        # Reading a completed result needs neither fresh quotes nor new execution gates.
        return CrossSpreadCloseResult(
            executionBatch=completed,
            orderIntent=_intent_response(
                build_close_intent(
                    current_plan.direction,
                    execution_mode,
                    trigger_reason=current_plan.trigger_reason or "MANUAL",
                )
            ),
            exitPlan=current_plan,
        )
    if (
        idempotency_key is not None
        and current_plan.close_batch_id is not None
        and get_execution_batch(current_plan.close_batch_id).idempotency_key
        in {idempotency_key, f"instruction:{idempotency_key}"}
        and not (
            current_plan.status == "manual_intervention"
            and any(
                leg.role == "bybit_leg" and leg.status == "filled"
                for leg in get_execution_batch(current_plan.close_batch_id).legs
            )
        )
    ):
        return CrossSpreadCloseResult(
            executionBatch=get_execution_batch(current_plan.close_batch_id),
            orderIntent=_intent_response(
                build_close_intent(
                    current_plan.direction,
                    execution_mode,
                    trigger_reason=current_plan.trigger_reason or "MANUAL",
                )
            ),
            limitExecution=_limit_response(
                _prepare_limit_execution(
                    build_close_intent(
                        current_plan.direction,
                        execution_mode,
                        trigger_reason=current_plan.trigger_reason or "MANUAL",
                    ),
                    limit_spread,
                ),
                limit_strategy,
            ),
            exitPlan=current_plan,
        )
    assert_cross_spread_live_execution_enabled()
    intent = build_close_intent(
        current_plan.direction,
        execution_mode,
        trigger_reason="MANUAL",
    )
    limit_execution = _prepare_limit_execution(intent, limit_spread)
    if current_plan.status == "manual_intervention":
        previous_batch_id = current_plan.close_batch_id
        previous_batch = get_execution_batch(previous_batch_id) if previous_batch_id else None
        if previous_batch_id is not None:
            from app.database import connection

            with connection() as db:
                unlinked = db.execute(
                    "SELECT 1 FROM execution_batch_legs l "
                    "JOIN execution_batches b ON b.id=l.batch_id "
                    "JOIN trade_commands c ON c.idempotency_key=b.idempotency_key || ':' || l.role "
                    "LEFT JOIN orders o ON o.command_id=c.id WHERE b.id=? AND l.order_id IS NULL "
                    "AND (c.status!='rejected' OR o.id IS NOT NULL) LIMIT 1",
                    (previous_batch_id,),
                ).fetchone()
            if unlinked:
                raise HTTPException(409, "An unlinked close command requires reconciliation")
        if previous_batch is not None and any(
            leg.role == "bybit_leg" and leg.status == "filled" for leg in previous_batch.legs
        ):
            from app.cross_spread_close_recovery import recover_unsubmitted_mt5_close

            if execution_mode != "market":
                raise HTTPException(
                    409, "Bybit already filled; finish the remaining MT5 close at market"
                )
            batch, updated = recover_unsubmitted_mt5_close(current_plan, close_quantity)
            return CrossSpreadCloseResult(
                executionBatch=batch,
                orderIntent=_intent_response(intent),
                exitPlan=updated,
            )
        assert_cross_spread_market_executable(is_close=True)
        assert_cross_spread_native_trading_rules()
        retryable_leg_statuses = {"pending", "blocked", "failed", "rejected", "result_unknown"}
        if previous_batch is not None and (
            previous_batch.status not in {"failed", "manual_intervention"}
            or any(
                # A platform order id is allocated before the Runtime accepts a
                # command.  A terminal ``rejected`` result carries no fill and is
                # therefore safe to recover; an id on any other leg state may
                # represent venue acknowledgement and must remain non-retryable.
                leg.status not in retryable_leg_statuses
                or (
                    leg.status == "result_unknown"
                    and (
                        leg.order_id is None
                        or not has_accepted_missing_external_order_difference(leg.order_id)
                    )
                )
                or (leg.order_id is not None and leg.status not in {"rejected", "result_unknown"})
                for leg in previous_batch.legs
            )
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Manual intervention close cannot be retried because the prior "
                    "batch may have reached an external venue"
                ),
            )
        claimed = reclaim_manual_exit_plan(
            plan_id,
            expected_close_batch_id=previous_batch_id,
        )
        if previous_batch_id is not None:
            idempotency_key = f"cross-spread-exit-recovery:{plan_id}:{previous_batch_id}"
    else:
        assert_cross_spread_market_executable(is_close=True)
        assert_cross_spread_native_trading_rules()
        claimed = claim_exit_plan(
            plan_id,
            trigger_reason="manual",
            trigger_spread=None,
        )
    if claimed is None:
        current = get_exit_plan(plan_id)
        if current.status == "closed" and current.close_batch_id is not None:
            completed_intent = build_close_intent(
                current.direction,
                execution_mode,
                trigger_reason=current.trigger_reason or "MANUAL",
            )
            return CrossSpreadCloseResult(
                executionBatch=get_execution_batch(current.close_batch_id),
                orderIntent=_intent_response(completed_intent),
                limitExecution=_limit_response(limit_execution, limit_strategy),
                exitPlan=current,
            )
        raise HTTPException(status_code=409, detail="Exit plan is not active")
    close_kwargs = {
        "execution_mode": execution_mode,
        "limit_strategy": limit_strategy,
        "limit_execution": limit_execution,
        "quantity_oz": close_quantity,
        "max_adverse_spread": max_adverse_spread,
    }
    if idempotency_key is not None:
        close_kwargs["idempotency_key"] = idempotency_key
    return _close_claimed_plan(claimed, **close_kwargs)


def _recover_open_by_idempotency(
    request: CrossSpreadMarketOpenRequest,
    intent: SyntheticOrderIntent,
) -> CrossSpreadOpenResult | None:
    if request.idempotency_key is None:
        return None
    trigger = find_open_trigger_by_idempotency(request.idempotency_key)
    if trigger is not None and trigger["execution_batch_id"] is None:
        if trigger["status"] == "failed":
            raise HTTPException(409, trigger["failure_reason"] or "Cross-spread opening failed")
        return CrossSpreadOpenResult(
            orderIntent=_intent_response(intent),
            pendingTrigger=CrossSpreadPendingOpenTriggerResponse(
                triggerId=trigger["id"],
                direction=trigger["direction"],
                quantityOz=trigger["quantity_oz"],
                limitSpread=trigger["limit_spread"],
                limitStrategy=trigger["limit_strategy"],
                status=trigger["status"],
                createdAt=trigger["created_at"],
            ),
        )
    existing_batch_id = (
        trigger["execution_batch_id"]
        if trigger is not None
        else find_batch_by_idempotency_key(f"instruction:{request.idempotency_key}")
        or find_batch_by_idempotency_key(request.idempotency_key)
    )
    if existing_batch_id is None:
        return None
    batch = get_execution_batch(existing_batch_id)
    if batch.status not in {"hedged", "completed", "failed"}:
        raise HTTPException(409, f"Original cross-spread opening is unresolved ({batch.status})")
    return _open_result_from_batch(
        batch,
        request=request,
        intent=intent,
        limit_execution=None,
    )


def _configure_open_plan(
    plan: CrossSpreadExitPlanResponse,
    request: CrossSpreadMarketOpenRequest,
) -> CrossSpreadExitPlanResponse:
    return configure_exit_plan_execution_modes(
        plan.plan_id,
        take_profit_execution_mode=request.take_profit_execution_mode,
        stop_loss_execution_mode=request.stop_loss_execution_mode,
        take_profit_limit_strategy=request.take_profit_limit_strategy,
        stop_loss_limit_strategy=request.stop_loss_limit_strategy,
        take_profit_max_adverse_spread=request.take_profit_max_adverse_spread,
        stop_loss_max_adverse_spread=request.stop_loss_max_adverse_spread,
    )


def evaluate_cross_spread_exit_plans() -> CrossSpreadExitEvaluationResponse:
    settings = get_settings()
    if not settings.live_trading_enabled:
        return CrossSpreadExitEvaluationResponse(
            evaluatedCount=0,
            triggeredCount=0,
            skippedReason="Live cross-spread execution is disabled",
        )

    _evaluate_pending_open_triggers()
    active = list_exit_plans(status="active")
    if not active:
        return CrossSpreadExitEvaluationResponse(
            evaluatedCount=0,
            triggeredCount=0,
            skippedReason=None,
        )

    snapshot = get_cross_spread_snapshot()
    if snapshot.status != "available" or not (
        snapshot.bybit.close_allowed and snapshot.mt5.close_allowed
    ):
        return CrossSpreadExitEvaluationResponse(
            evaluatedCount=len(active),
            triggeredCount=0,
            skippedReason=(
                "Cross-spread exit is monitor-only because both venues are not executable"
            ),
        )
    # The MT5 boundary guard is separate from the manual close capability:
    # during the configured pre/post session window a user may still submit a
    # deliberate open or close, while the background TP/SL monitor must remain
    # idle.  Older snapshots without the guard field retain their legacy test
    # semantics; current Runtime responses always include it.
    if (
        snapshot.mt5.automatic_exit_guard_minutes is not None
        and not snapshot.mt5.automatic_exit_allowed
    ):
        return CrossSpreadExitEvaluationResponse(
            evaluatedCount=len(active),
            triggeredCount=0,
            skippedReason=(
                "Cross-spread automatic TP/SL is paused: "
                f"{snapshot.mt5.automatic_exit_block_reason or 'MT5 session boundary guard'}"
            ),
        )

    try:
        assert_cross_spread_native_trading_rules()
    except HTTPException as exc:
        return CrossSpreadExitEvaluationResponse(
            evaluatedCount=len(active),
            triggeredCount=0,
            skippedReason=f"Native venue trading rules block execution: {exc.detail}",
        )

    triggered_count = 0
    for plan in active:
        close_spread = select_executable_close_spread(
            plan.direction,
            long_spread=snapshot.long_spread,
            short_spread=snapshot.short_spread,
        )
        if close_spread is None:
            continue
        trigger_reason = evaluate_exit_threshold(
            plan.direction,
            close_spread=close_spread,
            take_profit_spread=plan.take_profit_spread,
            stop_loss_spread=plan.stop_loss_spread,
        )
        if trigger_reason is None:
            continue
        claimed = claim_exit_plan(
            plan.plan_id,
            trigger_reason=trigger_reason,
            trigger_spread=close_spread,
        )
        if claimed is None:
            continue
        triggered_count += 1
        try:
            _close_claimed_plan_for_trigger(claimed)
        except Exception:
            current = get_exit_plan(plan.plan_id)
            if current.status != "active":
                mark_plan_manual_intervention(plan.plan_id, close_batch_id=None)

    return CrossSpreadExitEvaluationResponse(
        evaluatedCount=len(active),
        triggeredCount=triggered_count,
        skippedReason=None,
    )


async def run_cross_spread_exit_monitor() -> None:
    settings = get_settings()
    print(
        f"[exit-monitor] started, interval={settings.cross_spread_exit_monitor_interval_seconds}s",
        flush=True,
    )
    while True:
        monitor_health.begin("cross_exit")
        try:
            await asyncio.to_thread(evaluate_cross_spread_exit_plans)
            monitor_health.finish("cross_exit")
        except Exception as exc:
            monitor_health.finish("cross_exit", type(exc).__name__)
        await asyncio.sleep(settings.cross_spread_exit_monitor_interval_seconds)


def _close_claimed_plan_for_trigger(
    plan: CrossSpreadExitPlanResponse,
) -> CrossSpreadCloseResult:
    trigger_reason = (plan.trigger_reason or "").strip().lower()
    if trigger_reason == "take_profit":
        execution_mode = plan.take_profit_execution_mode
        limit_strategy = plan.take_profit_limit_strategy
    elif trigger_reason == "stop_loss":
        execution_mode = plan.stop_loss_execution_mode
        limit_strategy = plan.stop_loss_limit_strategy
    else:
        raise HTTPException(status_code=409, detail="Claimed exit plan has no TP/SL trigger")

    intent = build_close_intent(
        plan.direction,
        execution_mode,
        trigger_reason=trigger_reason,
    )
    try:
        limit_execution = _prepare_limit_execution(
            intent,
            plan.trigger_spread if execution_mode == "limit" else None,
        )
    except Exception:
        if execution_mode == "limit":
            release_exit_plan_claim(plan.plan_id)
        raise
    return _close_claimed_plan(
        plan,
        execution_mode=execution_mode,
        limit_strategy=limit_strategy,
        limit_execution=limit_execution,
    )


def _close_claimed_plan(
    plan: CrossSpreadExitPlanResponse,
    *,
    execution_mode: str,
    limit_strategy: LimitStrategy = "fok",
    limit_execution: CrossSpreadFokPrice | None = None,
    idempotency_key: str | None = None,
    quantity_oz: Decimal | None = None,
    max_adverse_spread: Decimal = Decimal("0"),
) -> CrossSpreadCloseResult:
    intent = build_close_intent(
        plan.direction,
        execution_mode,
        trigger_reason=plan.trigger_reason or "MANUAL",
    )
    if intent.execution_type == "LIMIT" and limit_execution is None:
        raise HTTPException(status_code=422, detail="Limit close requires prepared pricing")
    close_quantity = quantity_oz or plan.quantity_oz
    if close_quantity > plan.quantity_oz:
        raise HTTPException(
            status_code=422,
            detail="Close quantity exceeds remaining group quantity",
        )
    command_request = CrossSpreadMarketCommandRequest(
        action=command_action(intent),
        quantityOz=close_quantity,
    )
    command_key = idempotency_key or (
        f"cross-spread-exit:{plan.plan_id}:{plan.quantity_oz}:{close_quantity}"
        if intent.execution_type == "MARKET"
        else _limit_exit_idempotency_key(plan, limit_strategy)
    )
    try:
        bybit_reduce_only = _bybit_close_reduces_live_position(plan, close_quantity)
    except Exception:
        mark_plan_manual_intervention(plan.plan_id, close_batch_id=plan.close_batch_id)
        raise
    try:
        if intent.execution_type == "MARKET":
            batch = submit_cross_spread_market_command(
                command_request,
                idempotency_key=command_key,
                bybit_reduce_only=bybit_reduce_only,
                mt5_reduce_only=True,
                mt5_position_id=plan.mt5_position_id,
                allow_netting_close=not bybit_reduce_only,
            )
        else:
            assert limit_execution is not None
            batch = _submit_limit_batch(
                command_request,
                limit_strategy=limit_strategy,
                bybit_limit_price=limit_execution.bybit_limit_price,
                max_adverse_spread=(
                    plan.take_profit_max_adverse_spread
                    if plan.trigger_reason == "take_profit"
                    else plan.stop_loss_max_adverse_spread
                    if plan.trigger_reason == "stop_loss"
                    else max_adverse_spread
                ),
                target_spread=limit_execution.limit_spread,
                idempotency_key=command_key,
                bybit_reduce_only=bybit_reduce_only,
                mt5_reduce_only=True,
                mt5_position_id=plan.mt5_position_id,
                allow_netting_close=not bybit_reduce_only,
            )
    except Exception:
        close_batch_id = find_close_batch(plan, command_key, close_quantity)
        if close_batch_id is None and not has_close_instruction(
            plan.strategy_instance_id, command_key
        ):
            # Plan normalization can reject a deterministic preflight before the
            # instruction and batch exist. In that case nothing reached Runtime,
            # so keep the position group retryable instead of fabricating a
            # manual-intervention order.
            release_exit_plan_claim(plan.plan_id)
        else:
            mark_plan_manual_intervention(plan.plan_id, close_batch_id=close_batch_id)
        raise

    if (
        intent.execution_type == "LIMIT"
        and batch.status == "failed"
        and not load_batch_fill_summaries(batch.batch_id)
    ):
        updated = release_exit_plan_claim(plan.plan_id)
        return CrossSpreadCloseResult(
            executionBatch=batch,
            orderIntent=_intent_response(intent),
            limitExecution=_limit_response(limit_execution, limit_strategy),
            exitPlan=updated,
        )

    mark_plan_closing(plan.plan_id, batch.batch_id)
    if batch.status == "hedged":
        summaries = load_batch_fill_summaries(batch.batch_id)
        executed_quantity = summaries["bybit_leg"].quantity
        updated = mark_plan_closed(plan.plan_id, batch.batch_id, executed_quantity)
    else:
        updated = mark_plan_manual_intervention(
            plan.plan_id,
            close_batch_id=batch.batch_id,
        )
    return CrossSpreadCloseResult(
        executionBatch=batch,
        orderIntent=_intent_response(intent),
        limitExecution=_limit_response(limit_execution, limit_strategy),
        exitPlan=updated,
    )


def _bybit_close_reduces_live_position(
    plan: CrossSpreadExitPlanResponse, close_quantity: Decimal
) -> bool:
    """Use the same verified observation for drift checks and reduce-only choice."""
    net_quantity = assert_close_positions(plan)
    return (
        net_quantity >= close_quantity
        if plan.direction == "LONG_SPREAD"
        else net_quantity <= -close_quantity
    )


def _submit_limit_batch(
    command_request: CrossSpreadMarketCommandRequest,
    *,
    limit_strategy: LimitStrategy,
    bybit_limit_price: Decimal,
    idempotency_key: str | None = None,
    bybit_reduce_only: bool = False,
    mt5_reduce_only: bool = False,
    mt5_position_id: str | None = None,
    allow_netting_close: bool = False,
    target_spread: Decimal | None = None,
    max_adverse_spread: Decimal = Decimal("0"),
):
    if limit_strategy == "market":
        return submit_cross_spread_market_command(
            command_request,
            idempotency_key=idempotency_key,
            bybit_reduce_only=bybit_reduce_only,
            mt5_reduce_only=mt5_reduce_only,
            mt5_position_id=mt5_position_id,
            allow_netting_close=allow_netting_close,
        )
    submitter = (
        submit_cross_spread_fok_command
        if limit_strategy == "fok"
        else submit_cross_spread_postonly_command
    )
    return submitter(
        command_request,
        bybit_limit_price=bybit_limit_price,
        target_spread=target_spread,
        max_adverse_spread=max_adverse_spread,
        idempotency_key=idempotency_key,
        bybit_reduce_only=bybit_reduce_only,
        mt5_reduce_only=mt5_reduce_only,
        mt5_position_id=mt5_position_id,
        allow_netting_close=allow_netting_close,
    )


def _limit_exit_idempotency_key(
    plan: CrossSpreadExitPlanResponse,
    limit_strategy: LimitStrategy,
) -> str:
    if plan.triggered_at is None:
        raise HTTPException(status_code=409, detail="Limit exit claim timestamp is unavailable")
    return f"cross-spread-{limit_strategy}-exit:{plan.plan_id}:{plan.triggered_at.isoformat()}"


def _fok_exit_idempotency_key(plan: CrossSpreadExitPlanResponse) -> str:
    return _limit_exit_idempotency_key(plan, "fok")


def _prepare_limit_execution(
    intent: SyntheticOrderIntent,
    limit_spread: Decimal | None,
    *,
    allow_unmet: bool = False,
) -> CrossSpreadFokPrice | None:
    if intent.execution_type == "MARKET":
        return None
    if limit_spread is None:
        raise HTTPException(status_code=422, detail="Limit execution requires limitSpread")
    snapshot = get_cross_spread_snapshot()
    if (
        snapshot.status != "available"
        or not (
            (snapshot.bybit.close_allowed and snapshot.mt5.close_allowed)
            if intent.is_close
            else (snapshot.bybit.open_allowed and snapshot.mt5.open_allowed)
        )
        or snapshot.bybit.quote is None
        or snapshot.mt5.quote is None
    ):
        raise HTTPException(
            status_code=503,
            detail="Executable cross-spread quotes are unavailable",
        )
    reserve = get_settings().cross_spread_limit_hedge_reserve_price
    if reserve < 0:
        raise HTTPException(
            status_code=423,
            detail="Cross-spread Limit hedge reserve is invalid",
        )
    try:
        pricing = derive_cross_spread_fok_price(
            command_action(intent),
            limit_spread=limit_spread,
            bybit_bid=snapshot.bybit.quote.bid,
            bybit_ask=snapshot.bybit.quote.ask,
            mt5_bid=snapshot.mt5.quote.bid,
            mt5_ask=snapshot.mt5.quote.ask,
            bybit_tick_size=get_bybit_catalog_tick_size(),
            hedge_reserve=reserve,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not pricing.currently_executable and not allow_unmet:
        comparison = "at least" if pricing.direction == "SELL_BYBIT_BUY_MT5" else "at most"
        raise HTTPException(
            status_code=409,
            detail=(
                f"Current executable spread is {pricing.executable_spread} USDT; "
                f"the {pricing.direction} limit requires a spread {comparison} "
                f"{pricing.limit_spread} USDT. No order was submitted."
            ),
        )
    return pricing


def _evaluate_pending_open_triggers() -> None:
    for row in list_pending_open_triggers():
        try:
            request = CrossSpreadMarketOpenRequest.model_validate(json.loads(row["request_json"]))
            intent = build_open_intent(
                request.direction, request.execution_mode, trigger_reason="STRATEGY"
            )
            if not cross_spread_open_balances_ready():
                continue
            try:
                pricing = _prepare_limit_execution(intent, request.limit_spread, allow_unmet=True)
            except HTTPException as exc:
                if exc.status_code == 503:
                    # No executable snapshot yet; the original trigger is still pending.
                    continue
                raise
            if (
                pricing is None
                or not pricing.currently_executable
                or not claim_open_trigger(row["id"])
            ):
                continue
            try:
                triggered_request = request.model_copy(
                    update={"idempotency_key": f"{row['idempotency_key']}:triggered"}
                )
                result = _recover_open_by_idempotency(triggered_request, intent)
                if result is None:
                    market_helpers._assert_open_execution_resolved()
                    result = _dispatch_open(triggered_request, intent, pricing)
                finish_open_trigger(
                    row["id"],
                    execution_batch_id=(
                        result.execution_batch.batch_id if result.execution_batch else None
                    ),
                )
            except Exception as exc:
                finish_open_trigger(row["id"], failure_reason=str(exc))
        except Exception as exc:
            finish_open_trigger(row["id"], failure_reason=str(exc))


def _intent_response(intent: SyntheticOrderIntent) -> CrossSpreadOrderIntentResponse:
    return CrossSpreadOrderIntentResponse(
        action=intent.action,
        executionType=intent.execution_type,
        triggerReason=intent.trigger_reason,
        direction=intent.direction,
        isOpen=intent.is_open,
    )


def _limit_response(
    pricing: CrossSpreadFokPrice | None,
    limit_strategy: LimitStrategy,
) -> CrossSpreadLimitExecutionResponse | None:
    if pricing is None:
        return None
    return CrossSpreadLimitExecutionResponse(
        direction=pricing.direction,
        limitStrategy=limit_strategy,
        limitSpread=pricing.limit_spread,
        executableSpread=pricing.executable_spread,
        mt5ReferencePrice=pricing.mt5_reference_price,
        hedgeReserve=pricing.hedge_reserve,
        bybitTickSize=pricing.bybit_tick_size,
        rawBybitLimitPrice=pricing.raw_bybit_limit_price,
        bybitLimitPrice=pricing.bybit_limit_price,
        currentlyExecutable=pricing.currently_executable,
        timeInForce=(
            "FOK"
            if limit_strategy == "fok"
            else "Market"
            if limit_strategy == "market"
            else "PostOnly"
        ),
    )
