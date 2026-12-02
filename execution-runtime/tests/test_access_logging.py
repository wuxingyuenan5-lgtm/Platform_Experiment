from __future__ import annotations

import logging

from app.access_logging import MarketEventsAccessLogFilter


def access_record(*args: object) -> logging.LogRecord:
    record = logging.LogRecord(
        name="uvicorn.access",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='%s - "%s %s HTTP/%s" %d',
        args=args,
        exc_info=None,
    )
    return record


def test_market_events_filter_suppresses_only_successful_get_polls() -> None:
    access_filter = MarketEventsAccessLogFilter()

    assert not access_filter.filter(
        access_record("127.0.0.1", "GET", "/v1/market-data/events?after=10", "1.1", 200)
    )
    assert access_filter.filter(
        access_record("127.0.0.1", "GET", "/v1/market-data/events", "1.1", 304)
    )
    assert access_filter.filter(
        access_record("127.0.0.1", "POST", "/v1/market-data/events", "1.1", 200)
    )
    assert access_filter.filter(
        access_record("127.0.0.1", "GET", "/v1/market-data/snapshot", "1.1", 200)
    )
    assert access_filter.filter(access_record("malformed"))
    assert access_filter.filter(
        access_record("127.0.0.1", "GET", "/v1/market-data/events", "1.1", "200")
    )
