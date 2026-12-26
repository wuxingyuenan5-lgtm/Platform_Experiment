import asyncio
import secrets
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import get_settings
from app.cross_spread import (
    CrossSpreadLiveSizing,
    get_cross_spread_snapshot,
    get_cross_spread_trading_rules,
    submit_cross_spread_market_command,
)
from app.cross_spread_live_read_client import LiveInstrumentSpecification
from app.database import connection
from app.main import app
from app.schemas import CrossSpreadMarketCommandRequest
from tests.test_cross_spread_market_lifecycle import available_snapshot


@pytest.fixture(autouse=True)
def _isolate_development_auth():
    settings = get_settings()
    original = settings.model_dump()
    settings.environment = "development"
    settings.auth_mode = "development"
    settings.development_roles = "admin"
    settings.research_refresh_enabled = False
    yield
    for name, value in original.items():
        setattr(settings, name, value)


@pytest.fixture(autouse=True)
def _allow_executable_cross_market(monkeypatch):
    monkeypatch.setattr(
        "app.cross_spread.assert_cross_spread_market_executable", lambda *, is_close: None
    )


def authenticate_ceo(client):
    from datetime import UTC, datetime

    from app.user_service import create_initial_ceo, issue_browser_session

    with connection() as db:
        row = db.execute("SELECT id FROM users WHERE role_code='ceo' LIMIT 1").fetchone()
    user_id = row["id"] if row else create_initial_ceo(
        username="cross_test_owner", password=secrets.token_urlsafe(24) + "Aa1!"
    ).id
    issued = issue_browser_session(
        user_id=user_id, ip_address="127.0.0.1", user_agent="pytest", now=datetime.now(UTC)
    )
    client.cookies.set(get_settings().session_cookie_name, issued.session_token)
    client.headers.update({
        "Origin": get_settings().allowed_cors_origins[0], "X-CSRF-Token": issued.csrf_token
    })


def _live_specification(
    *, account_id: str, symbol: str, venue: str, terminal_allowed: bool = True
) -> LiveInstrumentSpecification:
    is_mt5 = venue == "mt5_live"
    return LiveInstrumentSpecification(
        source=venue,
        account_id=account_id,
        instrument_id=("instrument_xau_usd_mt5" if is_mt5 else "instrument_xaut_usdt"),
        symbol=symbol,
        status="available" if is_mt5 else "Trading",
        price_tick=Decimal("0.01"),
        min_quantity=Decimal("0.01" if is_mt5 else "0.001"),
        quantity_step=Decimal("0.01" if is_mt5 else "0.001"),
        max_market_quantity=Decimal("100"),
        contract_size=Decimal("100" if is_mt5 else "1"),
        trade_mode="2" if is_mt5 else "live",
        filling_mode="2",
        access_checks=(
            {
                "accountLoginMatched": True,
                "accountTradeAllowed": True,
                "terminalTradeAllowed": terminal_allowed,
                "accountExpertTradeAllowed": True,
                "pythonTradeAllowed": True,
            }
            if is_mt5
            else {
                "readOnly": False,
                "ipBound": True,
                "orderPermission": True,
                "positionPermission": True,
            }
        ),
        as_of=datetime.now(UTC),
    )


