import json
from datetime import UTC, datetime
from decimal import Decimal

from app.auth import permission_for_request
from app.database import initialize_database
from app.strategy_research_database import connection
from app.strategy_research_policy import cross_spread_scenario
from app.strategy_cross_spread_carry import cross_spread_carry
from app.strategy_research_projection import DAY_MS, cross_spread_history
from app.strategy_research_schemas import CrossSpreadScenario


def test_close_history_excludes_quote_observations_and_unmatched_candles():
    initialize_database()
    now = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
    start = now - 20 * DAY_MS
    values = {
        key: {"close": "-0.123456789012345678"} for key in ("midSpread", "buySpread", "sellSpread")
    }

    def minute(offset, *quality):
        at = start + offset * 60_000
        return (
            "spread_minute",
            "cross-gold",
            at,
            json.dumps(
                {
                    "values": values,
                    "lastObservedMs": at + 59_000,
                    "quality": quality,
                }
            ),
        )

    point = (
        "spread_valid",
        "cross-gold",
        start + 5_000,
        json.dumps(
            {
                "ohlc": values,
                "timeMs": str(start + 5_000),
                "quality": [],
            }
        ),
    )
    with connection() as db:
        db.executemany(
            "INSERT INTO research_strategy_projection VALUES(?,?,?,?)",
            [
                point,
                minute(1),
                minute(2, "observation_gap"),
                minute(21, "observation_gap", "collector_partial_minute"),
                minute(41, "observation_gap", "stale_quote"),
                minute(61, "clock_unverified"),
                ("historical_candle", "XAUTUSDT:linear:trade", start + DAY_MS, '{"close":"999"}'),
                ("mt5_history_quote", "cross-gold", start + DAY_MS, '{"bid":"1000"}'),
            ],
        )

    data = cross_spread_history("30d", now)
    assert data["windowStart"] == now - 30 * DAY_MS
    assert data["archiveThrough"] is None
    assert data["points"] == data["closePoints"] == []
    assert data["referenceMt5Close"] is None
    assert data["distribution"]["sampleCount"] == 0
    assert data["distribution"]["p50"] is None
    assert data["bucketMs"] == 900_000
    assert cross_spread_history("30d", now, "5m")["bucketMs"] == 300_000
    assert cross_spread_history("30d", now, "1d")["distribution"]["mean"] is None
    assert cross_spread_history("90d", now)["windowStart"] == now - 90 * DAY_MS
    assert cross_spread_history("all", now)["windowStart"] == now
    assert cross_spread_history("3y", now)["windowStart"] == int(
        datetime(2023, 12, 1, tzinfo=UTC).timestamp() * 1000
    )


def test_cross_scenario_buy_sell_break_even_and_unknown_costs():
    assert (
        permission_for_request("POST", "/api/v1/research/strategies/cross-spread/scenario")
        == "research.read"
    )

    def evaluate(**overrides):
        return cross_spread_scenario(
            CrossSpreadScenario(
                **{
                    "direction": "sell_spread",
                    "quantity": "5",
                    "entrySpread": "8",
                    "exitSpread": "3",
                    "tradingFees": "8",
                    "additionalExecutionCost": "2",
                    "carryCash": "-1",
                    "fxAssumption": "explicit_1_to_1",
                    **overrides,
                }
            )
        )

    assert evaluate() == {"pricePnl": "25", "netPnl": "14", "breakEvenExitSpread": "5.8"}
    assert evaluate(direction="buy_spread", entrySpread="3", exitSpread="8") == {
        "pricePnl": "25",
        "netPnl": "14",
        "breakEvenExitSpread": "5.2",
    }
    assert evaluate(carryCash=None) == {
        "pricePnl": "25",
        "netPnl": None,
        "breakEvenExitSpread": None,
    }
    assert (
        evaluate(tradingFees="0", additionalExecutionCost="0", carryCash="1.25")["netPnl"]
        == "26.25"
    )


def test_synchronised_closes_own_chart_and_distribution():
    initialize_database()
    now = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() * 1000)
    close_at = now - DAY_MS
    values = [
        ("mt5_research_candle", "XAUUSD+:M5", close_at, '{"close":"4171.20"}'),
        ("funding_research_candle", "XAUTUSDT:linear:trade:5", close_at, '{"close":"4180.05"}'),
        (
            "funding_research_candle",
            "XAUTUSDT:linear:trade:5",
            close_at - 300_000,
            '{"close":"4184"}',
        ),
        ("mt5_research_candle", "XAUUSD.s:M5", close_at - 300_000, '{"close":"4150"}'),
    ]
    with connection() as db:
        db.executemany("INSERT INTO research_strategy_projection VALUES(?,?,?,?)", values)
    data = cross_spread_history("all", now, "5m")
    assert data["windowStart"] == close_at
    assert data["referenceMt5Close"] == "4171.20"
    assert data["closePoints"] == [
        {
            "at": close_at,
            "bucket": close_at - 300_000,
            "spread": "8.85",
            "ratePct": "0.21216916",
            "fromTicks": False,
        }
    ]
    assert data["points"] == []
    assert data["distribution"]["sampleCount"] == 1
    assert Decimal(data["distribution"]["p50"]) == Decimal("8.85")
    assert data["distribution"]["mean"] == "8.85"
    assert Decimal(data["distribution"]["stdDev"]) == Decimal(0)
    assert data["distribution"]["latestPercentile"] == "0.5"
    assert data["archiveThrough"] == close_at


