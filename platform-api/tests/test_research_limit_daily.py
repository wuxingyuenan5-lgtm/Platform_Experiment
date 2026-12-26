from datetime import UTC, datetime


def test_daily_shares_require_adjacent_trade_dates(monkeypatch):
    from app import data_audit_calendar as cal
    from app import research_etf_turnover as turnover

    monkeypatch.setattr(
        cal, "cached_sessions", lambda d: ["2026-12-17", "2026-12-18", "2026-12-21"]
    )
    days = {"2026-12-17": {"A": 10}, "2026-12-21": {"A": 20}}
    monkeypatch.setattr(turnover, "read_local_json", lambda path: {"days": days})
    item = {"code": "A", "date": "20261221", "group": "core", "price": 3, "subscr_net_yi": 99}
    data = {"items": [item], "shares_history": {}}
    turnover._apply_daily_shares(data)
    assert item["subscr_net_yi"] is None and data["confirmed_shares"] == 0
    days["2026-12-18"] = {"A": 20}
    turnover._apply_daily_shares(data)
    assert item["subscr_net_yi"] == 0 and data["confirmed_shares"] == 1


def test_lhb_calendar_independent_of_board(monkeypatch):
    from app import research_public_topics as topics

    monkeypatch.setattr(topics, "cached_sessions", lambda d: ["2026-12-18", "2026-12-21"])
    assert topics.closed_lhb_dates(datetime(2026, 12, 21, 7, 34, tzinfo=UTC)) == ["2026-12-18"]
    assert topics.closed_lhb_dates(datetime(2026, 12, 21, 7, 35, tzinfo=UTC))[0] == "2026-12-21"
