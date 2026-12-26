import re
from decimal import Decimal
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app import runtime_transport
from app.account_read_service import get_pnl as read_pnl
from app.account_read_service import get_position as read_position
from app.auth import Principal, require_human_session, require_permission, require_principal
from app.catalog import (
    BETA_INSTANCE,
    beta_account_code,
    bind_beta_monitor,
    get_account,
    get_instrument,
    get_latest_balance,
    get_strategy_instance,
    list_accounts,
    list_instruments,
    list_nav_snapshots,
    list_positions,
    list_strategy_account_bindings,
    list_strategy_definitions,
    list_strategy_instances,
    list_strategy_management_overview,
    run_nav_snapshot,
)
from app.config import get_settings
from app.controlled_strategy_write_guard import reject_controlled_strategy_write_bypass
from app.schemas import (
    AccountResponse,
    BalanceSnapshotResponse,
    CreateStrategyRunRequest,
    InstrumentResponse,
    PnlResponse,
    PositionResponse,
    StrategyAccountBindingResponse,
    StrategyAccountSnapshotResponse,
    StrategyDefinitionResponse,
    StrategyInstanceResponse,
    StrategyManagementOverviewResponse,
    StrategyNavSnapshotResponse,
    StrategyPnlResponse,
    StrategyRunResponse,
    StrategyV1ReadinessResponse,
)
from app.strategies.instruction_service import (
    CreateStrategyInstructionRequest,
    create_instruction,
    get_instruction,
    get_instruction_by_idempotency,
    list_instructions,
)
from app.strategy_runs import create_strategy_run, list_strategy_runs
from app.v1_readiness import get_strategy_v1_readiness


class BetaMonitorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(pattern=r"^[\p{Han}a-zA-Z0-9 _-]{1,18}$")


