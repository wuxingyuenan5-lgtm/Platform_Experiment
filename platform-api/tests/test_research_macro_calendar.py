from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app import research_macro_calendar as calendar


DAY = date(2026, 12, 10)
BEIJING = timezone(timedelta(hours=8))


def event(hour=3, **fields):
    return {
        "public_date": int(datetime(2026, 12, 10, hour, tzinfo=BEIJING).timestamp()),
        "title": "FOMC rate decision",
        "country": "US",
        "calendar_type": "FD",
        "importance": 4,
        "period": "day",
        "actual": 0,
        "forecast": "4.25",
        "previous": "4",
        "unit": "%",
        **fields,
    }


@pytest.fixture(autouse=True)
def reset_cache():
    calendar._CACHE.clear()
    yield
    calendar._CACHE.clear()


def test_calendar_uses_beijing_bounds_and_keeps_economic_release_values(monkeypatch):
    calls = []

    def get(url, *, params, **kwargs):
        calls.append(params)
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={"code": 20000, "data": {"items": [
                event(21, title="CPI", actual="", previous=None),
                event(calendar_type="FE", title="Conference"),
                event(deleted_at=1),
                event(public_date=params["start"] - 1),
                event(),
            ]}},
        )

    monkeypatch.setattr(calendar.httpx, "get", get)
    result = calendar.read_macro_calendar(DAY, DAY)

    assert calls == [{
        "start": int(datetime(2026, 12, 10, 0, 0, 0, tzinfo=BEIJING).timestamp()),
        "end": int(datetime(2026, 12, 10, 23, 59, 59, tzinfo=BEIJING).timestamp()),
    }]
    assert result["source"] == calendar._SOURCE
    assert result["status"] == "ready"
    decision, cpi = result["rows"]
    assert (decision["date"], decision["time"], decision["region"]) == ("2026-12-10", "03:00", "US")
    assert (decision["actual"], decision["forecast"], decision["previous"], decision["importance"]) == (
        "0%", "4.25%", "4%", 4
    )
    assert cpi["actual"] is None
    assert cpi["previous"] is None


def test_successful_empty_window_is_cached(monkeypatch):
    calls = []

    def request(start, end):
        calls.append((start, end))
        return []

    monkeypatch.setattr(calendar, "_request", request)
    assert calendar.read_macro_calendar(DAY, DAY)["status"] == "no_data"
    assert calendar.read_macro_calendar(DAY, DAY)["status"] == "no_data"
    assert calls == [(DAY, DAY)]


def test_failed_response_is_not_cached_or_exposed_to_client(monkeypatch):
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return httpx.Response(403, request=httpx.Request("GET", url), text="upstream secret detail")

    monkeypatch.setattr(calendar.httpx, "get", get)
    result = calendar.read_macro_calendar(DAY, DAY + timedelta(days=1))
    assert result["status"] == "error"
    assert len(result["errors"]) == 2
    assert "secret" not in str(result)
    calendar.read_macro_calendar(DAY, DAY + timedelta(days=1))
    assert len(calls) == 2


def test_invalid_event_keeps_valid_events_and_marks_affected_day(monkeypatch):
    monkeypatch.setattr(calendar, "_request", lambda *_: [event(), event(title=None)])
    result = calendar.read_macro_calendar(DAY, DAY + timedelta(days=1))
    assert result["status"] == "partial"
    assert len(result["rows"]) == 1
    assert [err["date"] for err in result["errors"]] == ["2026-12-10"]


def test_calendar_rejects_unbounded_windows():
    with pytest.raises(ValueError, match="macro_calendar_window_too_large"):
        calendar.read_macro_calendar(DAY, DAY + timedelta(days=7))
