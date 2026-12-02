from __future__ import annotations

import logging


class MarketEventsAccessLogFilter(logging.Filter):
    """Suppress only successful high-frequency market-event poll access logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if (
            record.name != "uvicorn.access"
            or record.levelno != logging.INFO
            or not isinstance(args, tuple)
            or len(args) != 5
        ):
            return True

        _, method, target, _, status_code = args
        return not (
            method == "GET"
            and isinstance(target, str)
            and target.partition("?")[0] == "/v1/market-data/events"
            and status_code == 200
        )
