from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app import research_shenwan_valuation as valuation

BANK = "801780.SWI"
TECH = "801080.SWI"
CATALOGUE = {BANK: "Bank", TECH: "Electronics"}


def row(code, day, **metrics):
    return {
        "code": code,
        "date": day,
        "close": "100",
        "pe": "10",
        "pb": "1",
        "ps": "2",
        "dividend": "4",
        "peLyr": "12",
        **metrics,
    }


def test_shenwan_monthly_merge_replaces_partial_month_without_copying_fields():
    previous = {
        BANK: [{"date": "2026-11-24", "close": "95", "pb": "0.6", "dividend": "4.2"}],
        TECH: [{"date": "2026-10-30", "close": "80", "pb": "3.2"}],
    }
    result = valuation.merge_months(
        previous,
        CATALOGUE,
        [row(BANK, "2026-11-25", pb="0.55"), row(TECH, "2026-11-25", pe="33.59")],
        date(2026, 11, 1),
        date(2026, 11, 25),
    )
    new_bank = row(BANK, "2026-11-25", pb="0.55")
    del new_bank["code"]
    assert result[BANK] == [new_bank]
    assert result[BANK][-1]["dividend"] == "4"
    assert [r["date"] for r in result[TECH]] == ["2026-10-30", "2026-11-25"]
    assert previous[BANK][0]["date"] == "2026-11-24"


@pytest.mark.parametrize(
    ("records", "message"),
    [
        ([row(BANK, "2026-11-25", pe=3)], "1/2"),
        (
            [row(code, "2026-11-25", pe=None, pb=None) for code in CATALOGUE],
            "fields incomplete: 0/2",
        ),
        ([row(BANK, "2026-11-24", pe=3), row(BANK, "2026-11-25", pe=3)], "identity"),
        ([row("801081.SWI", "2026-11-25", pe=3)], "identity"),
    ],
)
def test_requires_complete_latest_valuation_without_foreign_or_duplicate_months(records, message):
    with pytest.raises(ValueError, match=message):
        valuation.merge_months({}, CATALOGUE, records, date(2026, 11, 1), date(2026, 11, 25))


def test_read_only_projection_preserves_historical_missing_values_and_native_frequency(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    stamp = datetime(2026, 11, 26, 1, tzinfo=ZoneInfo("Asia/Shanghai")).isoformat()
    valuation.publish_history(
        CATALOGUE,
        {},
        [
            row(BANK, "2026-10-30", dividend=None),
            row(BANK, "2026-11-25", pb="0.55", peLyr="-1"),
            row(TECH, "2026-11-25", pe="33.59"),
        ],
        date(2026, 10, 1),
        date(2026, 11, 25),
        stamp,
        {"sample": True},
    )
    result = valuation.read_shenwan_valuation()
    bank = next(chart for chart in result["valuationCharts"] if chart["id"] == "801780")
    dividend = next(metric for metric in bank["metrics"] if metric["id"] == "dividend")
    assert dividend["rankFrequency"] == "month"
    assert dividend["history"] == [
        {"date": "2026-10-30", "value": None},
        {"date": "2026-11-25", "value": "4"},
    ]
    static_pe = next(metric for metric in bank["metrics"] if metric["id"] == "peLyr")
    assert static_pe["history"][-1]["value"] == "-1"

    document = valuation.read_artifact(valuation.ARTIFACT)
    document.update(status="stale", officialLatest={
        "date": "2026-11-26", "values": {BANK: {"pe": "11", "pb": "0.57"}},
    })
    valuation.publish_artifact(valuation.ARTIFACT, document)
    projected = valuation.read_shenwan_valuation()
    assert projected["date"] == "2026-11-26"
    assert projected["status"] == "stale"
    bank = next(chart for chart in projected["valuationCharts"] if chart["id"] == "801780")
    metrics = {metric["id"]: metric for metric in bank["metrics"]}
    assert metrics["pe"]["history"][-1] == {"date": "2026-11-26", "value": "11"}
    assert metrics["dividend"]["history"][-1]["date"] == "2026-11-25"
