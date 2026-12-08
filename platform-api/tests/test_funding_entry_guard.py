from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.config import get_settings
from app.strategies.domain import (
    ExecutionPlan,
    ExecutionPlanLeg,
    ExecutionPolicy,
    StrategyInstructionAction,
)
from app.strategies.funding_entry_guard import (
    SPOT_TAKER_FEE_RATE,
    assert_funding_entry_spread,
    evaluate_entry_spread,
    round_trip_cost_rate,
)


class StubQuoteResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self):
        return self._payload


def _books(
    monkeypatch: pytest.MonkeyPatch,
    *,
    spot: tuple[str, str],
    perpetual: tuple[str, str],
) -> None:
    """Serve one book per category: the guard must ask each market explicitly."""

    def fake_get(url: str, params: dict[str, str] | None = None, **_):
        category = (params or {}).get("category")
        bid, ask = perpetual if category == "linear" else spot
        return StubQuoteResponse({"bid": bid, "ask": ask})

    monkeypatch.setattr("app.runtime_transport.get", fake_get)


def _leg(
    *,
    role: str,
    side: str,
    sequence: int,
    policy: ExecutionPolicy,
    depends_on: str | None = None,
) -> ExecutionPlanLeg:
    return ExecutionPlanLeg(
        role=role,
        account_id="bybit-live-main",
        instrument_id=(
            "instrument_btc_usdt_perp" if role == "perpetual_leg" else "instrument_btc_usdt"
        ),
        external_symbol="BTCUSDT",
        side=side,
        maximum_quantity=Decimal("0.001"),
        sequence=sequence,
        execution_policy=policy,
        depends_on=depends_on,
        release_condition="terminal_full_fill" if depends_on else None,
        release_ratio=Decimal("1") if depends_on else None,
        release_cap=Decimal("0.001001") if depends_on else None,
        quantity_step=Decimal("0.001"),
        price_tick=Decimal("0.1"),
        contract_multiplier=Decimal("1"),
        minimum_quantity=Decimal("0.001"),
    )


def _plan(policy: ExecutionPolicy = ExecutionPolicy.MARKET) -> ExecutionPlan:
    return ExecutionPlan(
        adapter_version="test",
        strategy_key="funding_arbitrage",
        action=StrategyInstructionAction.OPEN,
        legs=(
            _leg(role="perpetual_leg", side="sell", sequence=1, policy=policy),
            _leg(
                role="spot_leg",
                side="buy",
                sequence=2,
                policy=ExecutionPolicy.MARKET,
                depends_on="perpetual_leg",
            ),
        ),
        account_capability_snapshot={"bybit-live-main": "trade_and_read"},
        created_at=datetime.now(UTC),
    )


def test_perpetual_above_spot_is_admitted(monkeypatch: pytest.MonkeyPatch) -> None:
    # Perpetual trades 300 above spot: the direction is right and the
    # executable spread already covers the round trip.
    _books(
        monkeypatch,
        spot=("64449.9", "64450.1"),
        perpetual=("64749.9", "64750.1"),
    )
    verdict = evaluate_entry_spread(_plan())
    assert verdict.admitted is True
    assert verdict.cost_covered is True
    assert verdict.basis > 0
    assert verdict.open_spread > 0
    assert verdict.reason is None


def test_spot_above_perpetual_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    # The live 2026-11-16 book: spot 25.40 above the perpetual.
    _books(
        monkeypatch,
        spot=("64693.4", "64693.5"),
        perpetual=("64668.0", "64668.1"),
    )
    verdict = evaluate_entry_spread(_plan())
    assert verdict.admitted is False
    assert verdict.basis < 0
    with pytest.raises(HTTPException) as excinfo:
        assert_funding_entry_spread(_plan())
    assert excinfo.value.status_code == 409
    assert "开仓方向不利" in str(excinfo.value.detail)
    assert "未下单" in str(excinfo.value.detail)


def test_wrong_direction_still_passes_in_warn_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "funding_entry_guard_enforcement", "warn", raising=False)
    _books(
        monkeypatch,
        spot=("64693.4", "64693.5"),
        perpetual=("64668.0", "64668.1"),
    )
    verdict = assert_funding_entry_spread(_plan())
    assert verdict.admitted is True
    assert verdict.basis < 0
    assert verdict.enforcement == "warn"


def test_cost_coverage_is_advisory_on_a_correct_direction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Right direction (perpetual 5 above spot) but far below the 0.33% round trip.
    _books(
        monkeypatch,
        spot=("64649.9", "64650.1"),
        perpetual=("64655.0", "64655.1"),
    )
    verdict = assert_funding_entry_spread(_plan())
    assert verdict.admitted is True
    assert verdict.cost_covered is False
    assert verdict.round_trip_cost_rate == round_trip_cost_rate(ExecutionPolicy.MARKET)
    assert "价差未覆盖往返成本" in str(verdict.reason)


def test_configured_floor_rejects_a_thin_but_correct_basis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "funding_entry_min_basis_rate", "0.002", raising=False)
    _books(
        monkeypatch,
        spot=("64649.9", "64650.1"),
        perpetual=("64655.0", "64655.1"),
    )
    with pytest.raises(HTTPException) as excinfo:
        assert_funding_entry_spread(_plan())
    assert excinfo.value.status_code == 409
    assert "0.2000%" in str(excinfo.value.detail)


def test_maker_chasing_lowers_the_required_cost() -> None:
    market = round_trip_cost_rate(ExecutionPolicy.MARKET)
    chase = round_trip_cost_rate(ExecutionPolicy.POST_ONLY_CHASE)
    assert market == 2 * (SPOT_TAKER_FEE_RATE + Decimal("0.00055")) + Decimal("0.0002")
    assert chase < market
    # Only the perpetual side can reach maker pricing; spot stays at taker.
    assert chase == 2 * (SPOT_TAKER_FEE_RATE + Decimal("0.0002")) + Decimal("0.0002")


def test_unavailable_quote_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(url: str, params: dict[str, str] | None = None, **_):
        raise RuntimeError("runtime down")

    monkeypatch.setattr("app.runtime_transport.get", broken)
    with pytest.raises(HTTPException) as excinfo:
        evaluate_entry_spread(_plan())
    assert excinfo.value.status_code == 503
    assert "本次未下单" in str(excinfo.value.detail)
