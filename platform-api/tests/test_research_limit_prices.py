from datetime import date, timedelta

import pytest

from app import research_limit_prices as prices


def test_archived_daily_window_and_source_moving_averages():
    end = date(2026, 12, 8)
    items = [
        {
            "date": (end - timedelta(days=n)).isoformat(),
            "o": 5.1,
            "h": 5.5,
            "l": 5,
            "c": 5.2,
            "vol": 34,
            "ma60": 4.9,
            "pct": 1.23,
        }
        for n in reversed(range(120))
    ]
    rows = prices._daily_rows(items, end.isoformat())
    assert len(rows) == 120
    assert (rows[-1]["date"], rows[-1]["ma60"], rows[-1]["volume"]) == ("2026-12-08", 4.9, 34)
    with pytest.raises(ValueError, match="invalid daily chart date"):
        prices._daily_rows(items, "2026-12-07")


def test_chart_cache_key_includes_adjustment_date_and_shares_daily_and_minute_fetch(monkeypatch):
    store, calls = {}, []
    monkeypatch.setattr(prices, "local_json_revision", lambda path: path in store)
    monkeypatch.setattr(prices, "read_local_json", store.__getitem__)
    monkeypatch.setattr(prices, "write_local_json", store.__setitem__)

    def fetch(day, code):
        calls.append((day, code))
        return {
            kind: {"date": day, "code": code, "rows": [{"date": day}]} for kind in ("day", "min")
        }

    monkeypatch.setattr(prices, "_fetch_chart", fetch)
    assert prices.get_limit_prices("2026-12-08", "605388")["date"] == "2026-12-08"
    assert prices.read_limit_chart("2026-12-08", "605388", "min")["date"] == "2026-12-08"
    assert prices.get_limit_prices("2026-12-07", "605388")["date"] == "2026-12-07"
    assert calls == [("2026-12-08", "605388"), ("2026-12-07", "605388")]
