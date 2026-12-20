from datetime import date, timedelta
from statistics import fmean

from pytest import approx

from app import research_timing_radar as radar
from app.research_timing_radar import (
    DAILY,
    FACTORS,
    MONTHLY,
    next_session_values,
)
from app.research_timing_radar_model import (
    calculate_factors,
    held_signal,
    month_key,
    monthly_daily,
    monthly_events,
)


def test_monthly_value_is_unavailable_before_release_and_missing_never_neutral():
    dates = ["2026-11-19", "2026-11-20", "2026-12-21"]
    months = [month_key("2026-10-01"), month_key("2026-11-01")]
    assert monthly_daily(dates, months, [1, None]) == [None, 1, None]
    assert held_signal([1, 0, None, -1, 0, 0], 2) == [1, 1, None, -1, -1, 0]


def test_monthly_surprise_triggers_once_and_expires_in_exchange_sessions():
    dates = [
        "2026-02-19",
        "2026-02-24",
        "2026-03-02",
        "2026-03-20",
        "2026-03-23",
        "2026-04-20",
        "2026-04-21",
        "2026-04-22",
        "2026-04-23",
    ]
    releases = {"2026-02-20": 1, "2026-03-20": None, "2026-04-20": -1}
    events = monthly_events(dates, releases)
    assert events == [None, 1, 0, None, None, -1, 0, 0, 0]
    assert held_signal(events, 3) == [None, 1, 1, None, None, -1, -1, -1, 0]


def test_foreign_close_aligns_only_to_the_next_local_session():
    dates = ["2026-12-03", "2026-12-04", "2026-12-07"]
    closes = {"2026-12-03": 31, "2026-12-04": 32, "2026-12-05": 33, "2026-12-07": 34}
    assert next_session_values(dates, closes) == {"2026-12-04": 31, "2026-12-07": 33}


def test_missing_total_return_does_not_remove_a_price_index_session(monkeypatch):
    observations = {
        DAILY["benchmark"]: {"2026-12-02": 100, "2026-12-04": 102},
        DAILY["price"]: {"2026-12-02": 90, "2026-12-03": 91, "2026-12-04": 92},
        DAILY["chinaCds"]: {"2026-12-02": 33},
    }
    monkeypatch.setattr(radar, "load", lambda source: observations.get(source, {}).copy())
    payload = radar._read.__wrapped__(())
    assert payload["dates"] == ["2026-12-02", "2026-12-03", "2026-12-04"]
    assert payload["benchmarks"]["benchmark"] == [100, None, 102]
    cds = next(factor for factor in payload["factors"] if factor["key"] == "chinaCds")
    assert cds["values"] == [None, 33, None]


def test_pb_follows_index_valuation_without_second_feed_or_carry_forward(monkeypatch):
    days = ["2026-12-16", "2026-12-17", "2026-12-18"]
    files = {
        DAILY["price"][0]: {"observations": [{"date": d, "value": 100} for d in days]},
        "public/v1/equity/sources/choice_index_000906.json": {
            "rows": [{"date": days[0], "pb": "1.4352"}, {"date": days[2], "pb": "1.4331"}]
        },
    }
    reads = []

    def read(path):
        reads.append(path)
        return files.get(path, {})

    monkeypatch.setattr(radar, "read_local_json", read)
    result = radar._read.__wrapped__(())
    assert next(f for f in result["factors"] if f["key"] == "pb")["values"] == [
        1.4352,
        None,
        1.4331,
    ]
    assert not any("timing_csi800_pb" in path for path in reads)


def test_21_factor_paths_keep_scores_bounded_and_inputs_unmixed():
    dates = [(date(2025, 1, 1) + timedelta(days=i)).isoformat() for i in range(390)]
    daily = {key: {} for key in DAILY}
    monthly = {key: {} for key in MONTHLY}
    monthly["cpiLevel"] = {}
    daily["price"] = dict(zip(dates, range(100, 490), strict=True))
    daily["turnover"] = dict(zip(dates, range(100, 490), strict=True))
    daily["optionVix"] = dict(zip(dates, range(10, 400), strict=True))
    daily["etf50"] = dict(zip(dates, range(100, 490), strict=True))
    result = calculate_factors(dates, daily, monthly)
    assert set(result) == {factor[0] for factor in FACTORS}
    assert result["optionVix"][1][250] is None
    assert result["optionVix"][1][-1] == -1
    assert result["marginChange"][1][-1] is None
    assert result["priceTrend"][1][-1] in (0, 0.5, 1)
    assert result["priceTrend"][0][-1] == approx(
        (fmean(range(370, 490)) / fmean(range(250, 490)) - 1) * 100
    )
    assert all(
        -1 <= score <= 1 for _, scores in result.values() for score in scores if score is not None
    )
