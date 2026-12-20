"""Publication cutoffs for specific reference rates and FRED monthly vintages."""

from copy import copy
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

_NY = ZoneInfo("America/New_York")

# NY Fed operating policy notices 181204, 200625, 211210, 260618a. These were
# full repo closures on otherwise open Reserve Bank days. Early closes count.
_REPO_CLOSURES = frozenset(
    {date(2018, 12, 5), date(2020, 7, 3), date(2021, 12, 24), date(2026, 7, 3)}
)


@lru_cache(maxsize=32)
def _business_days(cutoff: date, secured: bool) -> tuple[date, ...]:
    """Most recent publication day first, then the observations already due."""
    from pandas.tseries.holiday import (
        GoodFriday,
        USFederalHolidayCalendar,
        nearest_workday,
        sunday_to_monday,
    )

    # Reserve Banks stay open on Friday when a fixed holiday falls on Saturday.
    # Never change the shared pandas calendar or the CME contract calendar.
    rules = [copy(rule) for rule in USFederalHolidayCalendar.rules]
    for rule in rules:
        if rule.observance is nearest_workday:
            rule.observance = sunday_to_monday
    if secured:
        rules.append(GoodFriday)
    holidays = USFederalHolidayCalendar(rules=rules).holidays(cutoff - timedelta(days=14), cutoff)
    closed = {holiday.date() for holiday in holidays}
    if secured:
        closed.update(_REPO_CLOSURES)
    days = (cutoff - timedelta(days=i) for i in range(15))
    return tuple(day for day in days if day.weekday() < 5 and day not in closed)


def _rate_days(now: datetime, *, secured: bool) -> tuple[date, ...]:
    # https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates
    ny = now.astimezone(_NY)
    hour = 8 if secured else 9
    return _business_days(ny.date() - timedelta(days=int(ny.hour < hour)), secured)


def effr_dates(now: datetime) -> tuple[date, date]:
    """Observation and publication dates of the latest EFFR release due."""
    days = _rate_days(now, secured=False)
    return days[1], days[0]


_FRED_MONTHLY = {
    "us_m2": "M2SL",
    "us_pce": "PCEPI",
    "us_pce_yoy": "PCEPI",
    "us_core_pce_yoy": "PCEPILFE",
}
_REPO_RATES = {
    "sofr": ("fred", "SOFR"),
    "tgcr": ("Federal Reserve Bank of New York", "TGCR"),
    "bgcr": ("Federal Reserve Bank of New York", "BGCR"),
}
_SPREADS = {
    "sofr_effr_spread": ("effr", "exact_observation_date_join_no_fill"),
    "sofr_iorb_spread": ("iorb", "exact_observation_date_join_no_fill"),
    "financial_cp_sofr_spread": ("us_financial_cp_3m", "exact_date_join_no_fill"),
    "nonfinancial_cp_sofr_spread": ("us_nonfinancial_cp_3m", "exact_date_join_no_fill"),
}


def expected_publication_date(row: dict, now: datetime) -> date | None:
    """Return the observation due, or leave the caller's default policy intact."""
    series = row.get("seriesId")
    if not isinstance(series, str):
        return None
    source = row.get("source")
    code = row.get("sourceSeriesId")
    if (
        row.get("frequency") == "monthly"
        and source == "fred"
        and series in _FRED_MONTHLY
        and code == _FRED_MONTHLY[series]
    ):
        # Invert platform-data fred_macro._is_fred_observation_stale: a month
        # stamped on the first remains current through day 3 of month M+3 UTC.
        day = now.astimezone(UTC).date() - timedelta(days=3)
        year, month = divmod(day.year * 12 + day.month - 1 - 2, 12)
        return date(year, month + 1, 1)
    if row.get("frequency") != "daily_business_day":
        return None
    if series == "effr" and (source, code) == ("fred", "EFFR"):
        return effr_dates(now)[0]
    if _REPO_RATES.get(series) == (source, code):
        return _rate_days(now, secured=True)[1]
    if source != "derived" or series not in _SPREADS:
        return None
    other, join = _SPREADS[series]
    if other.endswith("_3m") and code != f"{other};sofr":
        return None
    flags = row.get("qualityFlags") or []
    if not all(flag in flags for flag in (join, "input:sofr", f"input:{other}")):
        return None
    # A spread cannot be due before its SOFR leg. For EFFR the earlier of
    # two latest dates may itself be a repo holiday, so intersect actual days.
    secured = _rate_days(now, secured=True)[1:]
    if other == "effr":
        unsecured = _rate_days(now, secured=False)[1:]
        return next(day for day in secured if day in unsecured)
    return secured[0]
