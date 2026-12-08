from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

import app.cross_spread_synthetic_service as synthetic_service
from app.cross_spread_exit_schemas import (
    CrossSpreadExitPlanResponse,
    CrossSpreadMarketOpenRequest,
    ExitPlanStatus,
)
from app.cross_spread_limit_policy import CrossSpreadFokPrice
from app.cross_spread_order_intent import (
    LegacyMarketAction,
    SpreadDirection,
    SyntheticAction,
    build_close_intent,
    build_intent,
    build_open_intent,
    market_command_action,
)
from app.cross_spread_synthetic_service import _bybit_close_reduces_live_position
from app.execution_schemas import ExecutionBatchResponse
from app.schemas import BatchLegResponse

NOW = datetime(2026, 7, 25, tzinfo=UTC)


@pytest.fixture(autouse=True)
def synthetic_live_gate(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "live_trading_enabled", True)
    monkeypatch.setattr(synthetic_service, "assert_close_positions", lambda *_: None)
    monkeypatch.setattr(
        synthetic_service, "_bybit_close_reduces_live_position", lambda *_args: False
    )
    monkeypatch.setattr(
        synthetic_service, "assert_cross_spread_market_executable", lambda **_kwargs: None
    )
    monkeypatch.setattr(
        synthetic_service, "assert_cross_spread_native_trading_rules", lambda: None
    )
    monkeypatch.setattr(
        synthetic_service,
        "load_batch_fill_summaries",
        lambda *_args: {"bybit_leg": type("Fill", (), {"quantity": Decimal("1")})()},
    )


def test_close_uses_reduce_only_only_for_a_matching_live_net_position(monkeypatch):
    monkeypatch.setattr(synthetic_service, "assert_close_positions", lambda _: Decimal("2"))

    assert _bybit_close_reduces_live_position(exit_plan(), Decimal("1")) is True
    assert _bybit_close_reduces_live_position(exit_plan(), Decimal("3")) is False
    assert (
        _bybit_close_reduces_live_position(exit_plan(direction="SHORT_SPREAD"), Decimal("1"))
        is False
    )
    monkeypatch.setattr(synthetic_service, "assert_close_positions", lambda _: Decimal("0"))
    assert _bybit_close_reduces_live_position(exit_plan(), Decimal("1")) is False


def test_matching_live_net_close_submits_venue_enforced_reduce_only(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        synthetic_service, "_bybit_close_reduces_live_position", lambda *_args: True
    )
    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        lambda request, **kwargs: (
            captured.update(request=request, kwargs=kwargs)
            or batch_response("reduced-close", direction=request.action)
        ),
    )
    monkeypatch.setattr(synthetic_service, "mark_plan_closing", lambda *_args: None)
    monkeypatch.setattr(
        synthetic_service,
        "load_batch_fill_summaries",
        lambda *_args: {"bybit_leg": type("Fill", (), {"quantity": Decimal("1")})()},
    )
    monkeypatch.setattr(
        synthetic_service, "mark_plan_closed", lambda *_args: exit_plan(status="closed")
    )

    synthetic_service._close_claimed_plan(exit_plan(status="triggered"), execution_mode="market")

    assert captured["kwargs"]["bybit_reduce_only"] is True
    assert captured["kwargs"]["mt5_reduce_only"] is True
    assert captured["kwargs"]["allow_netting_close"] is False


def batch_response(
    batch_id: str,
    *,
    direction: str,
    status: str = "hedged",
) -> ExecutionBatchResponse:
    return ExecutionBatchResponse(
        batchId=batch_id,
        idempotencyKey=f"key:{batch_id}",
        strategyInstanceId="strategy_cross_venue_spread_instance_default",
        accountId="account_crypto_test",
        strategyKey="cross_venue_spread",
        direction=direction,
        status=status,
        requiresManualIntervention=status == "manual_intervention",
        failureReason=None,
        legs=[],
        createdAt=NOW,
        updatedAt=NOW,
    )


def exit_plan(
    *,
    direction: SpreadDirection = "LONG_SPREAD",
    trigger_reason: str | None = None,
    status: ExitPlanStatus = "active",
    close_batch_id: str | None = None,
) -> CrossSpreadExitPlanResponse:
    return CrossSpreadExitPlanResponse(
        planId="plan-1",
        strategyInstanceId="strategy_cross_venue_spread_instance_default",
        openBatchId="open-batch-1",
        closeBatchId=close_batch_id,
        direction=direction,
        quantityOz="1",
        mt5PositionId="778899",
        entrySpread="-2",
        takeProfitSpread="0",
        stopLossSpread="-3",
        status=status,
        triggerReason=trigger_reason,
        triggerSpread=None,
        createdAt=NOW,
        updatedAt=NOW,
        triggeredAt=None,
        closedAt=None,
    )


