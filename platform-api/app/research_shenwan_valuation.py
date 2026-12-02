"""Monthly Choice CSD valuation and latest completed close for Shenwan level-one indices."""

import json
import logging
import subprocess
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from app.data_audit_calendar import cached_sessions
from app.research_equity_metrics import number
from app.research_equity_sources import archive, publish_artifact, read_artifact
from app.research_equity_valuation import query_choice_history
from app.research_industry_strength import shenwan_industry_catalogue
from app.research_local_data import local_json_revision

ARTIFACT = "cn-industry-valuation"
SOURCE = "Choice CSD · 申万一级"
SOURCE_URL = "https://quantapi.eastmoney.com/"
SHANGHAI = ZoneInfo("Asia/Shanghai")
_LOG = logging.getLogger(__name__)
METRICS = (
    ("pe", "PE TTM", "倍"),
    ("pb", "PB MRQ", "倍"),
    ("ps", "PS TTM", "倍"),
    ("dividend", "股息率 TTM", "%"),
    ("peLyr", "PE LYR", "倍"),
)


def complete_valuation(row):
    close = number(row.get("close"))
    return (
        close is not None
        and close > 0
        and all(number(row.get(key)) is not None for key, _, _ in METRICS)
    )


def merge_months(previous, catalogue, records, start, end):
    histories = {
        code: {row["date"][:7]: row for row in previous.get(code, [])} for code in catalogue
    }
    seen = set()
    current = set()
    for record in records:
        code, day = record["code"], date.fromisoformat(record["date"])
        month = day.isoformat()[:7]
        key = (code, month)
        if code not in catalogue or not start <= day <= end or key in seen:
            raise ValueError("Unexpected Choice Shenwan valuation identity")
        seen.add(key)
        close = number(record.get("close"))
        metrics = {key: number(record.get(key)) for key, _, _ in METRICS}
        if close is None or close <= 0 or not any(value is not None for value in metrics.values()):
            continue
        row = {
            "date": day.isoformat(),
            "close": str(close),
            **{key: str(value) for key, value in metrics.items() if value is not None},
        }
        if day == end and complete_valuation(row):
            current.add(code)
        old = histories[code].get(month, {})
        old_day = old.get("date", "")
        if row["date"] >= old_day:
            histories[code][month] = {**old, **row} if row["date"] == old_day else row
    if current != set(catalogue):
        raise ValueError(f"Shenwan valuation fields incomplete: {len(current)}/{len(catalogue)}")
    return {code: [months[month] for month in sorted(months)] for code, months in histories.items()}


def publish_history(catalogue, old, records, start, end, stamp, raw):
    histories = merge_months(old.get("histories", {}), catalogue, records, start, end)
    digest = archive("choice_shenwan_l1_valuation", json.dumps(raw).encode("utf-8"), stamp)
    document = {
        "status": "ready",
        "date": end.isoformat(),
        "fetchedAt": stamp,
        "attemptedAt": stamp,
        "catalogue": catalogue,
        "histories": histories,
        "rawSha256": digest,
    }
    publish_artifact(ARTIFACT, document)
    return document


def collect_shenwan_valuation():
    """Called under the existing equity observation producer lock."""
    catalogue = shenwan_industry_catalogue()
    if len(catalogue) != 31:
        return
    now = datetime.now(SHANGHAI)
    cutoff = now.date() - timedelta(days=(now.hour, now.minute) < (16, 15))
    sessions = [day for day in cached_sessions(now.date().isoformat()) if day <= cutoff.isoformat()]
    if not sessions:
        return
    end = date.fromisoformat(sessions[-1])
    old = read_artifact(ARTIFACT)
    histories = old.get("histories", {})
    if (
        old.get("date") == end.isoformat()
        and old.get("status") == "ready"
        and all(
            (series := histories.get(code))
            and series[-1].get("date") == end.isoformat()
            and complete_valuation(series[-1])
            for code in catalogue
        )
    ):
        return
    attempted = old.get("attemptedAt")
    if attempted:
        previous_attempt = datetime.fromisoformat(attempted).astimezone(SHANGHAI)
        quota_exhausted = "10001029" in (old.get("error") or "")
        if now - previous_attempt < timedelta(hours=1) or (
            quota_exhausted and previous_attempt.date() == now.date()
        ):
            return
    stamp = now.isoformat()
    start = date.fromisoformat(old.get("date") or end.isoformat()).replace(day=1)
    try:
        payload = query_choice_history(catalogue, start, end, period=3)
        publish_history(
            catalogue,
            old,
            payload["records"],
            start,
            end,
            stamp,
            {
                "start": start.isoformat(),
                "end": end.isoformat(),
                "period": "month",
                "response": payload,
            },
        )
    except (OSError, KeyError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        _LOG.warning("Shenwan valuation refresh failed: %s", exc)
        publish_artifact(
            ARTIFACT,
            {
                **old,
                "status": "stale" if old.get("histories") else "error",
                "attemptedAt": stamp,
                "error": str(exc),
            },
        )


@lru_cache(maxsize=2)
def _projection(revision):
    doc = read_artifact(ARTIFACT)
    status = doc.get("status", "no_data")
    charts = []
    for symbol, rows in doc.get("histories", {}).items():
        charts.append(
            {
                "id": symbol.removesuffix(".SWI"),
                "name": doc["catalogue"][symbol],
                "prices": [{"date": row["date"], "value": row["close"]} for row in rows],
                "metrics": [
                    {
                        "id": key,
                        "label": label,
                        "unit": unit,
                        "source": SOURCE,
                        "sourceUrl": SOURCE_URL,
                        "status": status,
                        "rankFrequency": "month",
                        "history": [{"date": row["date"], "value": row.get(key)} for row in rows],
                    }
                    for key, label, unit in METRICS
                ],
            }
        )
    return {
        "market": "cn",
        "status": status,
        "date": doc.get("date"),
        "generatedAt": doc.get("fetchedAt"),
        "valuationCharts": charts,
    }


def read_shenwan_valuation():
    return _projection(local_json_revision(f"public/v1/equity/{ARTIFACT}.json"))
