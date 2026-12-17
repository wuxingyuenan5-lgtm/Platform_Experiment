import pytest

from app.research_limit_prices import _minute_rows


def test_minute_date_price_average_and_volume_in_lots():
    segment = {
        "date": "20261208",
        "items": [{"t": "09:30", "price": 5.21, "avg": 5.21, "vol": 790}],
    }
    assert _minute_rows(segment, "2026-12-08") == [
        {"time": "09:30", "price": 5.21, "average": 5.21, "volume": 790}
    ]
    with pytest.raises(ValueError, match="wrong minute chart date"):
        _minute_rows(segment, "2026-12-07")
    assert _minute_rows({"date": "2026-12-07", "items": []}, "2026-12-07") == []