def fok_price() -> CrossSpreadFokPrice:
    return CrossSpreadFokPrice(
        direction="BUY_BYBIT_SELL_MT5",
        limit_spread=Decimal("-0.7"),
        executable_spread=Decimal("-0.8"),
        mt5_reference_price=Decimal("2501"),
        hedge_reserve=Decimal("0"),
        bybit_tick_size=Decimal("0.1"),
        raw_bybit_limit_price=Decimal("2500.3"),
        bybit_limit_price=Decimal("2500.3"),
        currently_executable=True,
    )


@pytest.mark.parametrize(
    ("action", "market_action", "direction", "is_open"),
    [
        ("OPEN_LONG_SPREAD", "OPEN_LONG", "LONG_SPREAD", True),
        ("CLOSE_LONG_SPREAD", "CLOSE_LONG", "LONG_SPREAD", False),
        ("OPEN_SHORT_SPREAD", "OPEN_SHORT", "SHORT_SPREAD", True),
        ("CLOSE_SHORT_SPREAD", "CLOSE_SHORT", "SHORT_SPREAD", False),
    ],
)
def test_all_four_business_actions_map_to_existing_market_commands(
    action: SyntheticAction,
    market_action: LegacyMarketAction,
    direction: SpreadDirection,
    is_open: bool,
) -> None:
    intent = build_intent(
        action,
        execution_type="market",
        trigger_reason="manual",
    )

    assert market_command_action(intent) == market_action
    assert intent.direction == direction
    assert intent.is_open is is_open


def test_open_and_close_factories_keep_action_execution_and_trigger_separate() -> None:
    open_intent = build_open_intent(
        "SHORT_SPREAD",
        "market",
        trigger_reason="strategy",
    )
    close_intent = build_close_intent(
        "SHORT_SPREAD",
        "limit",
        trigger_reason="stop_loss",
    )

    assert open_intent.action == "OPEN_SHORT_SPREAD"
    assert open_intent.execution_type == "MARKET"
    assert open_intent.trigger_reason == "STRATEGY"
    assert close_intent.action == "CLOSE_SHORT_SPREAD"
    assert close_intent.execution_type == "LIMIT"
    assert close_intent.trigger_reason == "STOP_LOSS"


def test_open_action_rejects_exit_only_trigger_reason() -> None:
    with pytest.raises(ValueError, match="cannot use trigger reason"):
        build_open_intent(
            "LONG_SPREAD",
            "market",
            trigger_reason="take_profit",
        )


def test_market_open_uses_normalized_intent_without_changing_legacy_action(
    monkeypatch,
) -> None:
    captured = {}
    plan = exit_plan()
    monkeypatch.setattr(
        synthetic_service.market_helpers,
        "_assert_open_execution_resolved",
        lambda: None,
    )
    monkeypatch.setattr(
        synthetic_service.market_helpers,
        "_create_exit_plan_for_open_batch",
        lambda *_args, **_kwargs: plan,
    )
    monkeypatch.setattr(synthetic_service, "find_plan_by_open_batch", lambda *_args: None)
    monkeypatch.setattr(
        synthetic_service,
        "configure_exit_plan_execution_modes",
        lambda *_args, **_kwargs: plan,
    )

    def fake_submit(request, **_kwargs):
        captured["request"] = request
        return batch_response("open-batch-1", direction=request.action)

    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        fake_submit,
    )

    result = synthetic_service.open_cross_spread_market(
        CrossSpreadMarketOpenRequest(
            direction="LONG_SPREAD",
            quantityOz="1",
            takeProfitSpread="0",
            stopLossSpread="-3",
            executionMode="market",
        )
    )

    assert captured["request"].action == "OPEN_LONG"
    assert result.order_intent is not None
    assert result.order_intent.action == "OPEN_LONG_SPREAD"
    assert result.order_intent.execution_type == "MARKET"
    assert result.order_intent.trigger_reason == "MANUAL"
    assert result.limit_execution is None
    assert result.exit_plan == plan


