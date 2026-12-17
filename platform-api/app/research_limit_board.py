"""Read and archive the dated closing data used by the limit-board dashboard."""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, date, datetime
from functools import lru_cache
from threading import Lock

import httpx

from app.research_limit_reference import REFERENCE_VERSION, SOURCE, read_reference_close
from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

ARTIFACT = "public/v1/a-share/limit-board.json"
METRIC_KEYS = (
    "temperature",
    "upLimit",
    "downLimit",
    "broken",
    "consecutive",
    "sealRate",
    "promotionRate",
    "bigLoss",
    "highest",
    "advances",
    "declines",
    "turnover",
)
LOG = logging.getLogger(__name__)
_ARCHIVE_LOCK = Lock()


def _ratio(numerator, denominator):
    return (
        round(100 * numerator / denominator, 4) if numerator is not None and denominator else None
    )


def _load():
    return read_local_json(ARTIFACT) if local_json_revision(ARTIFACT) else {"days": {}}


def refresh_limit_board(days=None, *, through=None):
    """Archive validated public closes, preserving published days on source failure."""
    with _ARCHIVE_LOCK, httpx.Client(timeout=15, follow_redirects=True) as client:
        eligibility = client.get(SOURCE + "/api/config")
        eligibility.raise_for_status()
        if eligibility.json().get("auth_required") is not False:
            raise ResearchProviderError("limit_board_public_feed_unavailable")
        archive = _load()
        if days is None:
            index = client.get(SOURCE + "/api/dates")
            index.raise_for_status()
            published = sorted(
                {date.fromisoformat(d).isoformat() for d in index.json()["dates"]}, reverse=True
            )
            if through:
                published = [d for d in published if d <= through]
            if not published:
                raise ResearchProviderError("limit_board_archive_dates_unavailable")
            days = [
                d
                for d in published[:12]
                if archive["days"].get(d, {}).get("referenceVersion") != REFERENCE_VERSION
            ]
        failures = []
        dates = {date.fromisoformat(value).isoformat() for value in days}
        with ThreadPoolExecutor(max_workers=3) as workers:
            requests = {
                workers.submit(read_reference_close, client, d.replace("-", "")): d for d in dates
            }
            for job in as_completed(requests):
                day = requests[job]
                try:
                    record = job.result()
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                    LOG.warning("Closing reference for %s unavailable: %s", day, exc)
                    failures.append(day)
                    continue
                archive["days"][day] = record
        if dates.difference(failures):
            archive.update(source=SOURCE, updatedAt=datetime.now(UTC).isoformat())
            write_local_json(ARTIFACT, archive)
        if failures:
            raise ResearchProviderError("limit_board_reference_unavailable:" + ",".join(failures))
        return archive


def _groups(previous, current):
    pools = current["pools"]
    today = {r["code"]: r for pool in pools.values() for r in pool}
    prior = {r["code"]: r for r in previous["pools"]["up"]} if previous else {}
    result = []
    sealed_codes = {s["code"] for s in pools["up"]}
    for level in sorted({s["streak"] for s in prior.values()}, reverse=True):
        group = []
        for yesterday in prior.values():
            if yesterday["streak"] != level:
                continue
            code = yesterday["code"]
            if code in today:
                row = today[code]
            else:
                row = {
                    **dict.fromkeys(yesterday),
                    "name": yesterday["name"],
                    "code": code,
                    "limitPct": yesterday["limitPct"],
                    "pct": current.get("yesterdayPoolReturns", {}).get(code),
                    "status": "断板",
                    "sector": next(iter(yesterday["memberships"]["industry"]), None),
                    "memberships": {"industry": [], "concept": [], "style": [], "region": []},
                }
            group.append(row)
        group.sort(key=lambda r: (r["code"] not in sealed_codes, r["status"] != "炸板", r["code"]))
        wins = sum(s["code"] in sealed_codes for s in group)
        result.append(
            {
                "label": f"{level}进{level + 1}",
                "level": level,
                "stocks": group,
                "total": len(group),
                "promoted": wins,
                "rate": _ratio(wins, len(group)),
            }
        )
    first = [r for r in pools["up"] if r["streak"] == 1]
    # Older local archives may not include the attempted level of a broken board.
    broken = [r for r in pools["broken"] if r["code"] not in prior]
    classified = previous is not None and all(r.get("streak") is not None for r in broken)
    attempts = first + [r for r in broken if r.get("streak") == 1]
    result.append(
        {
            "label": "首板",
            "level": 0,
            "stocks": attempts,
            "total": len(attempts) if classified else None,
            "promoted": len(first),
            "rate": _ratio(len(first), len(attempts)) if classified else None,
        }
    )
    return result


