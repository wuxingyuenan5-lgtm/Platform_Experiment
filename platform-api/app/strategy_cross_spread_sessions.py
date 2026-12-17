"""Observed Bybit-Live XAUUSD+ sessions for historical spread research only."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache

BAR_SECONDS = 300
BAR_MS = BAR_SECONDS * 1000
DAY_SECONDS = 86_400
OPEN_SECONDS = 3600  # 01:00 broker server time, established from archived XAUUSD+ bars.


@cache
def offset_transitions(year):
    def sunday(month, occurrence):
        day = datetime(year, month, 1, 2, tzinfo=UTC)
        return int(
            (day + timedelta(days=(6 - day.weekday()) % 7 + (occurrence - 1) * 7)).timestamp()
        )

    return sunday(3, 2), sunday(11, 1)


def utc_open(native):
    """Map the broker's encoded wall clock; omit ambiguous DST labels."""
    start, end = offset_transitions(datetime.fromtimestamp(native, UTC).year)
    possible = [
        candidate
        for offset in (7200, 10800)
        if (start <= (candidate := native - offset) < end) == (offset == 10800)
    ]
    return possible[0] if len(possible) == 1 else None


@dataclass(frozen=True)
class ClosedInterval:
    start: int
    end: int
    broker: str


def _next_weekday(day):
    current = date.fromordinal(date(1970, 1, 1).toordinal() + day)
    return day + (3 if current.weekday() == 4 else 1)


def session_edges(db, start, end):
    # Load around the requested window so a weekend can use its preceding close,
    # and an early close can be checked against the next archived session.
    days = db.execute(
        """
        WITH bars AS (
            SELECT at_ms, json_extract(payload_json,'$.nativeOpenTime') AS native
            FROM research_strategy_projection
            WHERE kind='mt5_research_candle' AND entity='XAUUSD+:M5' AND at_ms BETWEEN ? AND ?
        )
        SELECT native/86400 AS day, MIN(native), MAX(native), MIN(at_ms), MAX(at_ms), COUNT(*)
        FROM bars WHERE typeof(native)='integer' GROUP BY day ORDER BY day
        """,
        (start - 4 * DAY_SECONDS * 1000, end + 4 * DAY_SECONDS * 1000),
    ).fetchall()
    closures = []
    boundary_bars = set()
    for index, (day, first, last, first_close, last_close, count) in enumerate(days):
        if first % DAY_SECONDS == OPEN_SECONDS:
            boundary_bars.add(first_close)
        weekday = (day + 3) % 7  # UNIX epoch started on Thursday.
        if weekday >= 5:
            continue
        next_day = _next_weekday(day)
        next_session = days[index + 1] if index + 1 < len(days) else None
        regular_close = last % DAY_SECONDS == DAY_SECONDS - BAR_SECONDS
        dense_early_close = (
            first % DAY_SECONDS == OPEN_SECONDS
            and count >= 12
            and count * BAR_SECONDS == last - first + BAR_SECONDS
            and next_session is not None
            and next_session[0] == next_day
            and next_session[1] % DAY_SECONDS == OPEN_SECONDS
        )
        if not regular_close and not dense_early_close:
            continue
        # Use the verified native schedule, never extend a stale close into an
        # ordinary open session without data. Respect an observed earlier reopen.
        reopen = utc_open(next_day * DAY_SECONDS + OPEN_SECONDS)
        if reopen is None:
            continue
        reopen_ms = reopen * 1000
        if next_session is not None:
            reopen_ms = min(reopen_ms, next_session[3] - BAR_MS)
        if reopen_ms <= last_close:
            continue
        close = db.execute(
            "SELECT json_extract(payload_json,'$.close') FROM research_strategy_projection "
            "WHERE kind='mt5_research_candle' AND entity='XAUUSD+:M5' AND at_ms=? "
            "AND CAST(json_extract(payload_json,'$.close') AS REAL)>0",
            (last_close,),
        ).fetchone()
        if close is not None:
            boundary_bars.add(last_close)
            closures.append(ClosedInterval(last_close, reopen_ms, close[0]))
    return closures, boundary_bars


def closure_at(closures, starts, stamp):
    index = bisect_right(starts, stamp) - 1
    if index >= 0 and stamp <= closures[index].end:
        return closures[index]
    return None
