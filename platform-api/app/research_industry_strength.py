"""Same-session Shenwan level-one index price returns for research charts."""

import json
import logging
import re
import ssl
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import truststore

from app.data_audit_calendar import cached_sessions
from app.research_equity_metrics import number

ARTIFACT = "cn-industry-strength"
_LOG = logging.getLogger(__name__)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_RETURN_WINDOWS = {"return1": 1, "return5": 5, "return20": 20}
SHENWAN_REPORT_URL = (
    "https://www.swsresearch.com/institute-sw/api/index_analysis/index_analysis_report/"
)


def shenwan_daily_report(start, end):
    params = {
        "page": 1,
        "page_size": 100,
        "index_type": "一级行业",
        "type": "DAY",
        "swindexcode": "all",
        "start_date": start,
        "end_date": end,
    }
    records = []
    with httpx.Client(
        verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
        timeout=15,
        headers={"User-Agent": "Mozilla/5.0"},
    ) as client:
        for page in range(1, 11):
            response = client.get(SHENWAN_REPORT_URL, params={**params, "page": page})
            response.raise_for_status()
            body = response.json()["data"]
            records.extend(body["results"])
            if not body.get("next"):
                if not records or len(records) != body["count"]:
                    raise ValueError("Incomplete Shenwan daily report")
                return records
    raise ValueError("Incomplete Shenwan daily report pagination")


def _price_return(end, start):
    end, start = number(end), number(start)
    if end is None or start is None or end <= 0 or start <= 0:
        return None
    return (end / start - 1) * 100


def matrix_rows(catalogue, closes, sessions):
    rows = []
    for symbol, name in catalogue.items():
        history = closes.get(symbol, {})
        end = history.get(sessions[-1])
        returns = {
            field: _price_return(end, history.get(sessions[-1 - window]))
            for field, window in _RETURN_WINDOWS.items()
        }
        if any(value is not None for value in returns.values()):
            rows.append({"code": symbol.removesuffix(".SWI"), "name": name, **returns})
    return rows


def read_industry_strength():
    from app.research_equity_sources import read_artifact

    snapshot = read_artifact(ARTIFACT)
    date, rows = snapshot.get("date"), snapshot.get("rows")
    if date and rows and any("return5" not in row for row in rows):
        # Previously published snapshots retain the original closes.
        sessions = [day for day in cached_sessions(date) if day <= date]
        if len(sessions) >= 6 and sessions[-1] == date:
            closes = snapshot.get("closes") or {}
            rows = list(rows)
            for index, row in enumerate(rows):
                if "return5" in row:
                    continue
                prices = closes.get(f"{row['code']}.SWI", {})
                rows[index] = {
                    **row,
                    "return5": _price_return(prices.get(date), prices.get(sessions[-6])),
                }
    return {"date": date, "expected": snapshot.get("expected"), "rows": rows}


def shenwan_industry_catalogue():
    from app.research_equity_sources import read_artifact

    return {
        item["code"].replace(".SI", ".SWI"): item["name"]
        for item in read_artifact("cn-monitor")
        .get("sources", {})
        .get("industry", {})
        .get("data", [])
        if re.fullmatch(r"801\d{3}\.SI", str(item.get("code", "")))
    }


def collect_industry_strength():
    from app.research_equity_sources import archive, publish_artifact, read_artifact

    now = datetime.now(_SHANGHAI)
    cutoff = now.date() - timedelta(days=(now.hour, now.minute) < (16, 15))
    sessions = [
        day for day in cached_sessions(now.date().isoformat()) if day <= cutoff.isoformat()
    ][-21:]
    if len(sessions) != 21:
        return

    old = read_artifact(ARTIFACT)
    old_rows = old.get("rows") or []
    if (
        old.get("date") == sessions[-1]
        and len(old_rows) == 31
        and all(row.get(field) is not None for row in old_rows for field in _RETURN_WINDOWS)
    ):
        return
    attempted = old.get("attemptedAt")
    if (
        attempted
        and old.get("sourceUrl") == SHENWAN_REPORT_URL
        and now - datetime.fromisoformat(attempted) < timedelta(hours=6)
    ):
        return

    catalogue = shenwan_industry_catalogue()
    if len(catalogue) != 31:
        return
    expected = set(sessions)
    closes = {
        code: {
            day: value
            for day, value in old.get("closes", {}).get(code, {}).items()
            if day in expected
        }
        for code in catalogue
    }
    missing = set().union(*(expected - history.keys() for history in closes.values()))
    stamp = now.isoformat()
    raw_hash = old.get("rawSha256")
    if missing:
        start = min(missing)
        try:
            records = shenwan_daily_report(start, sessions[-1])
            accepted = set()
            for record in records:
                code = f"{record['swindexcode']}.SWI"
                day, value = record["bargaindate"][:10], record["closeindex"]
                if (
                    code not in catalogue
                    or day not in expected
                    or day < start
                    or (code, day) in accepted
                ):
                    raise ValueError("unexpected Shenwan industry close identity")
                accepted.add((code, day))
                if (close := number(value)) is not None and close > 0:
                    if day in closes[code] and abs(number(closes[code][day]) - close) > Decimal(
                        "0.01"
                    ):
                        raise ValueError(
                            f"Shenwan close disagrees with the archived close for {code} {day}"
                        )
                    closes[code][day] = str(close)
            raw_hash = archive("shenwan_industry_strength", json.dumps(records).encode(), stamp)
        except (ValueError, KeyError, OSError, httpx.HTTPError) as exc:
            _LOG.warning("Shenwan industry close refresh failed", exc_info=True)
            publish_artifact(
                ARTIFACT,
                {
                    **old,
                    "attemptedAt": stamp,
                    "sourceUrl": SHENWAN_REPORT_URL,
                    "status": "stale",
                    "error": str(exc),
                },
            )
            return

    rows = matrix_rows(catalogue, closes, sessions)
    if len(rows) != len(catalogue) or any(
        row[field] is None for row in rows for field in _RETURN_WINDOWS
    ):
        publish_artifact(
            ARTIFACT,
            {
                **old,
                "attemptedAt": stamp,
                "sourceUrl": SHENWAN_REPORT_URL,
                "status": "stale",
                "error": "Incomplete Shenwan closing prices",
            },
        )
        return
    publish_artifact(
        ARTIFACT,
        {
            "date": sessions[-1],
            "expected": len(catalogue),
            "rows": rows,
            "closes": closes,
            "attemptedAt": stamp,
            "rawSha256": raw_hash,
            "fetchedAt": stamp,
            "status": "ready",
            "sourceUrl": SHENWAN_REPORT_URL,
        },
    )
