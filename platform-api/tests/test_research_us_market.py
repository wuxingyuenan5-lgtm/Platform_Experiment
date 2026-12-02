from datetime import UTC, date, datetime, timedelta

import pytest

from app.research_us_market import build_us_market_read_model


def row(symbol, values, *, status="ready"):
    return {
        "symbol": symbol,
        "name": symbol,
        "status": status,
        "history": values,
        "source": "test",
        "sourceUrl": "https://example.test",
    }


def snapshot(monkeypatch, rows, *, status="ready", retrieved_at=None):
    monkeypatch.setattr(
        "app.research_us_market.read_dataset",
        lambda dataset: {
            "status": status,
            "retrievedAt": retrieved_at or datetime.now(UTC).isoformat(),
            "rows": rows,
        },
    )
    monkeypatch.setattr("app.research_us_market.build_overview", lambda inputs, sessions: None)


def history(*pairs):
    return [{"date": day, "value": str(value)} for day, value in pairs]


def test_read_model_covers_benchmarks_sectors_styles_and_period_leadership(monkeypatch):
    values = history(
        ("2025-12-31", 100),
        ("2026-11-24", 101),
        ("2026-11-25", 102),
        ("2026-11-26", 103),
        ("2026-11-27", 104),
    )
    snapshot(monkeypatch, [row("SPY", values), row("XLB", values), row("IWF", values)])

    model = build_us_market_read_model()

    assert model["market"] == "us"
    assert {item["symbol"] for item in model["benchmarks"]} == {
        "SPY",
        "^NDX",
        "^DJI",
        "IWM",
        "MDY",
        "QQQ",
        "DIA",
    }
    assert len(model["sectors"]) == 11
    assert len(model["styles"]) == 6
    assert model["participation"]["d1"] == {
        "positive": 1,
        "negative": 0,
        "available": 1,
        "expected": 11,
    }
    assert model["leadership"]["d1"][0]["symbol"] == "XLB"
    assert model["sectors"][0]["excessReturns"]["d1"] == "0.0000"


def test_twenty_session_rank_is_distinct_from_month_and_requires_full_window(monkeypatch):
    sessions = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(22)]
    benchmark = history(*[(day, 100) for day in sessions])
    sector = history(*[(day, 100 + i) for i, day in enumerate(sessions)])
    snapshot(monkeypatch, [row("SPY", benchmark), row("XLB", sector), row("XLC", sector[2:])])

    market = build_us_market_read_model()
    first, second = market["sectors"][:2]
    assert first["periodReturns"]["d20"] == first["excessReturns"]["d20"] == "19.8020"
    assert first["periodReturns"]["m1"] == "21.0000"
    assert second["periodReturns"]["d20"] is None
    assert [item["symbol"] for item in market["leadership"]["d20"]] == ["XLB"]


def test_missing_mid_window_close_preserves_gap_and_excludes_that_window(monkeypatch):
    spy = history(
        ("2026-11-20", 100),
        ("2026-11-23", 101),
        ("2026-11-24", 102),
        ("2026-11-25", 103),
        ("2026-11-26", 104),
        ("2026-11-27", 105),
    )
    sector = history(
        ("2026-11-20", 100),
        ("2026-11-23", 101),
        ("2026-11-24", 102),
        ("2026-11-26", 104),
        ("2026-11-27", 105),
    )
    snapshot(monkeypatch, [row("SPY", spy), row("XLB", sector)])

    item = build_us_market_read_model()["sectors"][0]

    assert item["observationDate"] == "2026-11-27"
    assert item["periodReturns"]["d5"] is None
    assert item["periodReturns"]["d1"] == "0.9615"
    assert item["excessReturns"]["d1"] == "0.0000"


def test_duplicate_and_unordered_dates_are_deduplicated_by_last_observation(monkeypatch):
    spy = history(
        ("2026-11-26", 103),
        ("2026-11-24", 100),
        ("2026-11-25", 101),
        ("2026-11-27", 105),
        ("2026-11-27", 106),
    )
    snapshot(monkeypatch, [row("SPY", spy)])

    item = build_us_market_read_model()["benchmarks"][0]

    assert item["observationDate"] == "2026-11-27"
    assert item["close"] == "106"
    assert [point["date"] for point in item["history"]] == [
        "2026-11-24",
        "2026-11-25",
        "2026-11-26",
        "2026-11-27",
    ]


