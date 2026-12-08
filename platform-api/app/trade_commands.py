from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException

from app.database import connection
from app.execution_steps import StepRecorder
from app.order_execution_intents import get_order_execution_intent
from app.runtime_contracts import CrossSpreadGuardV1
from app.schemas import CreateOrderRequest, CreateTradeCommandRequest, TradeCommandResponse
from app.trade_command_execution import submit_trade_command_order
from app.trading import decimal_text


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def validate_trade_command_catalog(request: CreateTradeCommandRequest) -> None:
    with connection() as db:
        strategy = db.execute(
            """
            SELECT si.id, si.status AS instance_status, sd.strategy_key, sd.v1_scope
            FROM strategy_instances si
            JOIN strategy_definitions sd ON sd.id = si.strategy_definition_id
            WHERE si.id = ?
            """,
            (request.strategy_instance_id,),
        ).fetchone()
        if strategy is None:
            raise HTTPException(status_code=404, detail="Strategy instance not found")
        if strategy["instance_status"] != "active" or strategy["v1_scope"] != "closed_loop":
            raise HTTPException(status_code=422, detail="Strategy instance is not runnable")

        binding = db.execute(
            """
            SELECT sab.id
            FROM strategy_account_bindings sab
            JOIN accounts a ON a.id = sab.account_id
            WHERE sab.strategy_instance_id = ?
              AND sab.account_id = ?
              AND sab.status = 'active'
              AND sab.capability = 'trade_and_read'
              AND (
                    a.status = 'active'
                    OR (
                        a.status = 'paused'
                        AND a.environment IN ('simulation', 'testnet', 'demo')
                    )
                  )
            """,
            (request.strategy_instance_id, request.account_id),
        ).fetchone()
        if binding is None:
            raise HTTPException(
                status_code=403,
                detail="Account is not write-capable for this strategy instance",
            )

        instrument = db.execute(
            """
            SELECT i.id
            FROM instruments i
            JOIN contract_specifications cs ON cs.instrument_id = i.id
            WHERE i.id = ?
            LIMIT 1
            """,
            (request.instrument_id,),
        ).fetchone()
        if instrument is None:
            raise HTTPException(
                status_code=422,
                detail="Instrument or contract specification is unavailable",
            )


