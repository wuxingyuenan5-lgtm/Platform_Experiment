import json
from datetime import UTC, datetime
from decimal import Decimal

from app.auth import permission_for_request
from app.database import initialize_database
from app.strategy_research_database import connection
from app.strategy_research_policy import cross_spread_scenario
from app.strategy_research_projection import DAY_MS, cross_spread_history
from app.strategy_research_schemas import CrossSpreadScenario


def test_chart_recovers_observed_minutes_without_filling_market_data_gaps():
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
    assert data["archiveThrough"] == start + 21 * 60_000 + 59_000
    assert [row["sample"] for row in data["points"]] == [
        "minute_close",
        "partial_minute_close",
    ]
    assert all(row["midSpread"] == "-0.123456789012345678" for row in data["points"])
    assert data["distribution"]["sampleCount"] == 1
    assert Decimal(data["distribution"]["p50"]) == Decimal("-0.123456789012345678")
    assert all(
        Decimal(data["distribution"][key]) == Decimal("-0.123456789012345678")
        for key in ("p25", "p75")
    )
    assert data["bucketMs"] == 900_000
    assert cross_spread_history("30d", now, "5m")["bucketMs"] == 300_000
    assert cross_spread_history("30d", now, "1d")["points"] == [
        data["points"][0] | {"bucket": start}
    ]
    assert data["sessionDistribution"]["asia"]["sampleCount"] == 1
    assert data["sessionDistribution"]["europe"]["p50"] is None
    assert data["sessionDistribution"]["us"]["sampleCount"] == 0
    assert cross_spread_history("30d", now, "1d")["sessionDistribution"] is None
    recent = cross_spread_history("7d", now)
    assert recent["points"] == []
    assert recent["archiveThrough"] == data["archiveThrough"]
    assert cross_spread_history("90d", now)["windowStart"] == now - 90 * DAY_MS
    assert cross_spread_history("all", now)["windowStart"] == start + 5_000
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


def test_synchronised_closes_never_enter_executable_quote_statistics():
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
    assert data["closePoints"] == [
        {
            "at": close_at,
            "bucket": close_at - 300_000,
            "spread": "8.85",
            "fromTicks": False,
        }
    ]
    assert data["points"] == [] and data["distribution"]["sampleCount"] == 0
    assert data["archiveThrough"] is None
