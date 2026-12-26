"""Date-checked Eastmoney sector rankings and stock classifications."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from app.research_limit_board import get_limit_board
from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_a_share import _HTTP_SSL_CONTEXT, _eastmoney_clist, _eastmoney_json
from app.research_provider_errors import ResearchProviderError
from app.research_providers import USER_AGENT

KINDS = {
    "industry": ("行业板块", 2, "f100"),
    "concept": ("概念题材", 3, "f103"),
    "region": ("地区板块", 1, "f102"),
}
ROOT = "public/v1/a-share/eastmoney-limit-sectors"
HEADERS = {"User-Agent": USER_AGENT, "Referer": "https://quote.eastmoney.com/"}
CHINA = ZoneInfo("Asia/Shanghai")


def _day(row):
    return datetime.fromtimestamp(int(row["f124"]), CHINA).date().isoformat()


def _secid(code):
    return ("1." if code.startswith("6") else "0.") + code


async def _collect(day, codes):
    kinds = {}
    async with httpx.AsyncClient(timeout=12, trust_env=False, verify=_HTTP_SSL_CONTEXT) as client:
        stocks = []
        for start in range(0, len(codes), 60):
            chunk = codes[start : start + 60]
            params = {
                "secids": ",".join(map(_secid, chunk)),
                "fields": "f12,f100,f102,f103,f124",
                "fltt": "2",
                "invt": "2",
            }
            data = (await _eastmoney_json(client, "/api/qt/ulist.np/get", params, HEADERS))["data"]
            stocks.extend(row for row in data["diff"] if _day(row) == day and row["f12"] in chunk)
        for key, (label, sector, field) in KINDS.items():
            board = {"label": label}
            for side, order in (("top", "1"), ("bottom", "0")):
                params = {
                    "pn": "1",
                    "pz": "10",
                    "np": "1",
                    "fltt": "2",
                    "invt": "2",
                    "fid": "f3",
                    "po": order,
                    "fs": f"m:90+t:{sector}+f:!50",
                    "fields": "f12,f14,f3,f104,f105,f106,f124,f128,f136",
                }
                data = (await _eastmoney_clist(client, params, HEADERS))["data"]
                rows = data["diff"]
                if (
                    not rows
                    or any(_day(row) != day for row in rows)
                    or len({r["f12"] for r in rows}) != len(rows)
                ):
                    raise ResearchProviderError("eastmoney_sector_session_mismatch")
                board["count"] = data["total"]
                entries = []
                for r in rows:
                    matching = [
                        s["f12"] for s in stocks if r["f14"] in (s.get(field) or "").split(",")
                    ]
                    entries.append(
                        dict(
                            code=r["f12"],
                            name=r["f14"],
                            pct=r["f3"],
                            up=r["f104"],
                            down=r["f105"],
                            flat=r["f106"],
                            lead=r["f128"],
                            lead_pct=r["f136"] if isinstance(r["f136"], (float, int)) else None,
                            codes=matching,
                        )
                    )
                board[side] = entries
            kinds[key] = board
    return {"date": day, "kinds": kinds}


def refresh_limit_sector_reference(day):
    board = get_limit_board(day)
    codes = {r["code"] for pool in board["pools"].values() for r in pool}
    codes.update(r["code"] for group in board["groups"] for r in group["stocks"])
    payload = asyncio.run(_collect(day, sorted(codes)))
    write_local_json(f"{ROOT}/{day}.json", payload)
    return payload


def ready_limit_sector_reference(day):
    return bool(local_json_revision(f"{ROOT}/{day}.json"))


def read_reference(day):
    from app.data_audit_calendar import cached_sessions

    selected = date.fromisoformat(day).isoformat()
    if not ready_limit_sector_reference(selected):
        return {}
    days = [d for d in cached_sessions(selected) if d <= selected][-10:]
    records = []
    for d in days or [selected]:
        if ready_limit_sector_reference(d):
            record = read_local_json(f"{ROOT}/{d}.json")
            if record.get("date") != d:
                raise ResearchProviderError("eastmoney_sector_wrong_date")
            records.append(record)
    if not records or records[-1]["date"] != selected:
        return {}
    result = records[-1]
    result["members"] = {
        row["code"]: row["codes"]
        for v in result["kinds"].values()
        for side in ("top", "bottom")
        for row in v[side]
    }
    result["matrices"] = {
        k: {"columns": [dict(date=r["date"], **r["kinds"][k]) for r in records]} for k in KINDS
    }
    return result
