"""One archived Eastmoney close supplies the review, market overview and daily review."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, date, datetime
from functools import lru_cache
from threading import Lock

from app.a_share_research_policy import calculate_short_term_emotion_rates
from app.research_limit_reference import SOURCE, project_close
from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

ARTIFACT = "public/v1/a-share/eastmoney-limit-board.json"
_ARCHIVE_LOCK = Lock()


def _ratio(n, d):
    return round(100 * n / d, 4) if d else None


@lru_cache(maxsize=1)
def _read_archive(revision):
    if not revision:
        return {}
    return read_local_json(ARTIFACT)["days"]


def _raw():
    return _read_archive(local_json_revision(ARTIFACT))


def archived_limit_dates():
    return sorted(_raw(), reverse=True)


def archived_pools(day):
    return _raw().get(day)


def limit_board_ready(day):
    return day in _raw()


def save_closes(records):
    """Validate the full batch before publishing. Keep prior dates on any failure."""
    for day, raw in records.items():
        if raw["date"] != date.fromisoformat(day).isoformat():
            raise ResearchProviderError("eastmoney_board_wrong_date")
        project_close(raw)
    with _ARCHIVE_LOCK:
        days = {**_raw(), **records}
        write_local_json(
            ARTIFACT, {"source": SOURCE, "updatedAt": datetime.now(UTC).isoformat(), "days": days}
        )


def refresh_limit_board(*, through):
    from app.data_audit_calendar import cached_sessions
    from app.research_providers import FreeResearchProvider

    dates = [d for d in cached_sessions(through) if d <= through]
    if not dates or dates[-1] != through:
        raise ResearchProviderError("eastmoney_board_calendar_unavailable")
    stamp, raw = asyncio.run(FreeResearchProvider().limit_pools(date.fromisoformat(through)))
    if not stamp or stamp.isoformat() != through:
        raise ResearchProviderError("eastmoney_board_not_ready")
    save_closes(
        {through: {**raw, "date": through, "previousDate": dates[-2] if len(dates) > 1 else None}}
    )


@lru_cache(maxsize=1)
def _days(revision):
    return {d: project_close(r) for d, r in _read_archive(revision).items()}


def _groups(day):
    pools = day["pools"]
    today = {r["code"]: r for key in ("broken", "down", "up") for r in pools[key]}
    prior = {r["code"]: r for r in day["previous"]}
    sealed = {r["code"] for r in pools["up"]}
    groups = []
    for level in sorted({r["previousLevel"] for r in prior.values()}, reverse=True):
        stocks = [today.get(code, r) for code, r in prior.items() if r["previousLevel"] == level]
        stocks.sort(key=lambda r: (r["code"] not in sealed, r["status"] != "炸板", r["code"]))
        promoted = sum(r["code"] in sealed for r in stocks)
        groups.append(
            dict(
                label=f"{level}进{level + 1}",
                level=level,
                stocks=stocks,
                total=len(stocks),
                promoted=promoted,
                rate=_ratio(promoted, len(stocks)),
            )
        )
    first = [r for r in pools["up"] if r["streak"] == 1]
    attempts = first + [r for r in pools["broken"] if r["code"] not in prior]
    groups.append(
        dict(
            label="首板",
            level=0,
            stocks=attempts,
            total=len(attempts),
            promoted=len(first),
            rate=_ratio(len(first), len(attempts)),
        )
    )
    return groups


def _metrics(day):
    pools = day["pools"]
    up = len(pools["up"])
    broken = len(pools["broken"])
    consecutive = sum(r["streak"] > 1 for r in pools["up"])
    rates = calculate_short_term_emotion_rates(
        limit_up_count=up,
        broken_board_count=broken,
        today_lianban_count=consecutive,
        yesterday_limit_up_count=len(day["previous"]),
    )
    return dict(
        upLimit=up,
        downLimit=len(pools["down"]),
        broken=broken,
        consecutive=consecutive,
        highest=max((r["streak"] for r in pools["up"]), default=0),
        sealRate=float(rates.seal_rate) if rates.seal_rate is not None else None,
        breakRate=float(rates.break_rate) if rates.break_rate is not None else None,
        promotionRate=float(rates.promotion_rate) if rates.promotion_rate is not None else None,
    )


def _history(day, record):
    m = _metrics(record)
    rates = [r["pct"] for r in record["previous"] if r["pct"] is not None]
    return dict(
        date=day,
        up=m["upLimit"],
        down=m["downLimit"],
        broken=m["broken"],
        highest=m["highest"],
        consecutive=m["consecutive"],
        seal=m["sealRate"],
        priorCount=len(record["previous"]),
        valid=len(rates),
        priorReturn=round(sum(rates) / len(rates), 3) if rates else None,
        leaders=[s["name"] for s in record["pools"]["up"] if s["streak"] == m["highest"]],
    )


def get_limit_board(date: str | None = None):
    days = _days(local_json_revision(ARTIFACT))
    dates = sorted(days, reverse=True)
    selected = date or next(iter(dates), None)
    if selected not in days:
        raise ResearchProviderError("limit_board_archive_unavailable")
    current = days[selected]
    previous = days.get(current["previousDate"])
    now = _metrics(current)
    old = _metrics(previous) if previous else {}
    return dict(
        date=selected,
        dates=dates,
        previousDate=current["previousDate"],
        history=[_history(k, days[k]) for k in dates if k <= selected][:60],
        promotionSample=len(current["previous"]),
        metrics={k: {"current": v, "previous": old.get(k)} for k, v in now.items()},
        pools=current["pools"],
        groups=_groups(current),
        source=SOURCE,
    )


def has_limit_stock(day: str, code: str) -> bool:
    if not re.fullmatch(r"\d{6}", code):
        return False
    current = _raw().get(day)
    return bool(
        current and any(r["c"] == code for k in ("zt", "dt", "zb", "previous") for r in current[k])
    )
