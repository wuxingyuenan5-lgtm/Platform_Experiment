"""Read-only adapter for Kanpanbao's public limit-board JSON endpoints."""

from __future__ import annotations

import re
from datetime import date
from math import isfinite
from typing import Any

from app.research_limit_metric_curves import METRIC_KEYS as CURVE_KEYS
from app.research_limit_metric_curves import extract_metric_curves

SOURCE = "https://kanpanbao.vip"
REFERENCE_VERSION = 3
_KINDS = ("up", "broken", "down")


def _number(value: Any) -> float | int | None:
    if value is None or value == "":
        return None
    try:
        n = float(str(value).replace(",", "").replace("%", ""))
        if not isfinite(n):
            return None
        return int(n) if n.is_integer() else n
    except (TypeError, ValueError):
        return None


def _limit_pct(code: str, name: str) -> int | None:
    if code.startswith(("30", "68")):
        return 20
    if code.startswith(("4", "8", "92")):
        return 30
    if "ST" in name.upper():
        return 5
    return 10


def _split_memberships(value: Any) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in re.split(r"[+、，,；;|/\s]+", str(value)) if part.strip()]


def _sector(source: dict[str, Any], extra: dict[str, Any] | None) -> str | None:
    extra = extra or {}
    for value in (
        source.get("kpl_sector"),
        extra.get("sector"),
        source.get("kpl_theme"),
        extra.get("theme"),
        source.get("kpl_plate"),
        extra.get("plate"),
        source.get("em_industry"),
    ):
        if value:
            return str(value)
    return None


def _sector_tooltip(kpl: dict[str, Any]) -> str | None:
    plate, theme = kpl.get("plate"), kpl.get("theme")
    if not plate:
        return None
    lines = [f"{theme}（{plate}）" if theme and theme != plate else plate]
    if kpl.get("concepts"):
        lines.append(f"概念标签：{kpl['concepts']}")
    if kpl.get("reason"):
        lines.append(f"涨停原因：{kpl['reason']}")
    return "\n".join(lines)


def _stock(source: dict[str, Any], kind: str, kpl: dict[str, Any] | None = None) -> dict[str, Any]:
    code = str(source.get("code") or "")
    name = str(source.get("name") or "")
    if not re.fullmatch(r"\d{6}", code):
        raise ValueError("invalid security code")
    kpl = kpl or {}
    sector = _sector(source, kpl)
    concepts = _split_memberships(source.get("kpl_concepts"))
    if not concepts:
        concepts = _split_memberships(kpl.get("concepts"))
    memberships = {
        "industry": _split_memberships(source.get("em_industry")),
        "concept": concepts,
        "region": [],
        "style": [],
    }
    row = {}
    row.update(
        code=code,
        name=name,
        sector=sector,
        sectorTooltip=kpl.get("tooltip"),
        price=_number(source.get("price")),
        groupStatus=source.get("status") if kind == "group" else None,
        memberships=memberships,
        limitPct=_number(source.get("cm")) or _limit_pct(code, name),
        pct=_number(source.get("pct")),
        streak=_number(source.get("streak")),
        days=_number(source.get("days")),
        boards=_number(source.get("boards")),
        firstTime=source.get("first_seal") or None,
        lastTime=source.get("last_seal") or None,
        sealAmount=_number(source.get("seal_fund")),
        breakCount=_number(source.get("break_count")),
        amount=_number(source.get("amount")),
        floatCap=_number(source.get("float_mv")),
        turnover=_number(source.get("turnover")),
        status=source.get("tag")
        or ("跌停" if kind == "down" else "炸板" if kind == "broken" else "封板"),
    )
    if kind == "broken":
        # The public endpoint supplies this separately; preserve it instead of
        # substituting the last seal time from another source.
        row["lastTime"] = source.get("last_break") or None
    pattern = re.fullmatch(r"(\d+)天(\d+)板", str(source.get("boards") or ""))
    if pattern:
        row.update(days=int(pattern[1]), boards=int(pattern[2]))
    amount = row["amount"]
    seal = row["sealAmount"]
    row["sealRatio"] = round(seal * 100 / amount, 4) if seal is not None and amount else None
    return row


def _request(client: Any, endpoint: str, day: str) -> dict[str, Any]:
    response = client.get(SOURCE + endpoint, params={"date": day})
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"{endpoint} returned non-object JSON")
    return payload


def _check_date(payload: dict[str, Any], expected: str, endpoint: str) -> None:
    actual = payload.get("date") or payload.get("sentiment", {}).get("date")
    if not actual or str(actual) != expected:
        raise ValueError(f"{endpoint} date mismatch: {actual} != {expected}")


def _check_unique(rows: list[dict[str, Any]], label: str) -> None:
    codes = [row["code"] for row in rows]
    if len(codes) != len(set(codes)):
        raise ValueError(f"duplicate code in {label}")


def _iso_day(day: str) -> tuple[str, str]:
    if re.fullmatch(r"\d{8}", day):
        parsed = date.fromisoformat(f"{day[:4]}-{day[4:6]}-{day[6:]}")
        return day, parsed.isoformat()
    parsed = date.fromisoformat(day)
    return parsed.strftime("%Y%m%d"), parsed.isoformat()


