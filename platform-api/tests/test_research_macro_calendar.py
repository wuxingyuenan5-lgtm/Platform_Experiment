from datetime import date

from app import research_macro_calendar as calendar


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_macro_calendar_normalizes_baidu_rows_and_paginates(monkeypatch):
    calls = []

    def fake_get(url, *, params, timeout, follow_redirects, **kwargs):
        calls.append(params)
        if params["pn"] == 0:
            return _Response(
                {
                    "ResultCode": "0",
                    "Result": {
                        "calendarInfo": [
                            {
                                "date": "2026-11-30",
                                "hasMore": "1",
                                "list": [
                                    {
                                        "time": "08:30",
                                        "region": "美国",
                                        "title": "CPI",
                                        "star": "3",
                                        "pubVal": "未公布",
                                        "indicateVal": "3.1",
                                        "formerVal": "3.0",
                                    }
                                ],
                            }
                        ]
                    },
                }
            )
        return _Response(
            {
                "ResultCode": "0",
                "Result": {
                    "calendarInfo": [
                        {
                            "date": "2026-11-30",
                            "hasMore": "0",
                            "list": [
                                {
                                    "time": "10:00",
                                    "region": "中国",
                                    "title": "PMI",
                                    "star": "2",
                                    "pubVal": "50.1",
                                    "indicateVal": None,
                                    "formerVal": "49.8",
                                }
                            ],
                        }
                    ]
                },
            }
        )

    monkeypatch.setattr(calendar.httpx, "get", fake_get)
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 30), date(2026, 11, 30))

    assert result["status"] == "ready"
    assert len(result["rows"]) == 2
    assert result["rows"][0]["event"] == "CPI"
    assert result["rows"][0]["forecast"] == "3.1"
    assert [call["pn"] for call in calls] == [0, 1]


def test_macro_calendar_cache_avoids_repeated_upstream_calls(monkeypatch):
    calls = 0

    def fake_get(*args, **kwargs):
        nonlocal calls
        calls += 1
        return _Response(
            {
                "ResultCode": "0",
                "Result": {
                    "calendarInfo": [
                        {"date": "2026-11-29", "total": "0", "list": None},
                    ]
                },
            }
        )

    monkeypatch.setattr(calendar.httpx, "get", fake_get)
    calendar._CACHE.clear()
    args = (date(2026, 11, 29), date(2026, 11, 29))
    assert calendar.read_macro_calendar(*args)["status"] == "no_data"
    assert calendar.read_macro_calendar(*args)["status"] == "no_data"
    assert calls == 1


def test_real_empty_list_null_is_valid_and_missing_date_uses_requested_day(monkeypatch):
    def fake_get(url, *, params, **kwargs):
        return _Response(
            {
                "ResultCode": "0",
                "Result": {
                    "calendarInfo": [
                        {
                            "date": params["start_date"],
                            "hasMore": "0",
                            "total": "1",
                            "list": [{"title": "event", "pubVal": "未公布"}],
                        }
                    ]
                },
            }
        )

    monkeypatch.setattr(calendar.httpx, "get", fake_get)
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 29), date(2026, 11, 29))
    assert result["status"] == "ready"
    assert result["rows"][0]["date"] == "2026-11-29"
    assert result["rows"][0]["actual"] == "未公布"


def test_empty_list_null_is_no_data(monkeypatch):
    monkeypatch.setattr(
        calendar.httpx,
        "get",
        lambda *args, **kwargs: _Response(
            {
                "ResultCode": "0",
                "Result": {"calendarInfo": [{"date": "2026-11-29", "list": None, "total": "0"}]},
            }
        ),
    )
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 29), date(2026, 11, 29))
    assert result["status"] == "no_data"
    assert result["rows"] == []


def test_failed_date_is_partial_and_not_cached_when_all_empty(monkeypatch):
    calls = 0

    def fake_get(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise ValueError("upstream secret detail")

    monkeypatch.setattr(calendar.httpx, "get", fake_get)
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 28), date(2026, 11, 29))
    assert result["status"] == "error"
    assert len(result["errors"]) == 2
    assert "secret" not in str(result)
    calendar.read_macro_calendar(date(2026, 11, 28), date(2026, 11, 29))
    assert calls == 2


def test_page_limit_is_partial(monkeypatch):
    def fake_get(*args, **kwargs):
        return _Response(
            {
                "ResultCode": "0",
                "Result": {
                    "calendarInfo": [
                        {
                            "date": "2026-11-25",
                            "hasMore": "1",
                            "list": [{"title": "x"}],
                        }
                    ]
                },
            }
        )

    monkeypatch.setattr(calendar.httpx, "get", fake_get)
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 25), date(2026, 11, 25))
    assert result["status"] == "partial"
    assert result["errors"][0]["date"] == "2026-11-25"


def test_range_continuation_failure_preserves_zero_and_marks_missing_date(monkeypatch):
    def request(start, end, page):
        if page:
            raise ValueError("bad response")
        return [
            {
                "date": "2026-11-25",
                "total": "2",
                "list": [
                    {"title": "制造业", "pubVal": 0, "indicateVal": None},
                ],
            }
        ]

    monkeypatch.setattr(calendar, "_request", request)
    calendar._CACHE.clear()
    result = calendar.read_macro_calendar(date(2026, 11, 25), date(2026, 11, 26))
    assert result["status"] == "partial"
    assert result["rows"][0]["actual"] == 0
    assert result["rows"][0]["forecast"] is None
    assert {error["date"] for error in result["errors"]} == {"2026-11-25", "2026-11-26"}