def test_market_open_reuses_existing_batch_by_client_idempotency_key(monkeypatch) -> None:
    from app.database import initialize_database

    initialize_database()
    plan = exit_plan()
    existing_batch = batch_response("open-batch-1", direction="OPEN_LONG")

    monkeypatch.setattr(
        synthetic_service,
        "find_batch_by_idempotency_key",
        lambda value: "open-batch-1" if value == "client-open-1" else None,
    )
    monkeypatch.setattr(
        synthetic_service,
        "get_execution_batch",
        lambda _batch_id: existing_batch,
    )
    monkeypatch.setattr(
        synthetic_service,
        "find_plan_by_open_batch",
        lambda _batch_id: plan,
    )
    monkeypatch.setattr(
        synthetic_service,
        "configure_exit_plan_execution_modes",
        lambda *_args, **_kwargs: plan,
    )
    monkeypatch.setattr(
        synthetic_service.market_helpers,
        "_assert_open_execution_resolved",
        lambda: pytest.fail("idempotent replay must not re-run acceptance gate"),
    )
    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        lambda *_args, **_kwargs: pytest.fail("idempotent replay must not submit again"),
    )

    result = synthetic_service.open_cross_spread_market(
        CrossSpreadMarketOpenRequest(
            idempotencyKey="client-open-1",
            direction="LONG_SPREAD",
            quantityOz="1",
            takeProfitSpread="0",
            stopLossSpread="-3",
            executionMode="market",
        )
    )

    assert result.execution_batch.batch_id == "open-batch-1"
    assert result.exit_plan == plan


def test_manual_close_and_take_profit_close_share_close_action(monkeypatch) -> None:
    submitted = []
    active_plan = exit_plan()
    take_profit_plan = exit_plan(trigger_reason="take_profit", status="triggered")

    def fake_submit(request, **kwargs):
        submitted.append((request, kwargs))
        return batch_response(f"close-batch-{len(submitted)}", direction=request.action)

    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        fake_submit,
    )
    monkeypatch.setattr(synthetic_service, "mark_plan_closing", lambda *_args: None)
    monkeypatch.setattr(
        synthetic_service,
        "mark_plan_closed",
        lambda *_args: exit_plan(status="closed"),
    )
    monkeypatch.setattr(synthetic_service, "get_exit_plan", lambda _plan_id: active_plan)
    monkeypatch.setattr(
        synthetic_service,
        "claim_exit_plan",
        lambda *_args, **_kwargs: exit_plan(
            trigger_reason="manual",
            status="triggered",
        ),
    )

    manual_result = synthetic_service.close_cross_spread_market(
        active_plan.plan_id,
        execution_mode="market",
        idempotency_key="client-close-submit-1",
    )
    take_profit_result = synthetic_service._close_claimed_plan(
        take_profit_plan,
        execution_mode="market",
    )

    assert [request.action for request, _kwargs in submitted] == [
        "CLOSE_LONG",
        "CLOSE_LONG",
    ]
    assert submitted[0][1]["idempotency_key"] == "client-close-submit-1"
    assert manual_result.order_intent is not None
    assert take_profit_result.order_intent is not None
    assert manual_result.order_intent.trigger_reason == "MANUAL"
    assert take_profit_result.order_intent.trigger_reason == "TAKE_PROFIT"
    assert manual_result.order_intent.action == "CLOSE_LONG_SPREAD"
    assert take_profit_result.order_intent.action == "CLOSE_LONG_SPREAD"


def test_partial_close_submits_only_the_requested_delta(monkeypatch) -> None:
    active = exit_plan().model_copy(update={"quantity_oz": Decimal("2")})
    triggered = active.model_copy(update={"status": "triggered"})
    residual = active.model_copy(update={"quantity_oz": Decimal("1")})
    captured = {}

    monkeypatch.setattr(synthetic_service, "get_exit_plan", lambda _plan_id: active)
    monkeypatch.setattr(
        synthetic_service,
        "claim_exit_plan",
        lambda *_args, **_kwargs: triggered,
    )
    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        lambda request, **kwargs: (
            captured.update(request=request, kwargs=kwargs)
            or batch_response("partial-close", direction=request.action)
        ),
    )
    monkeypatch.setattr(synthetic_service, "mark_plan_closing", lambda *_args: None)
    monkeypatch.setattr(
        synthetic_service,
        "mark_plan_closed",
        lambda *_args: residual,
    )

    result = synthetic_service.close_cross_spread_market(
        active.plan_id,
        execution_mode="market",
        quantity_oz=Decimal("1"),
    )

    assert captured["request"].quantity_oz == Decimal("1")
    assert captured["kwargs"]["allow_netting_close"] is True
    assert captured["kwargs"]["mt5_reduce_only"] is True
    assert captured["kwargs"]["mt5_position_id"] == "778899"
    assert result.exit_plan.quantity_oz == Decimal("1")
    assert result.exit_plan.status == "active"


