"""Dated cash yields from retained payment events and unadjusted public closes."""

import json
import logging
from calendar import monthrange
from datetime import date
from decimal import Decimal
from functools import lru_cache
from urllib.parse import parse_qs, urlparse

from app.research_capital_handbook import report_day
from app.research_equity_metrics import number
from app.research_local_data import hedge_board_data_root


_LOG = logging.getLogger(__name__)


def _year_before(day):
    year = day.year - 1
    return day.replace(year=year, day=min(day.day, monthrange(year, day.month)[1]))


def cash_yields(rows, closes, codes, day):
    """Include positive A-share distributions paid in the trailing year."""
    start = _year_before(date.fromisoformat(day)).isoformat()
    events = {code: {} for code in codes}
    conflicts = set()
    for row in rows:
        symbol = row.get("SECUCODE") or ""
        code, _, market = symbol.partition(".")
        if code not in events or market not in ("SH", "SZ") or row.get("SECURITYTYPE") != "A股":
            continue
        amount = number(row.get("DIVCASHPSBFTAX"))
        if amount is None or amount <= 0 or not row.get("DIVPAYDATE"):
            continue
        try:
            paid = report_day(row["DIVPAYDATE"])
        except ValueError:
            continue
        if not start < paid <= day:
            continue
        identity = (row.get("REPORTDATE"), paid, row.get("DIVIMPLANNCDATE"))
        previous = events[code].setdefault(identity, amount)
        if previous != amount:
            conflicts.add(code)
    return {
        code: {"value": sum(events[code].values(), Decimal(0)) / close * 100, "date": day}
        for code, close in closes.items()
        if code in events and code not in conflicts and events[code] and close > 0
    }


@lru_cache(maxsize=2)
def _archived_yields(codes, end, cash_path, cash_revision, close_dir, close_revision):
    cash = json.loads(cash_path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    request = cash["request"]
    options = dict(option.split("=", 1) for option in request["options"].split(","))
    if request.get("args") != "DividendImplementationInfo" or options.get("DateType") != "1":
        return {}
    cutoff = min(end, request["observationDate"], options["EndDate"])
    observations = {}
    conflicts = set()
    for archive in close_dir.glob("*.json"):
        try:
            document = json.loads(archive.read_text(encoding="utf-8-sig"))
            url = urlparse(document["sourceUrl"])
            params = parse_qs(url.query)
            if url.hostname != "push2his.eastmoney.com" or params.get("fqt") != ["0"]:
                continue
            payload = json.loads(document["rawText"]).get("data") or {}
            code = payload.get("code")
            if code not in codes:
                continue
            for line in payload["klines"]:
                day, _, raw_close, *_ = line.split(",")
                if day > cutoff or (close := number(raw_close)) is None or close <= 0:
                    continue
                daily = observations.setdefault(day, {})
                if daily.setdefault(code, close) != close:
                    conflicts.add((day, code))
        except (OSError, ValueError, KeyError, TypeError):
            _LOG.warning("Skipping invalid retained turnover source %s", archive.name)
    for day in sorted(observations, reverse=True):
        if options["StartDate"] > _year_before(date.fromisoformat(day)).isoformat():
            break
        closes = observations[day]
        if len(closes) == len(codes) and not any((day, code) in conflicts for code in codes):
            return cash_yields(cash["data"], closes, codes, day)
    return {}


def read_defense_cash_yields(codes, end):
    if not end:
        return {}
    root = hedge_board_data_root()
    event_dir = root / "research/capital-handbook-choice"
    cash_path = max(event_dir.glob("capital-events-cash-dividends-*.json"), default=None)
    if cash_path is None:
        return {}
    close_dir = root / "raw/research/theme-turnover"
    try:
        return _archived_yields(
            tuple(sorted(codes)),
            end,
            cash_path,
            cash_path.stat().st_mtime_ns,
            close_dir,
            close_dir.stat().st_mtime_ns,
        )
    except (OSError, ValueError, KeyError, TypeError):
        _LOG.warning("Retained cash-dividend snapshot unavailable", exc_info=True)
        return {}
