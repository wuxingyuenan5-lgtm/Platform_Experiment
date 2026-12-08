from datetime import date, timedelta
from decimal import Decimal

from app import research_industry_strength
from app.research_industry_strength import matrix_rows


def test_industry_rankings_use_exact_session_endpoints_per_period():
    sessions = [
        (date(2026, 10, 26) + timedelta(days=i)).isoformat()
        for i in range(29)
        if (date(2026, 10, 26) + timedelta(days=i)).weekday() < 5
    ][:21]
    assert len(sessions) == 21
    current, prior, five_ago, base = sessions[-1], sessions[-2], sessions[-6], sessions[0]
    catalogue = {"801780.SWI": "银行", "801080.SWI": "电子"}
    closes = {
        "801780.SWI": {current: "120", prior: "125", five_ago: "96", base: "100"},
        "801080.SWI": {current: "100", sessions[-3]: "95", sessions[-7]: "80", base: "80"},
    }
    assert matrix_rows(catalogue, closes, sessions) == [{
        "code": "801780", "name": "银行", "return1": Decimal("-4"),
        "return5": Decimal("25"), "return20": Decimal("20"),
    }, {
        "code": "801080", "name": "电子", "return1": None,
        "return5": None, "return20": Decimal("25"),
    }]


def test_reads_five_session_return_from_previously_published_closes(monkeypatch):
    from app import research_equity_sources

    sessions = [f"2026-11-{day:02}" for day in (12, 13, 16, 17, 18, 19)]
    row = {"code": "801780", "name": "银行", "return1": "-4", "return20": "20"}
    snapshot = {
        "date": sessions[-1],
        "expected": 31,
        "rows": [row],
        "closes": {"801780.SWI": {sessions[0]: "96", sessions[-1]: "120"}},
    }
    monkeypatch.setattr(research_equity_sources, "read_artifact", lambda _: snapshot)
    monkeypatch.setattr(research_industry_strength, "cached_sessions", lambda _: sessions)
    assert research_industry_strength.read_industry_strength()["rows"] == [
        {**row, "return5": Decimal("25")},
    ]
    assert "return5" not in snapshot["rows"][0]
