"""Economic admission for funding-carry openings.

The strategy buys spot and sells the perpetual, so its price result is
``basis_open - basis_close`` with ``basis = perpetual - spot``. An opening only
pays for itself when the perpetual trades above spot; when spot trades above the
perpetual the carry works against the position from the first fill. Sizes,
policies and market rules were validated before this module existed; the
economics were not, so an opening could be dispatched while the basis already
pointed the wrong way.

Two checks are reported, and they answer different questions:

* the *direction* check asks whether the perpetual is above spot at all. It is
  the enforced floor, because a wrong-signed basis cannot be recovered by holding;
* the *cost coverage* check asks whether the executable opening spread already
  covers the round trip. It is advisory: a deliberately uneconomic run is still
  a legitimate way to collect execution evidence, so it warns instead of
  blocking unless the operator raises the floor explicitly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from app import runtime_transport
from app.config import get_settings
from app.strategies.domain import ExecutionPlan, ExecutionPlanLeg, ExecutionPolicy

LOGGER = logging.getLogger(__name__)

PERPETUAL_ROLE = "perpetual_leg"
SPOT_ROLE = "spot_leg"
ZERO = Decimal("0")

# Measured on the live account on 2026-11-16: a 0.001001 BTC spot buy paid
# 0.000001001 BTC (0.1000%), and a 64.4976 USDT perpetual sell paid
# 0.03544646 USDT (0.0550%). Maker rates are the venue's published base tier.
SPOT_TAKER_FEE_RATE = Decimal("0.001")
PERPETUAL_TAKER_FEE_RATE = Decimal("0.00055")
PERPETUAL_MAKER_FEE_RATE = Decimal("0.0002")
# Absorbs tick rounding and the difference between the quoted and filled size.
SLIPPAGE_BUFFER_RATE = Decimal("0.0002")


@dataclass(frozen=True)
class EntrySpreadVerdict:
    spot_bid: Decimal
    spot_ask: Decimal
    perpetual_bid: Decimal
    perpetual_ask: Decimal
    basis: Decimal
    basis_rate: Decimal
    open_spread: Decimal
    open_spread_rate: Decimal
    round_trip_cost_rate: Decimal
    required_rate: Decimal
    admitted: bool
    cost_covered: bool
    enforcement: str
    reason: str | None

    def as_payload(self) -> dict[str, Any]:
        return {
            "spotBid": format(self.spot_bid, "f"),
            "spotAsk": format(self.spot_ask, "f"),
            "perpetualBid": format(self.perpetual_bid, "f"),
            "perpetualAsk": format(self.perpetual_ask, "f"),
            "basis": format(self.basis, "f"),
            "basisRate": format(self.basis_rate, "f"),
            "openSpread": format(self.open_spread, "f"),
            "openSpreadRate": format(self.open_spread_rate, "f"),
            "roundTripCostRate": format(self.round_trip_cost_rate, "f"),
            "requiredRate": format(self.required_rate, "f"),
            "admitted": self.admitted,
            "costCovered": self.cost_covered,
            "enforcement": self.enforcement,
            "reason": self.reason,
        }


def _leg(plan: ExecutionPlan, role: str) -> ExecutionPlanLeg:
    for leg in plan.legs:
        if leg.role == role:
            return leg
    raise HTTPException(status_code=422, detail="Funding plan is missing a leg")


def round_trip_cost_rate(perpetual_policy: ExecutionPolicy) -> Decimal:
    """Share of notional consumed by both fees on both sides of the round trip.

    A close pays the same schedule as an open, and the perpetual side can only
    reach maker pricing while it sits in the book, so a market opening is priced
    at taker on both legs.
    """

    perpetual_fee = (
        PERPETUAL_MAKER_FEE_RATE
        if perpetual_policy == ExecutionPolicy.POST_ONLY_CHASE
        else PERPETUAL_TAKER_FEE_RATE
    )
    return 2 * (SPOT_TAKER_FEE_RATE + perpetual_fee) + SLIPPAGE_BUFFER_RATE


def _quote(
    account_id: str, symbol: str, *, category: str, instrument_type: str
) -> tuple[Decimal, Decimal]:
    settings = get_settings()
    try:
        response = runtime_transport.get(
            f"{settings.runtime_base_url}/venue/quotes/{symbol}",
            params={
                "accountId": account_id,
                "instrumentType": instrument_type,
                "category": category,
            },
        )
        response.raise_for_status()
        payload = response.json()
        return Decimal(str(payload["bid"])), Decimal(str(payload["ask"]))
    except HTTPException:
        raise
    except Exception as exc:
        LOGGER.warning("funding entry guard could not read %s: %s", symbol, exc)
        raise HTTPException(
            status_code=503,
            detail="行情不可用，无法核对开仓价差；本次未下单",
        ) from exc


def _optional_rate(raw: str | None) -> Decimal | None:
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = Decimal(str(raw).strip())
    except ArithmeticError:
        return None
    return value if value.is_finite() else None


def evaluate_entry_spread(plan: ExecutionPlan) -> EntrySpreadVerdict:
    """Read both books once and describe whether this opening is worth taking."""

    spot_leg = _leg(plan, SPOT_ROLE)
    perpetual_leg = _leg(plan, PERPETUAL_ROLE)
    spot_bid, spot_ask = _quote(
        spot_leg.account_id,
        spot_leg.external_symbol,
        category="spot",
        instrument_type="crypto_spot",
    )
    perpetual_bid, perpetual_ask = _quote(
        perpetual_leg.account_id,
        perpetual_leg.external_symbol,
        category="linear",
        instrument_type="crypto_perp",
    )
    if spot_ask <= ZERO or perpetual_ask <= ZERO:
        raise HTTPException(status_code=502, detail="行情报价无效；本次未下单")

    spot_mid = (spot_bid + spot_ask) / 2
    perpetual_mid = (perpetual_bid + perpetual_ask) / 2
    basis = perpetual_mid - spot_mid
    basis_rate = basis / spot_mid
    open_spread = perpetual_bid - spot_ask
    open_spread_rate = open_spread / spot_ask
    cost_rate = round_trip_cost_rate(perpetual_leg.execution_policy)

    settings = get_settings()
    enforcement = str(settings.funding_entry_guard_enforcement or "enforce").strip().lower()
    configured = _optional_rate(settings.funding_entry_min_basis_rate)
    required_rate = configured if configured is not None else ZERO

    direction_ok = basis_rate >= required_rate
    cost_covered = open_spread_rate >= cost_rate
    admitted = direction_ok or enforcement == "warn" or enforcement == "off"

    reason: str | None = None
    if not direction_ok:
        reason = (
            f"开仓方向不利：永续中间价 {perpetual_mid:.2f} 低于现货中间价 {spot_mid:.2f}，"
            f"期现基差 {basis:.2f}（{basis_rate * 100:.4f}%），"
            f"本策略要求 ≥ {required_rate * 100:.4f}%；本次未下单"
        )
    elif not cost_covered:
        reason = (
            f"价差未覆盖往返成本：可成交价差 {open_spread:.2f}"
            f"（{open_spread_rate * 100:.4f}%），往返成本 {cost_rate * 100:.4f}%"
        )

    return EntrySpreadVerdict(
        spot_bid=spot_bid,
        spot_ask=spot_ask,
        perpetual_bid=perpetual_bid,
        perpetual_ask=perpetual_ask,
        basis=basis,
        basis_rate=basis_rate,
        open_spread=open_spread,
        open_spread_rate=open_spread_rate,
        round_trip_cost_rate=cost_rate,
        required_rate=required_rate,
        admitted=admitted,
        cost_covered=cost_covered,
        enforcement=enforcement,
        reason=reason,
    )


def assert_funding_entry_spread(plan: ExecutionPlan) -> EntrySpreadVerdict:
    """Refuse an opening whose basis points against the position.

    Never rewrites the plan or the batch: a rejection happens before the batch is
    claimed, so an unadmitted opening leaves no execution state behind.
    """

    verdict = evaluate_entry_spread(plan)
    if not verdict.cost_covered:
        LOGGER.warning(
            "funding opening admitted without cost coverage: basis_rate=%s "
            "open_spread_rate=%s cost_rate=%s",
            verdict.basis_rate,
            verdict.open_spread_rate,
            verdict.round_trip_cost_rate,
        )
    if not verdict.admitted:
        raise HTTPException(status_code=409, detail=verdict.reason or "开仓价差不满足策略要求")
    return verdict
