"""Monthly Choice CSD valuation and latest completed close for Shenwan level-one indices."""

import json
import logging
import subprocess
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from zoneinfo import ZoneInfo

import httpx

from app.data_audit_calendar import cached_sessions
from app.research_equity_metrics import number
from app.research_equity_sources import archive, publish_artifact, read_artifact
from app.research_equity_valuation import query_choice_history
from app.research_industry_strength import (
    SHENWAN_REPORT_URL,
    shenwan_daily_report,
    shenwan_industry_catalogue,
)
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
OFFICIAL_METRICS = ("pe", "pb")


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


def publish_official_valuation(old, catalogue, end, stamp):
    # Compare the two definitions on the last shared session before combining histories.
    anchor = old.get("date")
    if not anchor or anchor >= end:
        return
    # The report is small per day. Avoid replaying intervening history after a long outage.
    baseline = shenwan_daily_report(anchor, anchor)
    current = shenwan_daily_report(end, end)
    snapshots = {}
    for day, rows in ((anchor, baseline), (end, current)):
        snapshot = {}
        for row in rows:
            symbol = f"{row['swindexcode']}.SWI"
            if symbol not in catalogue or symbol in snapshot or row["bargaindate"][:10] != day:
                raise ValueError("Unexpected Shenwan valuation report identity")
            values = {field: number(row[field]) for field in OFFICIAL_METRICS}
            if any(value is None for value in values.values()):
                raise ValueError(f"Missing Shenwan headline valuation for {symbol}")
            snapshot[symbol] = {field: str(value) for field, value in values.items()}
        if set(snapshot) != set(catalogue):
            raise ValueError("Incomplete Shenwan valuation report")
        snapshots[day] = snapshot
    for symbol in catalogue:
        prior = old["histories"][symbol][-1]
        for field in OFFICIAL_METRICS:
            if prior["date"] != anchor or abs(
                number(prior[field]) - number(snapshots[anchor][symbol][field])
            ) > Decimal("0.015"):
                raise ValueError(f"Shenwan {field} disagrees with archived valuation for {symbol}")
    digest = archive("shenwan_headline_valuation", json.dumps([baseline, current]).encode(), stamp)
    publish_artifact(
        ARTIFACT,
        {
            **old,
            "officialLatest": {
                "date": end,
                "fetchedAt": stamp,
                "values": snapshots[end],
                "rawSha256": digest,
            },
        },
    )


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
        if now - previous_attempt < timedelta(hours=6) or (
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
        retained = {
            **old,
            "status": "stale" if histories else "error",
            "attemptedAt": stamp,
            "error": str(exc),
        }
        publish_artifact(ARTIFACT, retained)
        if old.get("officialLatest", {}).get("date") != end.isoformat():
            try:
                publish_official_valuation(retained, catalogue, end.isoformat(), stamp)
            except (OSError, KeyError, ValueError, httpx.HTTPError) as source_error:
                _LOG.warning("Shenwan official valuation snapshot failed: %s", source_error)


@lru_cache(maxsize=2)
def _projection(revision):
    doc = read_artifact(ARTIFACT)
    status = doc.get("status", "no_data")
    official = doc.get("officialLatest", {})
    official_day = official.get("date", "")
    strength = read_artifact("cn-industry-strength") if official_day else {}
    charts = []
    for symbol, rows in doc.get("histories", {}).items():
        official_values = official.get("values", {}).get(symbol, {})
        prices = [{"date": row["date"], "value": row["close"]} for row in rows]
        close = strength.get("closes", {}).get(symbol, {}).get(official_day)
        if close:
            prices.append({"date": official_day, "value": close})
        metrics = []
        for key, label, unit in METRICS:
            history = [{"date": row["date"], "value": row.get(key)} for row in rows]
            official_value = official_values.get(key)
            if official_value is not None:
                history.append({"date": official_day, "value": official_value})
            metrics.append(
                {
                    "id": key,
                    "label": label,
                    "unit": unit,
                    "rankFrequency": "month",
                    "history": history,
                    "source": "申万宏源研究 / Choice 历史"
                    if official_value is not None
                    else SOURCE,
                    "sourceUrl": SHENWAN_REPORT_URL if official_value is not None else SOURCE_URL,
                    "status": "ready" if official_value is not None else status,
                }
            )
        charts.append(
            {
                "id": symbol.removesuffix(".SWI"),
                "name": doc["catalogue"][symbol],
                "prices": prices,
                "metrics": metrics,
            }
        )
    return {
        "market": "cn",
        "status": status,
        "date": official_day or doc.get("date"),
        "generatedAt": doc.get("fetchedAt"),
        "valuationCharts": charts,
    }


def read_shenwan_valuation():
    return _projection(local_json_revision(f"public/v1/equity/{ARTIFACT}.json"))
