"""Five-minute cumulative ETF turnover, with fixed 5/20-session windows."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError

SLOTS = tuple(
    f"{minute // 60:02d}:{minute % 60:02d}"
    for start, end in ((9 * 60 + 35, 11 * 60 + 30), (13 * 60 + 5, 15 * 60))
    for minute in range(start, end + 1, 5)
)
MINUTES = tuple(
    f"{minute // 60:02d}:{minute % 60:02d}"
    for start, end in ((9 * 60 + 31, 11 * 60 + 30), (13 * 60 + 1, 15 * 60))
    for minute in range(start, end + 1)
)
YI = Decimal(100000000)


def day_curve(rows, day, interval):
    """Return actual cumulative samples; never interpolate or fill missing bars."""
    lookup = {}
    try:
        for row in rows:
            stamp = row["day"]
            if stamp[:10] != day:
                return None
            slot = stamp[11:16]
            if slot in lookup:
                return None
            amount = Decimal(str(row["amount"]))
            if not amount.is_finite() or amount < 0:
                return None
            lookup[slot] = amount
    except (KeyError, InvalidOperation, TypeError, ValueError):
        return None
    required = SLOTS if interval == 5 else MINUTES
    permitted_absences = set() if interval == 5 else {"14:58", "14:59"}
    if set(required) - set(lookup) - permitted_absences:
        return None
    result = [Decimal(0)]
    running = Decimal(0)
    for slot in required:
        if slot in lookup:
            running += lookup[slot]
        if slot in SLOTS:
            result.append(running / YI)
    return result


def _archived_curve(history, symbol, day, quote):
    """Use one complete same-session recording, never splice partial rows."""
    from app.research_etf_audit import _closed_amount

    try:
        if (
            history.get("status") != "ready"
            or history["observationDate"] != day
            or history["observationTime"] != day + " 15:00:00"
            or history["retrievedAt"] != quote["retrievedAt"]
            or not quote.get("sourceSha256")
            or history.get("quoteSha256", quote["sourceSha256"]) != quote["sourceSha256"]
        ):
            return None
        total = _closed_amount(history, symbol, day)
        rows = history["data"]["klines"][symbol]
        daily = Decimal(quote["amount"])
        if (
            total is not None
            and daily > 0
            and daily.is_finite()
            and abs(total - daily) <= daily * Decimal("0.001")
            and Decimal(rows[-1]["close"]) == Decimal(quote["close"])
        ):
            return day_curve(rows, day, history["minuteCoverage"][symbol].get("intervalMinutes", 1))
    except (InvalidOperation, KeyError, TypeError, ValueError, IndexError):
        return None
    return None


def build_cumulative(read, basket, dates, today, *, markets=None):
    """Combine the same members on exact recent sessions, excluding today."""
    days = sorted({day for day in dates if day < today})[-20:]
    members = list(basket[1:])
    archives = {
        symbol: (read("minutes-5m/" + symbol), read("minutes/" + symbol)) for symbol in members
    }
    from app.research_etf_sse import matches, verified_sessions

    curves, sources = {}, {}
    for day in days:
        exchange = verified_sessions(day, datetime.now(UTC)) if markets else {}
        history = None
        parts, methods = [], []
        for symbol in members:
            five, one = archives[symbol]
            curve = day_curve(five.get("days", {}).get(day, []), day, 5)
            method = "original_5min"
            if curve is None:
                curve = day_curve(one.get("days", {}).get(day, []), day, 1)
                method = "aggregated_original_1min"
            official = exchange.get(symbol)
            quote = (markets or {}).get(symbol, {}).get(day)
            if official:
                # A changed daily observation invalidates the exchange review.
                curve = day_curve(official["rows"], day, 1) if matches(official, quote) else None
                method = "sse_verified_1min"
            elif curve is None and quote and quote.get("sourceSha256"):
                if history is None:
                    try:
                        history = read_local_json(f"history/research/etf-observation/{day}.json")
                    except ResearchProviderError:
                        history = {}
                curve = _archived_curve(history, symbol, day, quote)
                method = ("archived_session_5min" if history.get("minuteCoverage", {}).get(
                    symbol, {}).get("intervalMinutes") == 5 else "archived_session_1min")
            if curve is None:
                break
            parts.append(curve)
            methods.append(method)
        if members and len(parts) == len(members):
            curves[day] = [sum(values, Decimal(0)) for values in zip(*parts, strict=True)]
            sources[day] = dict(zip(members, methods, strict=True))

    def average(window):
        selected = days[-window:]
        if len(selected) != window or any(day not in curves for day in selected):
            return []
        return [
            float(sum(values, Decimal(0)) / window)
            for values in zip(*(curves[day] for day in selected), strict=True)
        ]

    previous = days[-1] if days else None
    avg5, avg20 = average(5), average(20)
    return {
        "slots": ["09:30", *SLOTS],
        "intervalMinutes": 5,
        "basketCodes": [symbol[2:] for symbol in members],
        "prevDate": previous,
        "prev": [float(value) for value in curves.get(previous, [])],
        "avg5": avg5,
        "avg5Days": 5 if avg5 else 0,
        "avg5From": days[-5] if avg5 else None,
        "avg5To": previous if avg5 else None,
        "avg20": avg20,
        "avgDays": len(curves),
        "avgFrom": days[0] if days else None,
        "avgTo": previous,
        "requestedDays": days,
        "missingDays": [day for day in days if day not in curves],
        "inputMethods": sources,
        "source": "native_5min_cumulative",
        "status": "ready" if avg5 and avg20 else "partial" if curves else "no_data",
    }