def read_reference_close(client: Any, day: str) -> dict[str, Any]:
    """Return the un-cached public close snapshot for ``YYYYMMDD``."""
    request_day, output_day = _iso_day(day)
    review = _request(client, "/api/review", request_day)
    geese = _request(client, "/api/geese", request_day)
    market = _request(client, "/api/market", request_day)
    for payload, endpoint in ((review, "review"), (geese, "geese"), (market, "market")):
        _check_date(payload, request_day, endpoint)

    kpl = review.get("kpl") or {}
    kpl_stocks = {
        code: {**details, "tooltip": _sector_tooltip(details) if kpl.get("available") else None}
        for code, details in (kpl.get("stocks") or {}).items()
    }
    pools = {
        kind: [_stock(row, kind, kpl_stocks.get(row["code"])) for row in review[key]]
        for kind, key in (("up", "limit_up"), ("broken", "broken"), ("down", "limit_down"))
    }
    sentiment = review.get("sentiment") or {}
    totals = {
        "up": int(sentiment["zt_count"]),
        "broken": int(sentiment["zb_count"]),
        "down": int(sentiment["dt_count"]),
    }
    for kind in _KINDS:
        _check_unique(pools[kind], f"{kind} pool")
        if totals[kind] != len(pools[kind]):
            raise ValueError(f"{kind} total/list mismatch")

    pool_by_code = {row["code"]: row for pool in pools.values() for row in pool}
    groups = []
    for source in geese["groups"]:
        total = _number(source.get("total"))
        promoted = _number(source.get("promoted"))
        rate = _number(source.get("rate"))
        if (
            not isinstance(total, int)
            or not isinstance(promoted, int)
            or not 0 <= promoted <= total
            or (total and rate is None)
            or (rate is not None and not 0 <= rate <= 1)
        ):
            raise ValueError("invalid geese group summary")
        stocks = []
        for row in source.get("stocks") or []:
            code = str(row.get("code"))
            normalized = _stock(row, "group", kpl_stocks.get(code))
            # Geese is the day's explanation layer.  Only fill missing values
            # from the same-day review pool; never carry a prior-day row in.
            base = pool_by_code.get(code)
            if base:
                for field in (
                    "amount",
                    "floatCap",
                    "turnover",
                    "lastTime",
                    "sealAmount",
                    "sealRatio",
                    "breakCount",
                    "limitPct",
                    "days",
                    "boards",
                ):
                    if normalized[field] is None:
                        normalized[field] = base[field]
                if row.get("status") == "promoted" and row.get("tag"):
                    base["status"] = row["tag"]
            stocks.append(normalized)
        _check_unique(stocks, f"group {source.get('label', '')}")
        # The published denominator and the number of named rows can differ.
        groups.append(
            {
                "label": source.get("label") or source.get("key"),
                "level": _number(source.get("key", "").split("进")[0]) or 0,
                "total": total,
                "promoted": promoted,
                "rate": round(rate * 100, 4) if rate is not None else None,
                "stocks": stocks,
            }
        )

    short = (market.get("dashboard") or {}).get("short") or {}
    breadth = market.get("breadth") or {}
    turnover = market.get("turnover") or {}
    lj = short.get("lj") or {}
    previous_raw = geese.get("prev_date") or (market.get("dashboard") or {}).get("prev_date")
    previous_day = None
    if previous_raw:
        try:
            previous_day = _iso_day(str(previous_raw))[1]
        except ValueError:
            raise ValueError(f"invalid previousDate: {previous_raw}") from None
    mood = (market.get("dashboard") or {}).get("mood") or {}
    ecology = market.get("ecology") or {}

    def pair(current: Any, previous: Any, scale: float = 1.0) -> dict[str, Any]:
        def scaled(value: Any) -> float | int | None:
            number = _number(value)
            if number is None:
                return None
            result = number * scale
            return round(result, 4) if scale != 1 else number

        return {"current": scaled(current), "previous": scaled(previous)}

    pace = turnover.get("pace") or {}
    if pace.get("today") is not None and pace.get("yest_now") is not None:
        turnover_pair = pair(pace.get("today"), pace.get("yest_now"))
    else:
        turnover_pair = pair(turnover.get("value"), turnover.get("prev"))
    return {
        "date": output_day,
        "previousDate": previous_day,
        "pools": pools,
        "totals": totals,
        "metricsRaw": {
            "temperature": _number(short.get("temp")),
            "bigLoss": _number(
                (short.get("dm") or {}).get("v")
                if isinstance(short.get("dm"), dict)
                else short.get("dm")
            ),
            "turnover": _number(turnover.get("value")),
            "advances": _number(breadth.get("up")),
            "declines": _number(breadth.get("down")),
        },
        "metricPairs": {
            "promotionRate": pair(lj.get("v"), lj.get("prev"), 100),
            "temperature": pair(short.get("temp"), short.get("temp_prev")),
            "upLimit": pair((short.get("zt") or {}).get("v"), (short.get("zt") or {}).get("prev")),
            "downLimit": pair(
                (short.get("dt") or {}).get("v"), (short.get("dt") or {}).get("prev")
            ),
            "broken": pair((short.get("zb") or {}).get("v"), (short.get("zb") or {}).get("prev")),
            "consecutive": pair(
                (short.get("lb") or {}).get("v"), (short.get("lb") or {}).get("prev")
            ),
            "sealRate": pair(
                (short.get("fb") or {}).get("v"), (short.get("fb") or {}).get("prev"), 100
            ),
            "bigLoss": pair((short.get("dm") or {}).get("v"), (short.get("dm") or {}).get("prev")),
            "turnover": turnover_pair,
            "advances": pair(mood.get("up"), mood.get("up_prev")),
            "declines": pair(mood.get("down"), mood.get("down_prev")),
            "highest": pair(ecology.get("max_streak"), ecology.get("max_streak_prev")),
        },
        "metricCurves": {key: extract_metric_curves(market, key) for key in sorted(CURVE_KEYS)},
        "groups": groups,
        "version": 2,
        "referenceVersion": REFERENCE_VERSION,
    }
