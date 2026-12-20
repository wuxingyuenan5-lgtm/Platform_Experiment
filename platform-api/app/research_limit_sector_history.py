"""Daily sector-index returns for the closing limit-board review."""

from __future__ import annotations

import json
import os
import re
import ssl
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import truststore

from app.research_local_data import hedge_board_data_root, write_local_json

ROOT = "public/v1/a-share/limit-sector-history"
KINDS = ("industry", "concept", "region", "style")
STYLE_TERMS = (
    "昨日",
    "百元股",
    "破净",
    "微盘",
    "高股息",
    "低价股",
    "高价股",
    "机构重仓",
    "基金重仓",
    "超跌",
    "低估值",
    "大盘价值",
    "小盘成长",
    "中字头",
    "高送转",
    "高贝塔",
    "低波",
    "高分红",
)
CHOICE = r"""
import json, sys
from EmQuantAPI import c
from choice_usage import measured

cfg = json.load(sys.stdin)
target = cfg["end"]
session = c.start()
if session.ErrorCode:
    raise RuntimeError("Choice login: " + str(session.ErrorCode))
try:
    catalogs = {"industry": cfg["industry"]}
    for kind, catalog in (("concept","905017012"), ("region","905017005")):
        r = c.sector(catalog, target)
        if r.ErrorCode: raise RuntimeError("Choice catalogue: " + str(r.ErrorCode))
        catalogs[kind] = {code:name for code,name in zip(r.Data[::2], r.Data[1::2])
                          if kind != "region" or code.startswith("852")}
    catalogs["style"] = {k:v for k,v in catalogs["concept"].items()
                         if any(t in v for t in cfg["terms"])}
    records = {}
    symbols = list(dict.fromkeys(code for catalog in catalogs.values() for code in catalog))
    for i in range(0, len(symbols), 60):
        q = measured(c, "csd", "global.limit_sectors", ",".join(symbols[i:i+60]), "PCTCHANGE,AMOUNT", cfg["start"], target,
                  "Period=1,FillData=0,Order=1,Market=CNSESH,RECVtimeout=60")
        if q.ErrorCode: raise RuntimeError("Choice daily index series: " + str(q.ErrorCode))
        for code, values in q.Data.items():
            for stamp, pct, amount in zip(q.Dates,values[0],values[1]):
                if pct is not None:
                    records.setdefault(stamp, {})[code] = [pct,amount]
    print("LIMIT_RESULT="+json.dumps([catalogs,records],allow_nan=False))
finally:
    c.stop()
"""


def _industry_catalog():
    ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    r = httpx.get(
        "https://www.swsresearch.com/institute-sw/api/index_publish/current/",
        headers={
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://www.swsresearch.com/institute_sw/allIndex/releasedIndex",
        },
        params={"page": 1, "page_size": 500, "indextype": "二级行业"},
        timeout=15,
        verify=ctx,
    )
    r.raise_for_status()
    data = r.json()["data"]
    catalog = {
        r["swindexcode"] + ".SWI": r["swindexname"]
        for r in data["results"]
        if re.fullmatch(r"\d{6}", r["swindexcode"])
    }
    if not catalog or len(catalog) != data["count"]:
        raise ValueError("Incomplete Shenwan level-two industry catalogue")
    return catalog


def refresh_limit_sector_history(day: str):
    target = date.fromisoformat(day)
    folder = hedge_board_data_root() / ROOT
    start = target - timedelta(days=38)
    # Re-read the last close to pick up revisions without replaying an entire month daily.
    prior = sorted(p.stem for p in folder.glob("????-??-??.json") if p.stem < day)
    if prior:
        start = max(start, date.fromisoformat(prior[-1]))
    args = {
        "industry": _industry_catalog(),
        "terms": STYLE_TERMS,
        "start": start.isoformat(),
        "end": day,
    }
    process = subprocess.run(
        [str(Path(sys.base_prefix) / "python.exe"), "-c", CHOICE],
        input=json.dumps(args),
        cwd=Path.home() / ".choice/EMQuantAPI_Python/python3",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=240,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    line = next((s for s in process.stdout.splitlines() if s.startswith("LIMIT_RESULT=")), None)
    if not line:
        reason = process.stderr.strip().splitlines()
        raise RuntimeError(reason[-1] if reason else "Choice history unavailable")
    catalogs, records = json.loads(line.removeprefix("LIMIT_RESULT="))
    if not all(catalogs[k] for k in KINDS):
        raise ValueError("Incomplete sector catalogues")
    dates = []
    for stamp, quotes in sorted(records.items()):
        actual = date(*map(int, stamp.replace("-", "/").split("/"))).isoformat()
        if not start.isoformat() <= actual <= day:
            raise ValueError("Sector index date mismatch")
        kinds = {
            k: [
                {"code": code, "name": name, "pct": quotes[code][0], "amount": quotes[code][1]}
                for code, name in catalog.items()
                if code in quotes
            ]
            for k, catalog in catalogs.items()
        }
        if any(len(kinds[k]) < 0.90 * len(catalogs[k]) for k in KINDS):
            raise ValueError(f"Incomplete sector-index history for {actual}")
        write_local_json(f"{ROOT}/{actual}.json", {"date": actual, "kinds": kinds})
        dates.append(actual)
    if day not in dates:
        raise ValueError(f"No sector-index close for {day}")
    return sorted(dates)