@pytest.mark.parametrize("batch_prefix", ["", "instruction:"])
def test_manual_close_reuses_existing_close_batch_by_client_idempotency_key(
    monkeypatch, batch_prefix
) -> None:
    plan = exit_plan(status="closing", close_batch_id="close-batch-1")
    existing_batch = batch_response("close-batch-1", direction="CLOSE_LONG")
    existing_batch.idempotency_key = f"{batch_prefix}client-close-1"

    monkeypatch.setattr(synthetic_service, "get_exit_plan", lambda _plan_id: plan)
    monkeypatch.setattr(
        synthetic_service,
        "get_execution_batch",
        lambda _batch_id: existing_batch,
    )
    monkeypatch.setattr(
        synthetic_service,
        "claim_exit_plan",
        lambda *_args, **_kwargs: pytest.fail("idempotent replay must not reclaim plan"),
    )

    result = synthetic_service.close_cross_spread_market(
        plan.plan_id,
        execution_mode="market",
        idempotency_key="client-close-1",
    )

    assert result.execution_batch.batch_id == "close-batch-1"
    assert result.exit_plan == plan


def test_manual_close_recovers_a_failed_unsubmitted_exit_batch(monkeypatch) -> None:
    from app.database import initialize_database
    initialize_database()
    manual_plan = exit_plan(
        status="manual_intervention",
        close_batch_id="failed-close-1",
    )
    recovered_plan = exit_plan(
        trigger_reason="manual",
        status="triggered",
        close_batch_id="failed-close-1",
    )
    failed_batch = batch_response("failed-close-1", direction="CLOSE_LONG", status="failed")
    failed_batch.legs = [
        BatchLegResponse(
            role="bybit_leg",
            accountId="bybit-live-main",
            orderId="platform-order-rejected-before-venue",
            status="rejected",
            failureReason="Runtime environment is not live",
        ),
        BatchLegResponse(
            role="mt5_leg",
            accountId="mt5-live-main",
            orderId=None,
            status="pending",
            failureReason=None,
        ),
    ]
    captured = {}

    monkeypatch.setattr(synthetic_service, "get_exit_plan", lambda _plan_id: manual_plan)
    monkeypatch.setattr(
        synthetic_service,
        "get_execution_batch",
        lambda _batch_id: failed_batch,
    )
    monkeypatch.setattr(
        synthetic_service,
        "reclaim_manual_exit_plan",
        lambda *_args, **_kwargs: recovered_plan,
    )
    monkeypatch.setattr(
        synthetic_service,
        "_close_claimed_plan",
        lambda claimed, **kwargs: captured.update(plan=claimed, kwargs=kwargs) or "closed",
    )

    result = synthetic_service.close_cross_spread_market(
        manual_plan.plan_id,
        execution_mode="market",
    )

    assert result == "closed"
    assert captured["plan"] == recovered_plan
    assert captured["kwargs"]["idempotency_key"] == (
        "cross-spread-exit-recovery:plan-1:failed-close-1"
    )