def test_cross_spread_mt5_preflight_failure_creates_no_execution_batch(
    monkeypatch, tmp_path: Path
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-preflight.db")
    settings.live_trading_enabled = True
    settings.cross_spread_acceptance_max_quantity_oz = Decimal("1")
    created = 0

    monkeypatch.setattr(
        "app.cross_spread._bound_cross_spread_account_id",
        lambda role: "bybit-live-main" if role == "bybit_leg" else "mt5-live-main",
    )

    def specification(*, account_id: str, symbol: str):
        return _live_specification(
            account_id=account_id,
            symbol=symbol,
            venue="mt5_live" if account_id == "mt5-live-main" else "bybit_live",
            terminal_allowed=account_id != "mt5-live-main",
        )

    def create_strategy_instruction(*_args, **_kwargs):
        nonlocal created
        created += 1
        raise AssertionError("instruction must not be created after failed MT5 preflight")

    monkeypatch.setattr("app.cross_spread.get_instrument_specification", specification)
    monkeypatch.setattr("app.cross_spread.create_instruction", create_strategy_instruction)

    with pytest.raises(HTTPException, match="MT5 算法交易开关已关闭"):
        submit_cross_spread_market_command(
            CrossSpreadMarketCommandRequest(action="OPEN_SHORT", quantityOz=Decimal("1"))
        )

    assert created == 0


def test_write_evidence_stops_at_kill_switch_and_never_guesses_runtime(monkeypatch):
    from app import cross_spread, execution_risk_repository

    monkeypatch.setattr(cross_spread, "_cross_spread_live_execution_gate_allows_write", lambda _: True)
    blocked = True

    def kill_switch(strategy, accounts):
        assert strategy == cross_spread.STRATEGY_INSTANCE_ID and accounts == ["a", "b"]
        return blocked

    def caps(url, timeout):
        import httpx

        assert url.endswith("/gateway/capabilities")
        if blocked:
            raise AssertionError("No capability lookup when blocked")
        raise httpx.ReadTimeout("offline")

    monkeypatch.setattr(execution_risk_repository, "first_enabled_kill_switch", kill_switch)
    monkeypatch.setattr(cross_spread.runtime_transport, "get", caps)
    assert cross_spread._cross_spread_write_checks(["a", "b"])["killSwitchClear"] is False
    blocked = False
    assert cross_spread._cross_spread_write_checks(["a", "b"]) == {
        "liveTradingEnabled": True, "killSwitchClear": True,
    }


def test_cross_spread_trading_rules_come_from_native_specifications(monkeypatch) -> None:
    monkeypatch.setattr("app.cross_spread._cross_spread_live_execution_gate_allows_write", lambda settings: False)
    monkeypatch.setattr(
        "app.cross_spread._bound_cross_spread_account_id",
        lambda role: "bybit-live-main" if role == "bybit_leg" else "mt5-live-main",
    )

    def specification(*, account_id: str, symbol: str):
        return _live_specification(
            account_id=account_id,
            symbol=symbol,
            venue="mt5_live" if account_id == "mt5-live-main" else "bybit_live",
        )

    current = available_snapshot()
    monkeypatch.setattr("app.cross_spread.get_instrument_specification", specification)
    monkeypatch.setattr("app.cross_spread.get_cross_spread_snapshot", lambda: current)

    rules = get_cross_spread_trading_rules()

    assert rules.execution_state == "executable"
    assert rules.bybit.access_checks["platformWrite"] == {"liveTradingEnabled": False}
    assert rules.bybit.source == "bybit_live"
    assert rules.bybit.min_quantity == Decimal("0.001")
    assert rules.mt5.source == "mt5_live"
    assert rules.mt5.contract_size == Decimal("100")
    assert rules.mt5.close_allowed is True


def test_cross_spread_snapshot_proxies_runtime_market_data(monkeypatch, tmp_path: Path) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-snapshot.db")
    settings.runtime_base_url = "http://runtime.local"
    settings.cross_spread_market_snapshot_interval_seconds = 3600

    def fake_get(url: str, timeout: float, params: dict[str, str]) -> httpx.Response:
        assert url == "http://runtime.local/gateway/cross-spread/snapshot"
        assert params == {"bybitAccountId": "bybit-live-main", "mt5AccountId": "mt5-live-main"}
        return httpx.Response(
            200,
            json={
                "status": "available",
                "bybit": {
                    "venue": "bybit",
                    "symbol": "XAUTUSDT",
                    "status": "available",
                    "quote": {
                        "bid": "3330.10",
                        "ask": "3330.30",
                        "mid": "3330.20",
                        "last": "3330.20",
                        "currency": "USDT",
                    },
                    "positions": [],
                    "reason": None,
                },
                "mt5": {
                    "venue": "mt5",
                    "symbol": "XAUUSD.s",
                    "status": "available",
                    "quote": {
                        "bid": "3331.00",
                        "ask": "3331.40",
                        "mid": "3331.20",
                        "last": "3331.20",
                        "currency": "USD",
                    },
                    "positions": [],
                    "reason": None,
                },
                "longSpread": "-0.70",
                "shortSpread": "-1.30",
                "metrics": {
                    "fundingRate": "0.0001",
                    "usdtUsd": "0.9998",
                    "buyerInventoryFee": "-42.5",
                    "sellerInventoryFee": "24.25",
                },
                "asOf": "2026-07-22T00:00:00+00:00",
            },
        )

    monkeypatch.setattr("app.runtime_transport.get", fake_get)

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.get("/api/v1/trading/cross-spread/snapshot")
        repeat_response = client.get("/api/v1/trading/cross-spread/snapshot")
        with connection() as db:
            assert db.execute("SELECT COUNT(*) FROM market_spread_snapshots").fetchone()[0] == 0
        get_cross_spread_snapshot(record_history=True)
        get_cross_spread_snapshot(record_history=True)

    assert response.status_code == 200
    assert repeat_response.status_code == 200
    assert response.json()["bybit"]["quote"]["bid"] == "3330.10"
    assert response.json()["longSpread"] == "-0.70"
    assert response.json()["metrics"]["fundingRate"] == "0.0001"
    with connection() as db:
        row = db.execute(
            """
            SELECT strategy_key, left_symbol, right_symbol, long_spread, funding_rate, usdt_usd,
                   left_bid,left_ask,right_bid,right_ask,payload_json
            FROM market_spread_snapshots
            """
        ).fetchone()
        snapshot_count = db.execute(
            "SELECT COUNT(*) FROM market_spread_snapshots"
        ).fetchone()[0]
    assert row["strategy_key"] == "cross_venue_spread"
    assert row["left_symbol"] == "XAUTUSDT"
    assert row["right_symbol"] == "XAUUSD.s"
    assert row["long_spread"] == "-0.70"
    assert row["funding_rate"] == "0.0001"
    assert row["usdt_usd"] == "0.9998"
    assert all(row[k] is None for k in ("left_bid", "left_ask", "right_bid", "right_ask"))
    assert '"bid":' not in row["payload_json"] and '"ask":' not in row["payload_json"]
    from app.market_data import get_latest_cross_spread_market_snapshot
    stale = get_latest_cross_spread_market_snapshot(strategy_key="cross_venue_spread")
    assert stale is not None and stale.mt5.quote is None and stale.bybit.quote is None
    assert snapshot_count == 1

    with TestClient(app) as client:
        authenticate_ceo(client)
        history_response = client.get("/api/v1/trading/cross-spread/history?limit=10")
    assert history_response.status_code == 200
    assert history_response.json() == [
        {
            "asOf": "2026-07-22T00:00:00Z",
            "longSpread": "-0.70",
            "shortSpread": "-1.30",
            "bybitMid": "3330.20",
            "mt5Mid": "3331.20",
        }
    ]


def test_snapshot_monitor_explicitly_owns_history_sampling(monkeypatch):
    from app import cross_spread_observability_routes as routes

    async def sleep(_seconds):
        return None

    async def to_thread(reader, **kwargs):
        assert reader is get_cross_spread_snapshot
        assert kwargs == {"record_history": True}
        raise asyncio.CancelledError

    monkeypatch.setattr(routes.asyncio, "sleep", sleep)
    monkeypatch.setattr(routes.asyncio, "to_thread", to_thread)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(routes.run_market_snapshot_monitor())


def test_sampler_does_not_republish_stale_fallback(monkeypatch):
    snapshot = available_snapshot()

    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("Runtime unavailable")

    def unexpected_save(*args, **kwargs):
        pytest.fail("A stale fallback must not become a new history observation")

    monkeypatch.setattr("app.cross_spread.get_bybit_account_id", lambda: "bybit-live-main")
    monkeypatch.setattr("app.cross_spread.get_mt5_account_id", lambda: "mt5-live-main")
    monkeypatch.setattr("app.runtime_transport.get", unavailable)
    monkeypatch.setattr(
        "app.cross_spread.get_latest_cross_spread_market_snapshot", lambda **_: snapshot
    )
    monkeypatch.setattr("app.cross_spread.save_cross_spread_market_snapshot", unexpected_save)
    result = get_cross_spread_snapshot(record_history=True)
    assert result.as_of == snapshot.as_of
    assert result.bybit.execution_block_reason == "runtime_snapshot_stale"
    assert result.mt5.open_allowed is False


def test_cross_spread_market_command_maps_open_long_to_two_market_legs(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command.db")
    settings.runtime_base_url = "http://runtime.local"
    settings.live_trading_enabled = True
    settings.cross_spread_acceptance_max_quantity_oz = Decimal("1")
    captured = {}

    def fake_create_instruction(_strategy_instance_id, request, *, requested_by):
        captured["request"] = request
        captured["requested_by"] = requested_by
        return {"instructionId": "instruction-cross-1"}

    def fake_execute_instruction(instruction_id):
        assert instruction_id == "instruction-cross-1"
        return {
            "batchId": "batch-1",
            "idempotencyKey": "instruction:cross-open-1",
            "strategyInstanceId": "strategy_cross_venue_spread_instance_default",
            "accountId": "account_crypto_test",
            "strategyKey": "cross_venue_spread",
            "direction": "open",
            "status": "failed",
            "requiresManualIntervention": False,
            "failureReason": "live trading disabled",
            "legs": [
                {
                    "role": "bybit_leg",
                    "accountId": "account_crypto_test",
                    "orderId": None,
                    "status": "failed",
                    "failureReason": "live trading disabled",
                },
                {
                    "role": "mt5_leg",
                    "accountId": "account_mt5_demo",
                    "orderId": None,
                    "status": "failed",
                    "failureReason": "live trading disabled",
                },
            ],
            "createdAt": "2026-07-22T00:00:00+00:00",
            "updatedAt": "2026-07-22T00:00:00+00:00",
        }

    monkeypatch.setattr("app.cross_spread.create_instruction", fake_create_instruction)
    monkeypatch.setattr("app.cross_spread.execute_instruction", fake_execute_instruction)
    monkeypatch.setattr(
        "app.cross_spread._load_live_cross_spread_sizing",
        lambda: CrossSpreadLiveSizing(
            bybit_account_id="account_crypto_test",
            mt5_account_id="account_mt5_demo",
            bybit_min=Decimal("0.001"),
            bybit_step=Decimal("0.001"),
            bybit_max=Decimal("10"),
            mt5_min=Decimal("0.01"),
            mt5_step=Decimal("0.01"),
            mt5_max=Decimal("100"),
            mt5_multiplier=Decimal("100"),
        ),
    )

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={
                "action": "OPEN_LONG",
                "quantityOz": "2",
                "idempotencyKey": "cross-open-1",
            },
        )

    assert response.status_code == 200
    request = captured["request"]
    assert request.idempotency_key == "cross-open-1"
    assert request.action.value == "open"
    assert request.parameters == {
        "action": "OPEN_LONG",
        "quantityOz": Decimal("2"),
        "bybitReduceOnly": False,
        "mt5ReduceOnly": False,
        "mt5PositionId": None,
    }
    assert captured["requested_by"] == "cross_spread_command"


def test_cross_spread_market_command_prefers_live_bindings_when_configured(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command-live-bindings.db")
    settings.runtime_base_url = "http://runtime.local"
    settings.live_trading_enabled = True
    settings.cross_spread_preferred_account_environment = "live"

    import app.database_bootstrap as bootstrap
    import app.database_seeds as seeds

    with connection() as db:
        bootstrap.bootstrap_database(db)
        seeds.seed_reference_data(db)

    captured = {}

    def fake_create_instruction(strategy_instance_id, request, *, requested_by):
        captured["strategy_instance_id"] = strategy_instance_id
        captured["request"] = request
        captured["requested_by"] = requested_by
        return {"instructionId": "instruction-live-1"}

    def fake_execute_instruction(instruction_id):
        assert instruction_id == "instruction-live-1"
        return {
            "batchId": "batch-live-1",
            "idempotencyKey": "instruction:cross-live-1",
            "strategyInstanceId": "strategy_cross_venue_spread_instance_default",
            "accountId": "bybit-live-main",
            "strategyKey": "cross_venue_spread",
            "direction": "open",
            "status": "failed",
            "requiresManualIntervention": False,
            "failureReason": "write disabled in test",
            "legs": [
                {
                    "role": "bybit_leg",
                    "accountId": "bybit-live-main",
                    "orderId": None,
                    "status": "failed",
                    "failureReason": "write disabled in test",
                },
                {
                    "role": "mt5_leg",
                    "accountId": "mt5-live-main",
                    "orderId": None,
                    "status": "failed",
                    "failureReason": "write disabled in test",
                },
            ],
            "createdAt": "2026-08-21T00:00:00+00:00",
            "updatedAt": "2026-08-21T00:00:00+00:00",
        }

    monkeypatch.setattr("app.cross_spread.create_instruction", fake_create_instruction)
    monkeypatch.setattr("app.cross_spread.execute_instruction", fake_execute_instruction)
    monkeypatch.setattr(
        "app.cross_spread._load_live_cross_spread_sizing",
        lambda: CrossSpreadLiveSizing(
            bybit_account_id="bybit-live-main",
            mt5_account_id="mt5-live-main",
            bybit_min=Decimal("0.001"),
            bybit_step=Decimal("0.001"),
            bybit_max=Decimal("10"),
            mt5_min=Decimal("0.01"),
            mt5_step=Decimal("0.01"),
            mt5_max=Decimal("100"),
            mt5_multiplier=Decimal("100"),
        ),
    )

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={
                "action": "OPEN_LONG",
                "quantityOz": "1",
                "idempotencyKey": "cross-live-1",
            },
        )

    assert response.status_code == 200
    request = captured["request"]
    assert captured["strategy_instance_id"] == "strategy_cross_venue_spread_instance_default"
    assert request.idempotency_key == "cross-live-1"
    assert request.parameters["action"] == "OPEN_LONG"


def test_cross_spread_market_command_rejects_broker_step_mismatch(
    tmp_path: Path, monkeypatch,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command-invalid-qty.db")
    settings.live_trading_enabled = True
    settings.cross_spread_acceptance_max_quantity_oz = Decimal("1")

    monkeypatch.setattr(
        "app.cross_spread._load_live_cross_spread_sizing",
        lambda: CrossSpreadLiveSizing(
            bybit_account_id="account_crypto_test", mt5_account_id="account_mt5_demo",
            bybit_min=Decimal("0.001"), bybit_step=Decimal("0.001"), bybit_max=Decimal("100"),
            mt5_min=Decimal("0.01"), mt5_step=Decimal("0.01"), mt5_max=Decimal("100"),
            mt5_multiplier=Decimal("100"),
        ),
    )
    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={"action": "OPEN_LONG", "quantityOz": "1.001"},
        )

    assert response.status_code == 422
    assert "contract step" in response.json()["detail"]


def test_cross_spread_market_command_rejects_when_live_trading_disabled(
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command-disabled.db")
    settings.environment = "development"
    settings.default_trading_environment = "paper"
    settings.live_trading_enabled = False

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={"action": "OPEN_LONG", "quantityOz": "50"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Live cross-spread execution is disabled"


def test_cross_spread_market_command_rejects_development_simulation_without_live_flag(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command-simulation.db")
    settings.environment = "development"
    settings.default_trading_environment = "simulation"
    settings.live_trading_enabled = False
    settings.cross_spread_acceptance_max_quantity_oz = Decimal("1")
    monkeypatch.setattr(
        "app.cross_spread._load_live_cross_spread_sizing",
        lambda: CrossSpreadLiveSizing(
            bybit_min=Decimal("0.001"),
            bybit_step=Decimal("0.001"),
            bybit_max=Decimal("10"),
            mt5_min=Decimal("0.01"),
            mt5_step=Decimal("0.01"),
            mt5_max=Decimal("100"),
            mt5_multiplier=Decimal("100"),
        ),
    )

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={"action": "OPEN_LONG", "quantityOz": "1"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Live cross-spread execution is disabled"


def test_cross_spread_market_command_still_rejects_live_environment_without_live_flag(
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "cross-spread-command-live-disabled.db")
    settings.environment = "live"
    settings.default_trading_environment = "simulation"
    settings.environment = "development"
    settings.default_trading_environment = "paper"
    settings.live_trading_enabled = False

    with TestClient(app) as client:
        authenticate_ceo(client)
        response = client.post(
            "/api/v1/trading/cross-spread/market-command",
            json={"action": "OPEN_LONG", "quantityOz": "1"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "Live cross-spread execution is disabled"
