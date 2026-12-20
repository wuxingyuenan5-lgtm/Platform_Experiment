from datetime import date, datetime

import pytest

from app.data_audit import observation_freshness
from app.research_publication_calendar import expected_publication_date

WEEKEND = datetime.fromisoformat("2026-12-19T06:13:42Z")
NYFED = "Federal Reserve Bank of New York"


def rate(series, source="fred"):
    return {
        "seriesId": series,
        "source": source,
        "sourceSeriesId": series.upper(),
        "frequency": "daily_business_day",
        "timezone": "America/New_York",
        "status": "ready",
        "observationDate": "2026-12-17",
    }


def spread(series, other):
    join = (
        "exact_date_join_no_fill"
        if other.endswith("_3m")
        else "exact_observation_date_join_no_fill"
    )
    return {
        **rate(series, source="derived"),
        "sourceSeriesId": f"{other};sofr" if other.endswith("_3m") else None,
        "qualityFlags": [join, "input:sofr", f"input:{other}"],
    }


@pytest.mark.parametrize(
    "row",
    [
        rate("effr"),
        rate("sofr"),
        rate("bgcr", NYFED),
        rate("tgcr", NYFED),
        spread("sofr_effr_spread", "effr"),
        spread("sofr_iorb_spread", "iorb"),
        spread("financial_cp_sofr_spread", "us_financial_cp_3m"),
        spread("nonfinancial_cp_sofr_spread", "us_nonfinancial_cp_3m"),
    ],
)
def test_weekend_checks_friday_release_and_retains_older_gaps(row):
    assert expected_publication_date(row, WEEKEND) == date(2026, 12, 17)
    assert observation_freshness("test", row, WEEKEND, [])["status"] == "healthy"
    old = observation_freshness("test", dict(row, observationDate="2026-12-15"), WEEKEND, [])
    assert old["status"] == "warning"
    assert old["evidence"]["reason"] == "past_due"
    assert old["evidence"]["daysPastExpected"] == 2


@pytest.mark.parametrize(
    ("timestamp", "effr", "sofr", "common"),
    [
        ("2026-12-21T12:59:00Z", "12-17", "12-17", "12-17"),
        ("2026-12-21T13:00:00Z", "12-17", "12-18", "12-17"),
        ("2026-12-21T14:00:00Z", "12-18", "12-18", "12-18"),
        # Good Friday and July 3 are NY Fed business days but repo closures.
        ("2026-04-03T16:00:00Z", "04-02", "04-01", "04-01"),
        ("2026-07-06T13:00:00Z", "07-03", "07-02", "07-02"),
        # Tuesday 08:00 EDT: the earlier of the two dates is not a common day.
        ("2026-07-07T12:00:00Z", "07-03", "07-06", "07-02"),
        ("2026-07-07T13:00:00Z", "07-06", "07-06", "07-06"),
        ("2026-11-27T15:00:00Z", "11-25", "11-25", "11-25"),
    ],
)
def test_release_time_and_exact_intersection(timestamp, effr, sofr, common):
    now = datetime.fromisoformat(timestamp)
    assert expected_publication_date(rate("effr"), now) == date.fromisoformat(f"2026-{effr}")
    assert expected_publication_date(rate("sofr"), now) == date.fromisoformat(f"2026-{sofr}")
    pair = spread("sofr_effr_spread", "effr")
    assert expected_publication_date(pair, now) == date.fromisoformat(f"2026-{common}")


@pytest.mark.parametrize(
    ("series", "code"),
    [
        ("us_m2", "M2SL"),
        ("us_pce", "PCEPI"),
        ("us_pce_yoy", "PCEPI"),
        ("us_core_pce_yoy", "PCEPILFE"),
    ],
)
def test_month_start_follows_fred_producer_window_and_utc_rollover(series, code):
    row = dict(rate(series), sourceSeriesId=code, frequency="monthly", observationDate="2026-10-01")
    due = datetime.fromisoformat("2027-01-03T23:59:59Z")
    late = datetime.fromisoformat("2027-01-04T00:00:00Z")
    assert expected_publication_date(row, due) == date(2026, 10, 1)
    assert expected_publication_date(row, late) == date(2026, 11, 1)
    assert observation_freshness("test", row, due, [])["status"] == "healthy"
    assert observation_freshness("test", row, late, [])["status"] == "warning"


@pytest.mark.parametrize(
    "row",
    [
        rate("dff"),
        rate("sofr", "other"),
        dict(rate("effr"), sourceSeriesId="DFF"),
        dict(rate("us_m2"), sourceSeriesId="M2NS", frequency="monthly"),
        dict(rate("us_real_gdp_yoy"), sourceSeriesId="GDPC1", frequency="quarterly"),
        dict(rate("us_cfnai"), sourceSeriesId="CFNAI", frequency="monthly"),
        dict(spread("sofr_effr_spread", "effr"), qualityFlags=[]),
    ],
)
def test_unrelated_series_and_unverified_joins_keep_default_policy(row):
    assert expected_publication_date(row, WEEKEND) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "degraded"},
        {"isStale": True},
        {"qualityFlags": ["upstream_refresh_failed"]},
        {"qualityFlags": ["upstream_not_ready"]},
    ],
)
def test_on_time_observation_does_not_clear_failed_collection(changes):
    result = observation_freshness("test", dict(rate("effr"), **changes), WEEKEND, [])
    assert result["status"] in {"warning", "error"}
