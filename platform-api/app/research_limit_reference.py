"""Project Eastmoney's four stock pools as returned. Never infer membership from prices."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal

from app.research_provider_errors import ResearchProviderError

SOURCE = "东方财富涨停板行情"
POOL_KEYS = {"up": "zt", "broken": "zb", "down": "dt"}


def _time(value):
    if not value:
        return None
    return datetime.strptime(str(value).zfill(6), "%H%M%S").strftime("%H:%M:%S")


def _stock(row, kind):
    code = row["c"]
    name = row["n"]
    if not re.fullmatch(r"\d{6}", code) or not name:
        raise ValueError("invalid Eastmoney pool identity")
    status = {"up": "封板", "broken": "炸板", "down": "跌停", "previous": "断板"}[kind]
    group = {"up": "promoted", "broken": "broken", "down": "limit_down", "previous": "failed"}[kind]
    sector = row.get("hybk") or None
    pattern = row.get("zttj") or {}
    amount = row.get("amount")
    fund = row.get("fund")
    ratio = None
    if amount and fund is not None:
        ratio = float(Decimal(str(fund)) * 100 / Decimal(str(amount)))
    return dict(
        code=code,
        name=name,
        sector=sector,
        price=float(Decimal(str(row["p"])) / 1000) if row.get("p") is not None else None,
        pct=row.get("zdp"),
        streak=row.get("lbc") if kind == "up" else None,
        days=pattern.get("days"),
        boards=pattern.get("ct"),
        firstTime=_time(row.get("fbt")),
        lastTime=_time(row.get("lbt")),
        sealAmount=fund,
        sealRatio=ratio,
        breakCount=row.get("zbc"),
        amount=amount,
        floatCap=row.get("ltsz"),
        turnover=row.get("hs"),
        status=status,
        groupStatus=group,
    )


def project_close(raw):
    """Use yesterday's actual pool and today's returns from getYesterdayZTPool."""
    try:
        for key in (*POOL_KEYS.values(), "previous"):
            rows = raw[key]
            if not isinstance(rows, list) or len({r["c"] for r in rows}) != len(rows):
                raise ValueError("duplicate or missing pool")
        pools = {kind: [_stock(row, kind) for row in raw[key]] for kind, key in POOL_KEYS.items()}
        if not any(pools.values()):
            raise ValueError("empty daily snapshot")
        if any(not isinstance(r["streak"], int) or r["streak"] < 1 for r in pools["up"]):
            raise ValueError("invalid Eastmoney board count")
        if {r["code"] for r in pools["up"]} & {
            r["code"] for kind in ("broken", "down") for r in pools[kind]
        }:
            raise ValueError("conflicting Eastmoney pools")
        prior = [
            {**_stock(row, "previous"), "previousLevel": int(row["ylbc"])}
            for row in raw["previous"]
        ]
        if any(r["previousLevel"] < 1 for r in prior):
            raise ValueError("invalid Eastmoney prior board level")
        pools["up"].sort(key=lambda r: (-r["streak"], r["firstTime"] or "99", r["code"]))
        return {"pools": pools, "previous": prior, "previousDate": raw.get("previousDate")}
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        raise ResearchProviderError("invalid_eastmoney_board") from exc