def create_trade_command(
    request: CreateTradeCommandRequest,
    *,
    recorder: StepRecorder | None = None,
) -> TradeCommandResponse:
    existing = find_trade_command_by_idempotency_key(request.idempotency_key)
    if existing is not None:
        assert_trade_command_request_matches(existing, request)
        return trade_command_from_row(existing)

    validate_trade_command_catalog(request)
    trade_command_id = str(uuid4())
    created_at = now_iso()
    with connection() as db:
        cursor = db.execute(
            """
            INSERT OR IGNORE INTO trade_commands (
                id, idempotency_key, strategy_instance_id, account_id, instrument_id,
                command_type, side, order_type, quantity, price, status, created_at, updated_at,
                symbol
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade_command_id,
                request.idempotency_key,
                request.strategy_instance_id,
                request.account_id,
                request.instrument_id,
                "create_order",
                request.side,
                request.order_type,
                decimal_text(request.quantity),
                decimal_text(request.price) if request.price is not None else None,
                "accepted",
                created_at,
                created_at,
                request.symbol,
            ),
        )
        if cursor.rowcount == 0:
            row = find_trade_command_by_idempotency_key(
                request.idempotency_key,
                db=db,
            )
            if row is None:
                raise HTTPException(status_code=409, detail="Trade command claim failed")
            assert_trade_command_request_matches(row, request)
            return trade_command_from_row(row)

        db.execute(
            """
            INSERT INTO risk_decisions (id, subject_type, subject_id, decision, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                "trade_command",
                trade_command_id,
                "approved",
                "phase2_catalog_and_safety_check",
                created_at,
            ),
        )
        db.execute(
            """
            INSERT INTO audit_events (
                id, event_type, subject_type, subject_id, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid4()),
                "trade_command_created",
                "trade_command",
                trade_command_id,
                "{}",
                created_at,
            ),
        )

    return _submit_claimed_command(request, trade_command_id, recorder=recorder)


def retry_unsubmitted_trade_command(request: CreateTradeCommandRequest) -> TradeCommandResponse:
    """Explicit recovery only: reuse a rejected command with no allocated order.

    Orders are persisted before Runtime dispatch. An order in any state, or a
    command already being processed, makes this path unavailable.
    """
    validate_trade_command_catalog(request)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = find_trade_command_by_idempotency_key(request.idempotency_key, db=db)
        if row is None:
            raise HTTPException(409, "Recovery requires the original rejected command")
        assert_trade_command_request_matches(row, request)
        if row["status"] != "rejected" or row["order_id"] is not None:
            raise HTTPException(409, "Command may have reached the venue; reconcile before retry")
        db.execute(
            "UPDATE trade_commands SET status='accepted',updated_at=? WHERE id=?",
            (now_iso(), row["id"]),
        )
        db.execute(
            "INSERT INTO audit_events(id,event_type,subject_type,subject_id,"
            "details_json,created_at) "
            "VALUES (?,'unsubmitted_command_reclaimed','trade_command',?,'{}',?)",
            (str(uuid4()), row["id"], now_iso()),
        )
        command_id = row["id"]
    return _submit_claimed_command(request, command_id)


def _submit_claimed_command(
    request: CreateTradeCommandRequest,
    trade_command_id: str,
    *,
    recorder: StepRecorder | None = None,
) -> TradeCommandResponse:
    intent = get_order_execution_intent(request.idempotency_key)
    cross_spread_guard = None
    # Cross instructions create per-leg command keys as
    # ``instruction:<key>:<role>`` while strategy_runs stores ``<key>``.
    # Resolve the immutable plan using the exact base key and attach the guard
    # only to the Bybit chase leg; MT5 must never receive it.
    if request.strategy_instance_id and request.idempotency_key.endswith(":bybit_leg"):
        instruction_key = request.idempotency_key.removeprefix("instruction:").rsplit(":", 1)[0]
        with connection() as db:
            plan_row = db.execute(
                "SELECT execution_plan_json FROM strategy_runs "
                "WHERE strategy_instance_id=? AND idempotency_key=? "
                "ORDER BY created_at DESC LIMIT 1",
                (request.strategy_instance_id, instruction_key),
            ).fetchone()
        if plan_row and plan_row["execution_plan_json"]:
            import json
            plan = json.loads(plan_row["execution_plan_json"])
            raw_guard = plan.get("cross_spread_guard")
            if raw_guard is not None:
                if intent.execution_policy == "post_only_chase":
                    cross_spread_guard = CrossSpreadGuardV1.model_validate(raw_guard)
    try:
        order = submit_trade_command_order(
            CreateOrderRequest(
                accountId=request.account_id,
                instrumentId=request.instrument_id,
                symbol=request.symbol,
                side=request.side,
                orderType=request.order_type,
                quantity=request.quantity,
                price=request.price,
            ),
            strategy_instance_id=request.strategy_instance_id,
            command_id=trade_command_id,
            reduce_only=intent.reduce_only,
            position_id=intent.position_id,
            execution_policy=intent.execution_policy,
            cross_spread_guard=cross_spread_guard,
            recorder=(
                recorder.child(command_id=trade_command_id) if recorder is not None else None
            ),
        )
    except HTTPException:
        _synchronize_dispatch_failure(trade_command_id, fallback="rejected")
        raise
    except Exception:
        _synchronize_dispatch_failure(trade_command_id, fallback="failed")
        raise

    update_trade_command_status(trade_command_id, order.status)
    return get_trade_command(trade_command_id)


def _synchronize_dispatch_failure(trade_command_id: str, *, fallback: str) -> None:
    # Once an order exists its evidence owns the outcome. Transport/contract
    # errors must not turn an uncertain order into a definitively rejected command.
    with connection() as db:
        db.execute(
            "UPDATE trade_commands SET status=COALESCE("
            "(SELECT status FROM orders WHERE command_id=?), ?), updated_at=? WHERE id=?",
            (trade_command_id, fallback, now_iso(), trade_command_id),
        )


def assert_trade_command_request_matches(row, request: CreateTradeCommandRequest) -> None:
    stored_price = Decimal(row["price"]) if row["price"] is not None else None
    matches = (
        row["strategy_instance_id"] == request.strategy_instance_id
        and row["account_id"] == request.account_id
        and row["instrument_id"] == request.instrument_id
        and row["symbol"] == request.symbol
        and row["side"] == request.side
        and row["order_type"] == request.order_type
        and Decimal(row["quantity"]) == request.quantity
        and stored_price == request.price
    )
    if not matches:
        raise HTTPException(
            status_code=409,
            detail="Idempotency key is already used by a different trade command payload",
        )


def get_trade_command(trade_command_id: str) -> TradeCommandResponse:
    row = find_trade_command(trade_command_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Trade command not found")
    return trade_command_from_row(row)


def find_trade_command(trade_command_id: str):
    with connection() as db:
        return db.execute(
            trade_command_query("tc.id = ?"),
            (trade_command_id,),
        ).fetchone()


def find_trade_command_by_idempotency_key(idempotency_key: str, *, db=None):
    query = trade_command_query("tc.idempotency_key = ?")
    if db is not None:
        return db.execute(query, (idempotency_key,)).fetchone()
    with connection() as local_db:
        return local_db.execute(query, (idempotency_key,)).fetchone()


def trade_command_query(where_clause: str) -> str:
    return f"""
        SELECT tc.id, tc.idempotency_key, tc.strategy_instance_id, tc.account_id,
               tc.instrument_id, tc.symbol, tc.side, tc.order_type, tc.quantity, tc.price,
               tc.status, tc.created_at, tc.updated_at, o.id AS order_id
        FROM trade_commands tc
        LEFT JOIN orders o ON o.command_id = tc.id
        WHERE {where_clause}
    """


def update_trade_command_status(trade_command_id: str, status: str) -> None:
    with connection() as db:
        db.execute(
            "UPDATE trade_commands SET status = ?, updated_at = ? WHERE id = ?",
            (status, now_iso(), trade_command_id),
        )


def trade_command_from_row(row) -> TradeCommandResponse:
    return TradeCommandResponse(
        tradeCommandId=row["id"],
        idempotencyKey=row["idempotency_key"],
        strategyInstanceId=row["strategy_instance_id"],
        accountId=row["account_id"],
        instrumentId=row["instrument_id"],
        platformOrderId=row["order_id"],
        status=row["status"],
        createdAt=row["created_at"],
        updatedAt=row["updated_at"],
    )
