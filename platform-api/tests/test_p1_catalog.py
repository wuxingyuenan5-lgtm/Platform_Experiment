from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import connection
from app.main import app


def test_seeded_strategy_account_and_instrument_catalog(tmp_path: Path) -> None:
    get_settings().database_path = str(tmp_path / "catalog.db")

    with TestClient(app) as client:
        strategies = client.get("/api/v1/strategies/definitions")
        assert strategies.status_code == 200
        body = strategies.json()
        assert len(body) == 6
        closed_loop = {item["strategyKey"] for item in body if item["v1Scope"] == "closed_loop"}
        assert closed_loop == {"funding_arbitrage", "cross_venue_spread"}

        instances = client.get("/api/v1/strategies/instances")
        assert instances.status_code == 200
        assert len(instances.json()) == 6

        overview = client.get("/api/v1/strategies/management-overview")
        assert overview.status_code == 200
        overview_body = overview.json()
        assert [item["deskKey"] for item in overview_body] == [
            "funding",
            "crossSpread",
            "domesticOverseas",
            "dip",
            "shortLineTraderL",
            "shortLineTraderW",
        ]
        assert {item["strategyKey"] for item in overview_body} == {
            "funding_arbitrage",
            "cross_venue_spread",
            "home_abroad_spread",
            "bottom_fishing",
            "short_term_l",
            "short_term_w",
        }
        by_desk = {item["deskKey"]: item for item in overview_body}
        assert by_desk["funding"]["activeCapability"] == "trade_and_read"
        assert by_desk["crossSpread"]["activeCapability"] == "trade_and_read"
        assert by_desk["domesticOverseas"]["operatingStatus"] == "paused"
        assert by_desk["dip"]["operatingStatus"] == "active"
        assert by_desk["shortLineTraderL"]["operatingStatus"] == "active"
        assert by_desk["shortLineTraderW"]["operatingStatus"] == "active"
        assert by_desk["dip"]["executionReadiness"] is None
        assert by_desk["shortLineTraderL"]["executionReadiness"] is None
        assert by_desk["shortLineTraderW"]["executionReadiness"] is None
        assert by_desk["dip"]["primaryAccountDataQualityState"] == "waiting_initial_sync"
        assert by_desk["funding"]["primaryAccountCode"] == "BYBIT-LIVE-MAIN"
        assert by_desk["crossSpread"]["primaryAccountCode"] == "BYBIT-LIVE-MAIN / MT5-LIVE-MAIN"
        assert by_desk["crossSpread"]["primaryAccountStatus"] == "active"
        assert by_desk["shortLineTraderL"]["primaryAccountCode"] == "MT5-SHORT-TERM-A"
        assert by_desk["shortLineTraderW"]["activeCapability"] == "unbound"
        assert by_desk["dip"]["operatingStatus"] == "active"
        assert by_desk["dip"]["latestRunStatus"] is None
        assert by_desk["dip"]["latestRunAt"] is None
        assert all("credentialRef" not in item for item in overview_body)

        accounts = client.get("/api/v1/accounts")
        assert accounts.status_code == 200
        assert {item["accountId"] for item in accounts.json()} >= {
            "account_sim_usdt",
            "bybit-live-main",
            "mt5-live-main",
            "account_bybit_bottom_fishing",
            "account_mt5_short_term_a",
        }

        instruments = client.get("/api/v1/instruments")
        assert instruments.status_code == 200
        assert {item["instrumentId"] for item in instruments.json()} >= {
            "instrument_btc_usdt",
            "instrument_btc_usdt_perp",
            "instrument_xau_usd",
        }


