"""Completed Beijing-day carry estimates from the local research archive."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from app.strategy_cross_spread_sessions import utc_open
from app.strategy_inventory_fees import BEIJING, inventory_fee_history
from app.strategy_research_projection import read_projection
from app.strategy_research_series import exact_math

WINDOWS = (1, 7, 30, 90, 365)
FUNDING_INTERVAL_MS = 4 * 3_600_000


def funding_rates(start, end):
    rows = read_projection("funding_settlement", "XAUTUSDT", start, end - 1)
    rates = {}
    for row in rows:
        payload = row["payload"]
        rate = Decimal(payload["fundingRate"])
        if not row.get("quality") and rate.is_finite():
            rates[int(payload["fundingRateTimestamp"])] = rate
    return rates


def swap_cash_returns(row):
    if row.get("mode") != 1 or "settlesAt" not in row:
        return None
    base = Decimal(row["contractSize"]) * Decimal(row["referencePrice"])
    multiplier = 3 if row["weekday"] == row["rolloverDay"] else 1
    cash_per_point = Decimal(row["point"]) * Decimal(row["contractSize"]) * multiplier
    return tuple(Decimal(row[side]) * cash_per_point / base for side in ("long", "short"))


def scheduled_rollovers(start, end):
    day = datetime.fromtimestamp(start / 1000, BEIJING).date() - timedelta(days=1)
    last = datetime.fromtimestamp(end / 1000, BEIJING).date()
    while day < last:
        if day.weekday() < 5:
            native_close = datetime.combine(day + timedelta(days=1), time(), UTC)
            cutoff = utc_open(int(native_close.timestamp()))
            if cutoff is not None and start <= cutoff * 1000 < end:
                yield cutoff * 1000
        day += timedelta(days=1)


def result(long, short, observed, expected, *, annualize_days=None, complete=None):
    complete = observed == expected if complete is None else complete
    available = observed > 0 or complete
    factor = Decimal(365) / annualize_days if annualize_days and complete else None
    return {
        "long": str(long) if available else None,
        "short": str(short) if available else None,
        "annualizedLong": str(long * factor) if factor is not None else None,
        "annualizedShort": str(short * factor) if factor is not None else None,
        "observed": observed,
        "expected": expected,
        "status": "complete" if complete else "partial" if available else "unavailable",
    }


@exact_math
def cross_spread_carry(now):
    end_date = now.astimezone(BEIJING).replace(hour=0, minute=0, second=0, microsecond=0)
    end = int(end_date.timestamp() * 1000)
    floor = int((end_date - timedelta(days=max(WINDOWS))).timestamp() * 1000)
    rates = funding_rates(floor, end)
    # The latest eligible source observation before that server day's rollover wins.
    swaps = {}
    for row in inventory_fee_history(floor - 86_400_000):
        if row.get("settlesAt") not in swaps and (cash := swap_cash_returns(row)) is not None:
            swaps[row["settlesAt"]] = cash

    windows = []
    for days in WINDOWS:
        start = int((end_date - timedelta(days=days)).timestamp() * 1000)
        funding_slots = set(range(start, end, FUNDING_INTERVAL_MS))
        known_rates = {at: value for at, value in rates.items() if at >= start}
        funding_total = sum(known_rates.values(), Decimal(0))
        expected_rollovers = set(scheduled_rollovers(start, end))
        cash = [swaps[at] for at in sorted(expected_rollovers & swaps.keys())]
        windows.append({
            "days": days,
            "funding": result(
                -funding_total, funding_total, len(known_rates), len(funding_slots),
                complete=funding_slots.issubset(known_rates),
            ),
            "inventory": result(
                sum((x[0] for x in cash), Decimal(0)),
                sum((x[1] for x in cash), Decimal(0)),
                len(cash), len(expected_rollovers), annualize_days=days,
            ),
        })
    return {"through": (end_date - timedelta(days=1)).date().isoformat(), "windows": windows}
