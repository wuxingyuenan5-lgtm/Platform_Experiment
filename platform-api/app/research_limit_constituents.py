"""Dated stock membership and breadth for the four limit-board sector rankings."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from app.research_limit_board import get_limit_board
from app.research_limit_sector_history import ROOT
from app.research_local_data import read_local_json, write_local_json

DEST = "public/v1/a-share/limit-constituents"
# First two digits of the published administrative division code identify the province.
PROVINCES = dict(
    zip(
        (
            "11 12 13 14 15 21 22 23 31 32 33 34 35 36 37 41 42 "
            "43 44 45 46 50 51 52 53 54 61 62 63 64 65"
        ).split(),
        (
            "北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 山东 "
            "河南 湖北 湖南 广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆"
        ).split(),
        strict=True,
    )
)
QUERY = r"""
import json, sys
from EmQuantAPI import c
from choice_usage import measured
day=sys.argv[1]
login=c.start()
if login.ErrorCode: raise RuntimeError("Choice login: "+str(login.ErrorCode))
try:
    universe=c.sector("001071",day)
    if universe.ErrorCode: raise RuntimeError("Choice universe: "+str(universe.ErrorCode))
    codes=universe.Data[::2]
    rows={}
    for i in range(0,len(codes),400):
        batch=codes[i:i+400]
        q=measured(c, "css", "global.limit_members", ",".join(batch),"BLHSWSINDCODE,BLGAINIANCODE_HIS,DIFFERRANGE,VOLUME,NAME,ADMINISTRATIVE_DIVISIONCODE",
                "EndDate="+day+",TradeDate="+day+",ClassiFication=2,RECVtimeout=120")
        if q.ErrorCode: raise RuntimeError("Choice stock snapshot: "+str(q.ErrorCode))
        rows.update(q.Data)
    if set(rows)!=set(codes) or not rows: raise ValueError("Incomplete dated A-share universe")
    print("LIMIT_STOCKS="+json.dumps(rows))
finally:
    c.stop()
"""


def collect_choice_limit_constituents(day: str):
    prices = read_local_json(f"{ROOT}/{day}.json")["kinds"]
    board = get_limit_board(day)
    target_codes = {s["code"] for pool in board["pools"].values() for s in pool}
    target_codes.update(s["code"] for group in board["groups"] for s in group["stocks"])
    sealed = {s["code"] for s in board["pools"]["up"] if "ST" not in s["name"].upper()}
    region_codes = {
        prefix: r["code"]
        for prefix, name in PROVINCES.items()
        for r in prices["region"]
        if r["name"].startswith(name)
    }
    known = {r["code"] for rows in prices.values() for r in rows}
    process = subprocess.run(
        [str(Path(sys.base_prefix) / "python.exe"), "-c", QUERY, day],
        cwd=Path.home() / ".choice/EMQuantAPI_Python/python3",
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=600,
    )
    payload = next(
        (line for line in process.stdout.splitlines() if line.startswith("LIMIT_STOCKS=")), None
    )
    if not payload:
        errors = process.stderr.strip().splitlines()
        raise RuntimeError(errors[-1] if errors else "Choice stock snapshot unavailable")
    boards = {}
    for ticker, (industry, concepts, pct, volume, name, admin) in json.loads(
        payload.removeprefix("LIMIT_STOCKS=")
    ).items():
        code = ticker.split(".")[0]
        keys = set(re.findall(r"\d{6}\.EI", concepts or ""))
        keys.update((industry, region_codes.get(str(admin)[:2])))
        for key in keys & known:
            b = boards.setdefault(
                key,
                {
                    "members": [],
                    "upCount": 0,
                    "total": 0,
                    "limitUp": 0,
                    "leader": None,
                    "leaderPct": None,
                },
            )
            if code in target_codes:
                b["members"].append(code)
            if not volume or volume <= 0 or pct is None:
                continue
            b["total"] += 1
            b["upCount"] += int(pct > 0)
            b["limitUp"] += int(code in sealed)
            if b["leaderPct"] is None or pct > b["leaderPct"]:
                b.update(leader=name or code, leaderPct=pct)
    if not boards or not any(r["code"] in boards for r in prices["industry"]):
        raise ValueError("No matched sector constituents")
    write_local_json(f"{DEST}/{day}.json", {"date": day, "boards": boards})
    return len(boards)