@pytest.mark.usefixtures("generic_trading_instance")
def test_trade_command_is_idempotent(monkeypatch, tmp_path: Path) -> None:
    get_settings().database_path = str(tmp_path / "commands.db")

    def runtime_unavailable(*args, **kwargs):
        raise httpx.ConnectError("runtime unavailable")

    monkeypatch.setattr("app.runtime_transport.post", runtime_unavailable)

    payload = {
        "idempotencyKey": "idem-001",
        "strategyInstanceId": "strategy_generic_pipeline_test",
        "accountId": "account_sim_usdt",
        "instrumentId": "instrument_btc_usdt",
        "symbol": "BTCUSDT",
        "side": "buy",
        "orderType": "limit",
        "quantity": "1",
        "price": "100",
    }

    with TestClient(app) as client:
        first = client.post("/api/v1/trading/commands", json=payload)
        second = client.post("/api/v1/trading/commands", json=payload)

        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json()["tradeCommandId"] == second.json()["tradeCommandId"]
        assert first.json()["platformOrderId"] == second.json()["platformOrderId"]

        orders = client.get("/api/v1/trading/orders")
        assert orders.status_code == 200
        assert len(orders.json()) == 1
        assert orders.json()[0]["status"] == "result_unknown"


def test_strategy_nav_snapshot_uses_seed_balance_and_capital_base(tmp_path: Path) -> None:
    get_settings().database_path = str(tmp_path / "nav.db")

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/strategies/instances/"
            "strategy_funding_arbitrage_instance_default/nav-snapshots/run"
        )
        assert response.status_code == 200
        snapshot = response.json()
        assert snapshot["equity"] == "100000"
        assert snapshot["capitalBase"] == "100000"
        assert snapshot["nav"] == "1"
        assert snapshot["dataQualityState"] == "complete"

        snapshots = client.get(
            "/api/v1/strategies/instances/strategy_funding_arbitrage_instance_default/nav-snapshots"
        )
        assert snapshots.status_code == 200
        assert len(snapshots.json()) == 1