def test_cross_spread_modes_keep_a_weekend_distinct_from_missing_open_quotes():
    initialize_database()

    def stamp(day, hour, minute=0):
        return int(datetime(2026, 12, day, hour, minute, tzinfo=UTC).timestamp() * 1000)

    fri_open = stamp(3, 23, 5)
    fri_close = stamp(4, 22)
    weekend = stamp(5, 12)
    mon_first = stamp(6, 23, 5)
    open_gap = stamp(6, 23, 15)
    matched = [fri_open, fri_close - 300_000, fri_close, mon_first, mon_first + 300_000, stamp(6, 23, 20)]
    with connection() as db:
        db.executemany(
            "INSERT INTO research_strategy_projection VALUES(?,?,?,?)",
            [
                ("mt5_research_candle", "XAUUSD+:M5", at,
                 json.dumps({"close": "100", "nativeOpenTime": at // 1000 + 7200 - 300}))
                for at in matched
            ] + [
                ("funding_research_candle", "XAUTUSDT:linear:trade:5", at,
                 json.dumps({"close": "110" if at == weekend else "102"}))
                for at in [*matched, weekend, open_gap]
            ],
        )

    now = stamp(7, 1)
    raw = cross_spread_history("all", now, "5m", "raw")
    initial = cross_spread_history("all", now, "5m")
    filtered = cross_spread_history("all", now, "5m", "filtered")
    raw_by_time = {point["at"]: point for point in raw["closePoints"]}
    assert raw_by_time[weekend]["spread"] == "10"
    assert raw_by_time[weekend]["mt5CarryAt"] == fri_close
    assert open_gap not in raw_by_time
    assert [point["at"] for point in initial["closePoints"]] == matched
    assert not next(p for p in initial["closePoints"] if p["at"] == mon_first).get("breakBefore")
    assert initial["closePoints"][-1]["breakBefore"] is True
    assert [point["at"] for point in filtered["closePoints"]] == [
        fri_close - 300_000, mon_first + 300_000, stamp(6, 23, 20)
    ]
    assert not filtered["closePoints"][1].get("breakBefore")
    assert raw["distribution"]["sampleCount"] == len(matched) + 1
    assert filtered["distribution"]["sampleCount"] == 3


def test_carry_uses_broker_wednesday_cutoff_and_annualizes_only_complete_windows():
    initialize_database()
    # Wednesday 24:00 UTC+2 lands on Thursday 06:00 in Beijing.
    stamp = int(datetime(2026, 12, 9, 22, tzinfo=UTC).timestamp() * 1000)
    spec = {
        "observedAt": "2026-12-09T21:50:00+00:00",
        "long": "-100", "short": "30", "mode": 1, "rolloverDay": 3,
        "weekday": 3, "settlesAt": stamp, "point": "0.01",
        "contractSize": "100", "referencePrice": "4000",
    }
    start = int(datetime(2026, 12, 9, 16, tzinfo=UTC).timestamp() * 1000)
    with connection() as db:
        db.execute("INSERT INTO research_strategy_projection VALUES(?,?,?,?)",
                   ("mt5_inventory_fee", "XAUUSD+", start - 86_400_000, json.dumps(spec)))
        db.executemany(
            "INSERT INTO research_strategy_projection VALUES(?,?,?,?)",
            [("funding_settlement", "XAUTUSDT", start + i * 14_400_000,
              json.dumps({"payload": {"fundingRate": "0.0001",
                          "fundingRateTimestamp": str(start + i * 14_400_000)},
                          "quality": []})) for i in range(6)],
        )

    report = cross_spread_carry(datetime(2026, 12, 11, 3, tzinfo=UTC))
    assert report["through"] == "2026-12-10"
    day, week, *_ = report["windows"]
    assert day["funding"]["long"] == "-0.0006"
    assert day["funding"]["short"] == "0.0006"
    assert day["funding"]["status"] == "complete"
    assert Decimal(day["inventory"]["long"]) == Decimal("-0.00075")
    assert Decimal(day["inventory"]["short"]) == Decimal("0.000225")
    assert Decimal(day["inventory"]["annualizedLong"]) == Decimal("-0.27375")
    assert week["inventory"]["status"] == "partial"
    assert week["inventory"]["observed"] == 1
    assert week["inventory"]["expected"] == 5
    assert week["inventory"]["annualizedLong"] is None