def create_catalog_router(api_prefix: str) -> APIRouter:
    router = APIRouter()

    @router.get(
        f"{api_prefix}/strategies/definitions",
        response_model=list[StrategyDefinitionResponse],
        tags=["strategies"],
    )
    def strategies_definitions() -> list[StrategyDefinitionResponse]:
        return list_strategy_definitions()

    @router.get(
        f"{api_prefix}/strategies/instances",
        response_model=list[StrategyInstanceResponse],
        tags=["strategies"],
    )
    def strategies_instances() -> list[StrategyInstanceResponse]:
        return list_strategy_instances()

    @router.get(
        f"{api_prefix}/strategies/management-overview",
        response_model=list[StrategyManagementOverviewResponse],
        tags=["strategies"],
    )
    def strategy_management_overview() -> list[StrategyManagementOverviewResponse]:
        return list_strategy_management_overview()

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}",
        response_model=StrategyInstanceResponse,
        tags=["strategies"],
    )
    def strategy_instance(strategy_instance_id: str) -> StrategyInstanceResponse:
        return get_strategy_instance(strategy_instance_id)

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/accounts",
        response_model=list[StrategyAccountBindingResponse],
        tags=["strategies"],
    )
    def strategy_accounts(
        strategy_instance_id: str,
    ) -> list[StrategyAccountBindingResponse]:
        return list_strategy_account_bindings(strategy_instance_id)

    @router.post(
        f"{api_prefix}/strategies/instances/{BETA_INSTANCE}/accounts",
        response_model=StrategyAccountBindingResponse,
        tags=["strategies"],
        dependencies=[Depends(require_permission("settings.write"))],
    )
    def add_beta_account(
        payload: BetaMonitorRequest, request: Request,
        principal: Annotated[Principal, Depends(require_human_session)],
    ) -> StrategyAccountBindingResponse:
        code = beta_account_code(payload.name)
        settings = get_settings()
        if settings.live_trading_enabled:
            raise HTTPException(409, "实盘写入开启时不能绑定新账户")
        try:
            result = runtime_transport.post(
                f"{settings.runtime_base_url}/gateway/bybit-monitor",
                json={"name": payload.name}, timeout=245,
            )
            body = result.json()
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "本机终端未响应，请刷新账户列表后重试") from None
        if not isinstance(body, dict):
            raise HTTPException(502, "本机终端返回了无效结果")
        if not result.is_success:
            message = {
                "busy": "已有绑定窗口打开，请先完成或取消当前操作",
                "cancelled": "本次绑定已取消或超时",
            }.get(str(body.get("detail")), "请确认本机交易终端已启动，且实盘写入已关闭")
            raise HTTPException(409, message)
        account_id = body.get("accountId")
        if not isinstance(account_id, str) or not re.fullmatch(
            "bybit-beta-[0-9a-f]{32}", account_id
        ):
            raise HTTPException(502, "未取得有效的只读账户身份")
        return bind_beta_monitor(
            account_id, payload.name, code, user_id=principal.user_id,
            request_id=request.state.request_id,
        )

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/account-snapshot",
        response_model=StrategyAccountSnapshotResponse,
        tags=["strategies"],
    )
    def strategy_account_snapshot(
        strategy_instance_id: str,
        background_tasks: BackgroundTasks,
        account_id: str | None = Query(default=None, alias="accountId"),
        include_details: bool = Query(default=True, alias="includeDetails"),
    ) -> StrategyAccountSnapshotResponse:
        from app.strategy_management_projection import read_projection

        # A cached Beta snapshot can outlive the account's binding.
        if strategy_instance_id == BETA_INSTANCE:
            if not any(
                binding.status == "active"
                and (binding.account_id == account_id if account_id else binding.role == "primary")
                for binding in list_strategy_account_bindings(strategy_instance_id)
            ):
                raise HTTPException(404, "贝塔监控账户未绑定或已停用")
        return read_projection(
            strategy_instance_id,
            account_id=account_id,
            kind="detail" if include_details else "summary",
            background_tasks=background_tasks,
        )

    @router.post(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/runs",
        response_model=StrategyRunResponse,
        tags=["strategies"],
    )
    def create_run(
        strategy_instance_id: str,
        request: CreateStrategyRunRequest,
        http_request: Request,
    ) -> StrategyRunResponse:
        reject_controlled_strategy_write_bypass(strategy_instance_id)
        return create_strategy_run(
            strategy_instance_id,
            request,
            requested_by=require_principal(http_request).user_id,
        )

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/runs",
        response_model=list[StrategyRunResponse],
        tags=["strategies"],
    )
    def strategy_runs(strategy_instance_id: str) -> list[StrategyRunResponse]:
        return list_strategy_runs(strategy_instance_id)

    @router.post(
        f"{api_prefix}/strategies/{{strategy_instance_id}}/instructions", tags=["strategies"]
    )
    def create_strategy_instruction(
        strategy_instance_id: str,
        request: CreateStrategyInstructionRequest,
        http_request: Request,
    ) -> dict[str, object]:
        reject_controlled_strategy_write_bypass(strategy_instance_id)
        return create_instruction(
            strategy_instance_id, request, requested_by=require_principal(http_request).user_id
        )

    @router.get(
        f"{api_prefix}/strategies/{{strategy_instance_id}}/instructions", tags=["strategies"]
    )
    def strategy_instructions(strategy_instance_id: str) -> list[dict[str, object]]:
        return list_instructions(strategy_instance_id)

    @router.get(
        f"{api_prefix}/strategies/{{strategy_instance_id}}/instructions/by-idempotency/{{idempotency_key}}",
        tags=["strategies"],
    )
    def strategy_instruction_by_idempotency(
        strategy_instance_id: str, idempotency_key: str
    ) -> dict[str, object]:
        return get_instruction_by_idempotency(strategy_instance_id, idempotency_key)

    @router.get(f"{api_prefix}/strategy-instructions/{{instruction_id}}", tags=["strategies"])
    def strategy_instruction(instruction_id: str) -> dict[str, object]:
        return get_instruction(instruction_id)

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/v1-readiness",
        response_model=StrategyV1ReadinessResponse,
        tags=["strategies"],
    )
    def strategy_v1_readiness(
        strategy_instance_id: str,
    ) -> StrategyV1ReadinessResponse:
        return get_strategy_v1_readiness(strategy_instance_id)

    @router.get(
        f"{api_prefix}/accounts",
        response_model=list[AccountResponse],
        tags=["accounts"],
    )
    def accounts() -> list[AccountResponse]:
        return list_accounts()

    @router.get(
        f"{api_prefix}/accounts/{{account_id}}",
        response_model=AccountResponse,
        tags=["accounts"],
    )
    def account(account_id: str) -> AccountResponse:
        return get_account(account_id)

    @router.get(
        f"{api_prefix}/accounts/{{account_id}}/balances/latest",
        response_model=BalanceSnapshotResponse,
        tags=["accounts"],
    )
    def latest_balance(account_id: str) -> BalanceSnapshotResponse:
        return get_latest_balance(account_id)

    @router.get(
        f"{api_prefix}/accounts/{{account_id}}/positions",
        response_model=list[PositionResponse],
        tags=["accounts"],
    )
    def account_positions(account_id: str) -> list[PositionResponse]:
        rows = list_positions(account_id)
        return [
            PositionResponse(
                accountId=row["account_id"],
                instrumentId=row["instrument_id"],
                netQuantity=Decimal(row["net_quantity"]),
                averagePrice=(Decimal(row["average_price"]) if row["average_price"] else None),
            )
            for row in rows
        ]

    @router.get(
        f"{api_prefix}/accounts/{{account_id}}/positions/{{instrument_id}}",
        response_model=PositionResponse,
        tags=["accounts"],
    )
    def get_position(account_id: str, instrument_id: str) -> PositionResponse:
        return read_position(account_id, instrument_id)

    @router.get(
        f"{api_prefix}/accounts/{{account_id}}/pnl/{{instrument_id}}",
        response_model=PnlResponse,
        tags=["pnl"],
    )
    def get_pnl(account_id: str, instrument_id: str) -> PnlResponse:
        return read_pnl(account_id, instrument_id)

    @router.get(
        f"{api_prefix}/instruments",
        response_model=list[InstrumentResponse],
        tags=["instruments"],
    )
    def instruments() -> list[InstrumentResponse]:
        return list_instruments()

    @router.get(
        f"{api_prefix}/instruments/{{instrument_id}}",
        response_model=InstrumentResponse,
        tags=["instruments"],
    )
    def instrument(instrument_id: str) -> InstrumentResponse:
        return get_instrument(instrument_id)

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/pnl",
        response_model=StrategyPnlResponse,
        tags=["pnl"],
    )
    def strategy_pnl(strategy_instance_id: str) -> StrategyPnlResponse:
        from app.strategy_management_projection import read_projection

        return read_projection(strategy_instance_id)

    @router.get(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/nav-snapshots",
        response_model=list[StrategyNavSnapshotResponse],
        tags=["pnl"],
    )
    def strategy_nav_snapshots(
        strategy_instance_id: str,
    ) -> list[StrategyNavSnapshotResponse]:
        return list_nav_snapshots(strategy_instance_id)

    @router.post(
        f"{api_prefix}/strategies/instances/{{strategy_instance_id}}/nav-snapshots/run",
        response_model=StrategyNavSnapshotResponse,
        tags=["pnl"],
    )
    def run_strategy_nav_snapshot(
        strategy_instance_id: str,
    ) -> StrategyNavSnapshotResponse:
        return run_nav_snapshot(strategy_instance_id)

    return router