def test_cross_strategy_pnl_uses_canonical_fills_and_contract_multiplier(
    tmp_path: Path, monkeypatch,
) -> None:
    from unittest.mock import AsyncMock

    monkeypatch.setattr(
        "app.strategy_management_projection.run_management_projection_monitor", AsyncMock()
    )
    get_settings().database_path = str(tmp_path / "cross-strategy-pnl.db")
    timestamp = "2026-09-04T12:00:00+00:00"
    strategy_id = "strategy_cross_venue_spread_instance_default"
    with TestClient(app) as client:
        with connection() as db:
            orders = (
                (
                    "bybit-open",
                    "cmd-bybit-open",
                    "bybit-live-main",
                    "instrument_xau_usdt_perp",
                    "buy",
                    "100",
                ),
                (
                    "bybit-close",
                    "cmd-bybit-close",
                    "bybit-live-main",
                    "instrument_xau_usdt_perp",
                    "sell",
                    "101",
                ),
                ("mt5-open", "cmd-mt5-open", "mt5-live-main", "instrument_xau_usd", "sell", "102"),
                ("mt5-close", "cmd-mt5-close", "mt5-live-main", "instrument_xau_usd", "buy", "100"),
            )
            for order_id, command_id, account_id, instrument_id, side, price in orders:
                quantity = "0.01" if account_id == "mt5-live-main" else "1"
                db.execute(
                    """
                    INSERT INTO trade_commands (
                        id, idempotency_key, strategy_instance_id, account_id, instrument_id,
                        command_type, side, order_type, quantity, price, status,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'submit_order', ?, 'market', ?, NULL,
                              'filled', ?, ?)
                    """,
                    (
                        command_id,
                        f"{command_id}-key",
                        strategy_id,
                        account_id,
                        instrument_id,
                        side,
                        quantity,
                        timestamp,
                        timestamp,
                    ),
                )
                db.execute(
                    """
                    INSERT INTO orders (
                        id, command_id, account_id, instrument_id, symbol, side,
                        order_type, quantity, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'market', ?, 'filled', ?, ?)
                    """,
                    (
                        order_id,
                        command_id,
                        account_id,
                        instrument_id,
                        "XAUUSD.S" if account_id == "mt5-live-main" else "XAUTUSDT",
                        side,
                        quantity,
                        timestamp,
                        timestamp,
                    ),
                )
                db.execute(
                    """
                    INSERT INTO fills (
                        id, order_id, account_id, instrument_id, side, quantity, price, occurred_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"fill-{order_id}",
                        order_id,
                        account_id,
                        instrument_id,
                        side,
                        quantity,
                        price,
                        timestamp,
                    ),
                )
            db.execute(
                """
                INSERT INTO fills (
                    id, order_id, account_id, instrument_id, side, quantity, price, occurred_at
                ) VALUES ('component-a', 'bybit-close', 'bybit-live-main',
                          'instrument_xau_usdt_perp', 'sell', '0.4', '101', ?),
                       ('component-b', 'bybit-close', 'bybit-live-main',
                          'instrument_xau_usdt_perp', 'sell', '0.6', '101', ?)
                """,
                (timestamp, timestamp),
            )

        # Cross reporting requires an archived two-leg market observation.
        import json
        with connection() as db:
            db.execute(
                "INSERT INTO market_spread_snapshots "
                "(id,strategy_key,strategy_instance_id,observed_at,payload_json,left_venue_code,left_symbol,right_venue_code,right_symbol,status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("pnl-session", "cross_venue_spread", strategy_id, timestamp, json.dumps({
                    "asOf": timestamp,
                    "mt5": {"status": "available", "marketStatus": "open"},
                    "bybit": {"status": "available", "marketStatus": "open"},
                }), "bybit", "XAUTUSDT", "mt5", "XAUUSD.S", "available", timestamp),
            )
        from app.strategy_management_projection import request_projection, refresh_one
        from app.management_history import prepare_store, store
        # The endpoint serves the background projection, not raw fill tables.
        prepare_store()
        with store() as db:
            db.execute("DELETE FROM strategy_management_projection")
        request_projection(strategy_id, None, "pnl")
        assert refresh_one(force=True)
        response = client.get(f"/api/v1/strategies/instances/{strategy_id}/pnl")

    assert response.status_code == 200
    result = response.json()
    assert result["realizedPnl"] is None
    assert "historical_fx_unavailable" in result["issues"]
    assert {row["currency"]: row["realizedPnl"] for row in result["byCurrency"]} == {
        "USDT": "1",
        "USD": "2.00",
    }


def test_management_overview_exposes_latest_run_freshness_for_closed_loop_and_read_only(
    tmp_path: Path,
) -> None:
    get_settings().database_path = str(tmp_path / "management-overview-runs.db")

    with TestClient(app) as client:
        with connection() as db:
            db.execute(
                """
                INSERT INTO strategy_runs (
                    id, idempotency_key, strategy_instance_id, strategy_key, direction,
                    status, execution_batch_id, reason, failure_reason, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?), (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "run-funding-latest",
                    "idem-funding-latest",
                    "strategy_funding_arbitrage_instance_default",
                    "funding_arbitrage",
                    "collect",
                    "completed",
                    None,
                    None,
                    None,
                    "2026-08-24T01:00:00+00:00",
                    "2026-08-24T01:00:00+00:00",
                    "run-bottom-fishing-latest",
                    "idem-bottom-fishing-latest",
                    "strategy_bottom_fishing_instance_default",
                    "bottom_fishing",
                    "read_only_refresh",
                    "executing",
                    None,
                    None,
                    None,
                    "2026-08-24T02:00:00+00:00",
                    "2026-08-24T02:00:00+00:00",
                ),
            )

        response = client.get("/api/v1/strategies/management-overview")

    assert response.status_code == 200
    overview_by_desk = {item["deskKey"]: item for item in response.json()}
    assert overview_by_desk["funding"]["latestRunStatus"] == "completed"
    assert overview_by_desk["funding"]["latestRunAt"] == "2026-08-24T01:00:00Z"
    assert overview_by_desk["dip"]["latestRunStatus"] == "executing"
    assert overview_by_desk["dip"]["latestRunAt"] == "2026-08-24T02:00:00Z"
    assert overview_by_desk["shortLineTraderL"]["latestRunStatus"] is None
    assert overview_by_desk["shortLineTraderL"]["latestRunAt"] is None
    assert overview_by_desk["shortLineTraderL"]["operatingStatus"] == "active"