def test_ytd_uses_last_prior_year_close_not_first_prior_year_point(monkeypatch):
    values = history(
        ("2025-12-01", 80),
        ("2025-12-30", 95),
        ("2025-12-31", 100),
        ("2026-01-02", 110),
        ("2026-11-27", 125),
    )
    snapshot(monkeypatch, [row("SPY", values)])

    item = build_us_market_read_model()["benchmarks"][0]

    assert item["periodReturns"]["ytd"] == "25.0000"


def test_ytd_is_missing_without_previous_year_anchor(monkeypatch):
    values = history(("2026-01-02", 100), ("2026-11-27", 125))
    snapshot(monkeypatch, [row("SPY", values)])

    assert build_us_market_read_model()["benchmarks"][0]["periodReturns"]["ytd"] is None


@pytest.mark.parametrize(
    ("status", "expected"),
    [("stale", "stale"), ("ready", "stale")],
)
def test_stale_snapshot_or_old_endpoint_is_marked_stale(monkeypatch, status, expected):
    values = history(("2025-11-27", 100), ("2025-11-28", 101))
    snapshot(monkeypatch, [row("SPY", values)], status=status)

    assert build_us_market_read_model()["status"] == expected


def test_missing_spy_completed_history_returns_no_data(monkeypatch):
    snapshot(monkeypatch, [row("XLB", history(("2026-11-27", 100)))])

    model = build_us_market_read_model()

    assert model["status"] == "no_data"
    assert model["asOf"] is None
    assert model["benchmarks"] == []
    assert model["sectors"] == []


def test_instrument_exposes_moving_average_52w_and_one_year_metrics(monkeypatch):
    start = date(2025, 1, 2)
    values = history(
        *[((start + timedelta(days=i)).isoformat(), 100 + i * 0.1) for i in range(260)]
    )
    snapshot(monkeypatch, [row("SPY", values), row("XLB", values)])

    item = build_us_market_read_model()["sectors"][0]

    assert item["movingAverages"]["d20"] is not None
    assert item["movingAverageDistancePct"]["d200"] is not None
    assert item["high52w"] is not None
    assert item["low52w"] is not None
    assert item["distanceFrom52wHighPct"] == "0.0000"
    assert item["oneYearReturnPct"] is not None


def test_moving_average_participation_marks_short_history_as_unavailable(monkeypatch):
    values = history(
        ("2026-11-24", 100), ("2026-11-25", 101), ("2026-11-26", 102), ("2026-11-27", 103)
    )
    snapshot(monkeypatch, [row("SPY", values), row("XLB", values)])

    model = build_us_market_read_model()

    assert model["movingAverageParticipation"]["d50"] == {
        "above": 0,
        "available": 0,
        "expected": 11,
    }
    assert "insufficient_d50_history" in model["sectors"][0]["qualityFlags"]


def test_technical_windows_do_not_fill_a_missing_common_session(monkeypatch):
    start = date(2025, 1, 2)
    spy_pairs = [((start + timedelta(days=i)).isoformat(), 100 + i * 0.1) for i in range(260)]
    missing_day = (start + timedelta(days=250)).isoformat()
    sector_pairs = [pair for pair in spy_pairs if pair[0] != missing_day]
    snapshot(monkeypatch, [row("SPY", history(*spy_pairs)), row("XLB", history(*sector_pairs))])

    item = build_us_market_read_model()["sectors"][0]

    assert item["status"] == "ready"
    assert item["movingAverages"]["d20"] is None
    assert item["high52w"] is None
    assert item["oneYearReturnPct"] is not None
    assert item["qualityFlags"].count("insufficient_52w_history") == 1


def test_short_single_instrument_history_does_not_borrow_spy_window(monkeypatch):
    start = date(2025, 1, 2)
    spy_pairs = [((start + timedelta(days=i)).isoformat(), 100 + i * 0.1) for i in range(260)]
    short_pairs = spy_pairs[-30:]
    snapshot(monkeypatch, [row("SPY", history(*spy_pairs)), row("XLB", history(*short_pairs))])

    item = build_us_market_read_model()["sectors"][0]

    assert item["status"] == "ready"
    assert item["movingAverages"]["d20"] is not None
    assert item["movingAverages"]["d50"] is None
    assert item["high52w"] is None
    assert item["oneYearReturnPct"] is None


def test_overview_projection_is_attached_when_available(monkeypatch):
    values = history(("2025-12-31", 100), ("2026-11-27", 110))
    snapshot(monkeypatch, [row("SPY", values)])
    monkeypatch.setattr(
        "app.research_us_market.build_overview",
        lambda inputs, sessions: {"sessionCount": len(sessions)},
    )

    assert build_us_market_read_model()["overview"] == {"sessionCount": 2}
