from decimal import Decimal

import app.research_us_overview as overview


def test_series_daily_change_source_and_staleness_are_explicit():
    result = overview._series(
        "SPY",
        "标普500",
        "美元",
        {"2026-11-26": Decimal("100"), "2026-11-27": Decimal("102")},
        end="2026-11-27",
        status="ready",
        source="Yahoo",
        url="https://example.test",
    )
    assert result["change"] == "2.0000"
    assert result["source"] == "Yahoo"
    assert result["date"] == "2026-11-27"

    stale = overview._series(
        "SPY",
        "标普500",
        "美元",
        {"2026-11-10": Decimal("100")},
        end="2026-11-27",
        status="ready",
        source="Yahoo",
        url=None,
    )
    assert stale["status"] == "stale"


def test_breadth_history_resets_on_missing_day_and_uses_completed_windows():
    prices = {
        "AAA": {
            "2026-11-24": Decimal("100"),
            "2026-11-25": Decimal("101"),
            "2026-11-27": Decimal("103"),
        },
        "BBB": {
            "2026-11-24": Decimal("100"),
            "2026-11-25": Decimal("99"),
            "2026-11-26": Decimal("98"),
            "2026-11-27": Decimal("97"),
        },
    }
    result = overview._breadth_history(
        prices, ["2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"]
    )
    assert result[1]["valid"] == 2
    assert result[2]["valid"] == 1
    assert result[2]["maValid"] == 0


def test_build_overview_aligns_daily_rankings_volume_and_missing_history(monkeypatch):
    monkeypatch.setattr(overview, "SAMPLE", {"AAA", "BBB", "CCC"})
    rows = {
        "AAA": {
            "name": "A",
            "status": "ready",
            "source": "src-a",
            "sourceUrl": "a",
            "history": [],
            "closedVolume": "200",
            "closedVolumeDate": "2026-11-27",
            "volumeAverage20": "100",
        },
        "BBB": {
            "name": "B",
            "status": "ready",
            "source": "src-b",
            "sourceUrl": "b",
            "history": [],
            "closedVolume": "100",
            "closedVolumeDate": "2026-11-26",
            "volumeAverage20": "10",
        },
        "CCC": {
            "name": "C",
            "status": "ready",
            "source": "src-c",
            "sourceUrl": "c",
            "history": [],
            "closedVolume": "300",
            "closedVolumeDate": "2026-11-27",
            "volumeAverage20": "100",
        },
    }
    points = {
        "AAA": {"2026-11-27": Decimal("110")},
        "BBB": {"2026-11-27": Decimal("90")},
        "CCC": {},
    }
    monkeypatch.setattr(
        overview,
        "price_map",
        lambda history, end: (
            points["AAA"]
            if history is rows["AAA"].get("history")
            else points["BBB"]
            if history is rows["BBB"].get("history")
            else points["CCC"]
        ),
    )
    monkeypatch.setattr(
        overview,
        "window_metrics",
        lambda history, sessions, end: {
            "return1": Decimal("2") if history is rows["AAA"]["history"] else Decimal("-1"),
            "return5": Decimal("1"),
            "return20": Decimal("3"),
        },
    )
    monkeypatch.setattr(overview, "market_breadth", lambda *args: {"participation": []})
    monkeypatch.setattr(overview, "_indicators", lambda *args: [])

    result = overview.build_overview(rows, ["2026-11-27"])
    assert [item["symbol"] for item in result["stocks"]["gainers"]] == ["AAA"]
    assert [item["symbol"] for item in result["stocks"]["decliners"]] == ["BBB"]
    assert [item["symbol"] for item in result["stocks"]["active"]] == ["AAA"]
    assert result["stocks"]["volumeCoverage"] == 1


def test_indicators_keep_release_date_and_single_report_change(monkeypatch):
    inputs = {
        symbol: {
            "status": "ready",
            "history": [{"date": "2026-11-27", "value": "100"}],
            "source": "Yahoo",
            "sourceUrl": "u",
        }
        for symbol in ("^VIX", "^VIX3M", "RSP", "IWM", "SPY")
    }
    monkeypatch.setattr(overview, "_macro", lambda key, label, unit, end: {"key": key, "date": end})
    monkeypatch.setattr(
        overview,
        "read_artifact",
        lambda key: (
            {
                "status": "ready",
                "name": "FactSet",
                "url": "factset",
                "reports": [
                    {
                        "reportDate": "2026-11-13",
                        "valuation": {"forward12mPe": "18.3"},
                        "sourceUrl": "old",
                    },
                    {
                        "reportDate": "2026-11-20",
                        "valuation": {"forward12mPe": "17.1"},
                        "sourceUrl": "new",
                    },
                ],
            }
            if key == "sources/us_earnings"
            else {"status": "ready", "rows": []}
        ),
    )
    def read_series(path):
        if "cboe_vixeq_close" in path:
            observations = [
                {"date": "2014-06-19", "value": "30"},
                {"date": "2026-11-25", "value": "30"},
                {"date": "2026-11-26", "value": "32"},
                {"date": "2026-11-27", "value": "36"},
            ]
        elif "cboe_vix_close" in path:
            observations = [
                {"date": "2014-06-19", "value": "20"},
                {"date": "2026-11-25", "value": "20"},
                {"date": "2026-11-26", "value": "0"},
                {"date": "2026-11-27", "value": "20"},
            ]
        else:
            return {}
        return {"status": "ready", "source": "Cboe", "observations": observations}

    monkeypatch.setattr(overview, "read_local_json", read_series)

    result = overview._indicators(inputs, ["2026-11-25", "2026-11-26", "2026-11-27"])
    assert [item["key"] for item in result[:3]] == ["^VIX", "VIXEQ/VIX", "^VIX/^VIX3M"]
    assert all(item["key"] != "MAGS/SPY" for item in result)
    ratio = result[1]
    assert ratio["value"] == "1.8000"
    assert ratio["status"] == "ready"
    assert ratio["source"] == "Cboe"
    assert [row["date"] for row in ratio["history"]] == [
        "2014-06-19", "2026-11-25", "2026-11-27"
    ]
    pe = next(item for item in result if item["key"] == "forward-pe")
    assert pe["value"] == "17.1000"
    assert pe["sourceUrl"] == "new"
