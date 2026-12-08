"""Same-session Shenwan level-one index price returns for research charts."""

import json
import logging
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.data_audit_calendar import cached_sessions
from app.research_equity_metrics import number

ARTIFACT = "cn-industry-strength"
_LOG = logging.getLogger(__name__)
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_RETURN_WINDOWS = {"return1": 1, "return5": 5, "return20": 20}
_CSD_CLOSE = r"""
import json, sys
import pandas as pd
from EmQuantAPI import c

try:
    login = c.start()
    if login.ErrorCode:
        raise RuntimeError(str(login.ErrorCode))
    codes, start, end = sys.argv[1:4]
    result = c.csd(codes, 'CLOSE', start, end,
        'Period=1,AdjustFlag=1,Order=1,Market=CNSESH,FillData=0,RowIndex=2,RECVtimeout=60,Ispandas=1')
    if not isinstance(result, pd.DataFrame):
        raise RuntimeError(str(result.ErrorCode))
    records = [[row['CODES'], str(day)[:10].replace('/', '-'), str(row['CLOSE'])]
               for day, row in result.iterrows() if pd.notna(row['CLOSE'])]
    print(json.dumps({'records': records}))
except Exception as exc:
    print(json.dumps({'error': str(exc)}))
finally:
    c.stop()
"""


def _daily_closes(codes, start, end):
    process = subprocess.run(
        [str(Path(sys.base_prefix) / "python.exe"), "-c", _CSD_CLOSE, ",".join(codes), start, end],
        cwd=Path.home() / ".choice/EMQuantAPI_Python/python3",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=75,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    for line in reversed(process.stdout.splitlines()):
        if line.startswith('{"records":'):
            return json.loads(line)["records"]
        if line.startswith('{"error":'):
            raise ValueError(f"Choice CSD: {json.loads(line)['error']}")
    raise ValueError("Choice CSD response unavailable")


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
        for item in read_artifact("cn-monitor").get("sources", {}).get("industry", {}).get("data", [])
        if re.fullmatch(r"801\d{3}\.SI", str(item.get("code", "")))
    }


def collect_industry_strength():
    from app.research_equity_sources import archive, publish_artifact, read_artifact

    now = datetime.now(_SHANGHAI)
    cutoff = now.date() - timedelta(days=(now.hour, now.minute) < (16, 15))
    sessions = [day for day in cached_sessions(now.date().isoformat()) if day <= cutoff.isoformat()][-21:]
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
    if attempted and now - datetime.fromisoformat(attempted) < timedelta(minutes=30):
        return

    catalogue = shenwan_industry_catalogue()
    if len(catalogue) != 31:
        return
    expected = set(sessions)
    closes = {
        code: {day: value for day, value in old.get("closes", {}).get(code, {}).items() if day in expected}
        for code in catalogue
    }
    missing = set().union(*(expected - history.keys() for history in closes.values()))
    stamp = now.isoformat()
    raw_hash = old.get("rawSha256")
    if missing:
        start = min(missing)
        try:
            records = _daily_closes(catalogue, start, sessions[-1])
            accepted = set()
            for code, day, value in records:
                if code not in catalogue or day not in expected or day < start or (code, day) in accepted:
                    raise ValueError("unexpected Choice industry close identity")
                accepted.add((code, day))
                if (close := number(value)) is not None and close > 0:
                    closes[code][day] = str(close)
            raw_hash = archive("choice_industry_strength", json.dumps(records).encode(), stamp)
        except (ValueError, OSError, subprocess.TimeoutExpired):
            _LOG.warning("Shenwan industry close refresh failed", exc_info=True)
            publish_artifact(ARTIFACT, {**old, "attemptedAt": stamp})
            return

    rows = matrix_rows(catalogue, closes, sessions)
    if not rows:
        publish_artifact(ARTIFACT, {**old, "attemptedAt": stamp})
        return
    publish_artifact(ARTIFACT, {
        "date": sessions[-1], "expected": len(catalogue), "rows": rows,
        "closes": closes, "attemptedAt": stamp, "rawSha256": raw_hash,
    })