def _metrics(current, prior):
    if not current:
        return {}
    pools = current["pools"]
    up = len(pools["up"])
    consecutive = sum(s["streak"] > 1 for s in pools["up"])
    return {
        **current["metricsRaw"],
        "upLimit": up,
        "broken": current["totals"]["broken"],
        "downLimit": current["totals"]["down"],
        "consecutive": consecutive,
        "highest": max((s["streak"] for s in pools["up"]), default=0),
        "sealRate": _ratio(up, up + current["totals"]["broken"]),
        "promotionRate": _ratio(consecutive, len(prior["pools"]["up"])) if prior else None,
    }


@lru_cache(maxsize=1)
def _read_archive(revision):
    return read_local_json(ARTIFACT)["days"]


def _available_dates(days):
    return sorted(
        (
            key
            for key, day in days.items()
            if day.get("version") == 2
            and day.get("previousDate") in days
            and all(len(day["pools"][k]) == n for k, n in day["totals"].items())
        ),
        reverse=True,
    )


def archived_limit_dates():
    revision = local_json_revision(ARTIFACT)
    return _available_dates(_read_archive(revision)) if revision else []


def limit_board_ready(day: str) -> bool:
    revision = local_json_revision(ARTIFACT)
    if not revision:
        return False
    days = _read_archive(revision)
    return day in _available_dates(days) and days[day].get("referenceVersion") == REFERENCE_VERSION


def _review_history(days, dates, selected):
    history = []
    for key in dates:
        if key > selected:
            continue
        day = days[key]
        previous = days.get(day.get("previousDate"))
        now = _metrics(day, previous)
        groups = day.get("groups") or _groups(previous, day)
        prior = [r for g in groups if g["level"] > 0 for r in g["stocks"]]
        rates = [r["pct"] for r in prior if r.get("pct") is not None]
        top = now["highest"]
        history.append(
            {
                "date": key,
                "up": now["upLimit"],
                "down": now["downLimit"],
                "broken": now["broken"],
                "highest": top,
                "consecutive": now["consecutive"],
                "seal": now["sealRate"],
                "priorCount": len(prior),
                "valid": len(rates),
                "priorReturn": round(sum(rates) / len(rates), 3) if rates else None,
                "leaders": [s["name"] for s in day["pools"]["up"] if s["streak"] == top],
            }
        )
        if len(history) >= 60:
            break
    return history


def get_limit_board(date: str | None = None):
    days = _read_archive(local_json_revision(ARTIFACT))
    dates = _available_dates(days)
    selected = date or next(iter(dates), None)
    if not selected or selected not in dates:
        raise ResearchProviderError("limit_board_archive_unavailable")
    current = days[selected]
    prev = days.get(current.get("previousDate"))
    prior = prev if prev and prev.get("version") == 2 else None
    pairs = current.get("metricPairs", {})
    if any(key not in pairs for key in METRIC_KEYS):
        now = _metrics(current, prior)
        old = _metrics(prior, days.get(prior.get("previousDate"))) if prior else {}
        # Both promotion columns use the selected day's prior limit-up pool.
        old["promotionRate"] = _ratio(old.get("consecutive"), old.get("upLimit"))
        pairs = {
            k: pairs.get(k, {"current": now.get(k), "previous": old.get(k)}) for k in METRIC_KEYS
        }
    return {
        "date": selected,
        "dates": dates,
        "previousDate": current.get("previousDate"),
        "history":_review_history(days,dates,selected),
        "metrics": pairs,
        "metricCurves": current.get("metricCurves", {}),
        "pools": current["pools"],
        "groups": current["groups"] if "groups" in current else _groups(prior, current),
        "source": f"{SOURCE}/review/{selected.replace('-', '')}",
    }


def has_limit_stock(day: str, code: str) -> bool:
    if not re.fullmatch(r"\d{6}", code):
        return False
    board = get_limit_board(day)
    return any(row["code"] == code for pool in board["pools"].values() for row in pool) or any(
        row["code"] == code for group in board["groups"] for row in group["stocks"]
    )