@pytest.mark.parametrize("mode", ["market", "limit"])
@pytest.mark.parametrize("other_ticket", [False, True])
def test_close_exception_retains_only_its_exact_persisted_batch(monkeypatch, mode, other_ticket):
    from fastapi import HTTPException

    from app.cross_spread_exit_repository import claim_exit_plan, create_exit_plan, get_exit_plan
    from app.database import connection, initialize_database

    initialize_database()
    strategy = "strategy_cross_venue_spread_instance_default"
    with connection() as db:
        for identity, direction, status in (
            ("opening", "open", "hedged"),
            ("failed-close", "close", "failed"),
        ):
            db.execute(
                "INSERT INTO execution_batches(id,idempotency_key,strategy_instance_id,account_id,"
                "strategy_key,direction,status,created_at,updated_at) "
                "VALUES (?,?,?,'bybit-live-main','cross_venue_spread',?,?,?,?)",
                (identity, identity, strategy, direction, status, NOW.isoformat(), NOW.isoformat()),
            )
    plan = create_exit_plan(
        strategy_instance_id=strategy,
        open_batch_id="opening",
        direction="LONG_SPREAD",
        quantity_oz=Decimal("1"),
        mt5_position_id="778899",
        entry_spread=Decimal("-2"),
        take_profit_spread=None,
        stop_loss_spread=None,
    )
    plan = claim_exit_plan(plan.plan_id, trigger_reason="MANUAL", trigger_spread=None)
    assert plan is not None

    def rejected(request, **kwargs):
        parameters = {
            "action": request.action,
            "quantityOz": str(request.quantity_oz),
            "mt5PositionId": "another-ticket" if other_ticket else kwargs["mt5_position_id"],
            "mt5ReduceOnly": kwargs["mt5_reduce_only"],
        }
        with connection() as db:
            db.execute(
                "INSERT INTO strategy_runs(id,idempotency_key,strategy_instance_id,"
                "strategy_key,direction,"
                "status,execution_batch_id,action,requested_parameters_json,created_at,updated_at) "
                "VALUES ('close-intent',?,?,'cross_venue_spread','close','rejected',"
                "'failed-close','close',?,?,?)",
                (
                    kwargs["idempotency_key"],
                    strategy,
                    json.dumps(parameters),
                    NOW.isoformat(),
                    NOW.isoformat(),
                ),
            )
        raise HTTPException(409, "Available balance evidence is unavailable")

    monkeypatch.setattr(synthetic_service, "submit_cross_spread_market_command", rejected)
    monkeypatch.setattr(synthetic_service, "_submit_limit_batch", rejected)
    with pytest.raises(HTTPException, match="Available balance evidence"):
        synthetic_service._close_claimed_plan(
            plan,
            execution_mode=mode,
            limit_execution=fok_price() if mode == "limit" else None,
        )
    recovered = get_exit_plan(plan.plan_id)
    assert recovered.status == "manual_intervention"
    assert recovered.close_batch_id == (None if other_ticket else "failed-close")
    with connection() as db:
        assert db.execute("SELECT COUNT(*) FROM trade_commands").fetchone()[0] == 0


def test_limit_open_routes_only_to_fok_executor(monkeypatch) -> None:
    monkeypatch.setattr(synthetic_service, "cross_spread_open_balances_ready", lambda: True)
    captured = {}
    plan = exit_plan()
    pricing = fok_price()
    monkeypatch.setattr(
        synthetic_service.market_helpers,
        "_assert_open_execution_resolved",
        lambda: None,
    )
    monkeypatch.setattr(
        synthetic_service,
        "_prepare_limit_execution",
        lambda *_args, **_kwargs: pricing,
    )
    monkeypatch.setattr(
        synthetic_service,
        "submit_cross_spread_market_command",
        lambda *_args, **_kwargs: pytest.fail("Limit must not submit Market"),
    )
    monkeypatch.setattr(
        synthetic_service.market_helpers,
        "_create_exit_plan_for_open_batch",
        lambda *_args, **_kwargs: plan,
    )
    monkeypatch.setattr(synthetic_service, "find_plan_by_open_batch", lambda *_args: None)
    monkeypatch.setattr(
        synthetic_service,
        "configure_exit_plan_execution_modes",
        lambda *_args, **_kwargs: plan,
    )

    def fake_fok(request, **kwargs):
        captured["request"] = request
        captured["kwargs"] = kwargs
        return batch_response("fok-open-1", direction=request.action)

    monkeypatch.setattr(synthetic_service, "submit_cross_spread_fok_command", fake_fok)

    result = synthetic_service.open_cross_spread_market(
        CrossSpreadMarketOpenRequest(
            direction="LONG_SPREAD",
            quantityOz="1",
            takeProfitSpread="0",
            stopLossSpread="-3",
            executionMode="limit",
            limitSpread="-0.7",
        )
    )

    assert captured["request"].action == "OPEN_LONG"
    assert captured["kwargs"]["bybit_limit_price"] == Decimal("2500.3")
    assert result.order_intent is not None
    assert result.order_intent.execution_type == "LIMIT"
    assert result.limit_execution is not None
    assert result.limit_execution.time_in_force == "FOK"


def test_limit_request_requires_explicit_spread() -> None:
    with pytest.raises(ValidationError, match="limitSpread"):
        CrossSpreadMarketOpenRequest(
            direction="LONG_SPREAD",
            quantityOz="1",
            takeProfitSpread="0",
            stopLossSpread="-3",
            executionMode="limit",
        )


def test_market_open_request_allows_missing_take_profit_and_stop_loss() -> None:
    request = CrossSpreadMarketOpenRequest(
        direction="LONG_SPREAD",
        quantityOz="1",
        executionMode="market",
    )

    assert request.take_profit_spread is None
    assert request.stop_loss_spread is None
