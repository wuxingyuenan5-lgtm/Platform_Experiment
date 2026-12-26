"""Read-only mainland equity directory and common-date fixed sample comparisons."""

from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_right
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from app.research_a_share_repository import (
    read_dataset,
    read_index_history,
    read_stored_stock_histories,
)
from app.research_local_data import hedge_board_data_root, read_local_json
from app.research_provider_errors import ResearchProviderError

# GB2312 level-one characters are grouped in pinyin order.
_BOUNDARIES = (
    1601,
    1637,
    1833,
    2078,
    2274,
    2302,
    2433,
    2594,
    2787,
    3106,
    3212,
    3472,
    3635,
    3722,
    3730,
    3858,
    4027,
    4086,
    4390,
    4558,
    4684,
    4925,
    5249,
    5590,
)
_LETTERS = "abcdefghjklmnopqrstwxyz"


@lru_cache(maxsize=4096)
def _initial(char: str) -> str:
    if char.isascii():
        return char.lower()
    encoded = char.encode("gb2312", errors="ignore")
    if len(encoded) != 2:
        return ""
    index = bisect_right(_BOUNDARIES, (encoded[0] - 160) * 100 + encoded[1] - 160) - 1
    return _LETTERS[index] if 0 <= index < len(_LETTERS) else ""


def stock_directory():
    quotes = read_dataset("stocks") or []
    classifications = {
        r["securityCode"]: r.get("swL1Name") for r in read_dataset("memberships") or []
    }
    result = []
    for r in quotes:
        code = r["securityCode"]
        if not re.fullmatch("[036489][0-9]{5}", code) or r.get("currency") != "CNY":
            continue
        name = r["securityName"]
        initials = "".join(
            map(_initial, name.replace("重庆", "cq").replace("银行", "yh").replace("长", "c"))
        )
        result.append(
            dict(
                code=code,
                name=name,
                initials=initials,
                industry=classifications.get(code),
                price=r.get("price"),
                change=r.get("returnPct"),
                day=(r.get("observedAt") or "")[:10],
            )
        )
    return result


def _positive(v):
    if v is None:
        return False
    n = Decimal(str(v))
    return n.is_finite() and n > 0


@lru_cache(maxsize=128)
def _archived_prices(root: Path, day: str, symbol: str, provider: str, hashes: tuple[str, ...]):
    from app.research_cn_price_breadth import decode_sina, parse_prices
    from app.research_raw_cache import cached_price

    folder = root / "raw/equity/crowding_price_cache" / day
    suffixes = (".json",) if provider == "tencent" else ("-sina.txt", "-factor.txt")
    blobs = [cached_price(folder / (symbol + ext)) for ext in suffixes]
    if None in blobs:
        raise ValueError("missing equity archive")
    if tuple(hashlib.sha256(blob).hexdigest() for blob in blobs) != hashes:
        raise ValueError("equity archive digest mismatch")
    values = (
        parse_prices(json.loads(blobs[0]), symbol) if provider == "tencent" else decode_sina(*blobs)
    )
    return {d: values[d] for d in sorted(values)[-260:] if d <= day}


def _include_archived_prices(by_code: dict[str, dict[str, Decimal]]):
    """Read only requested instruments from the existing verified local quote files."""
    try:
        artifact = read_local_json("public/v1/equity/cn-crowding-price-breadth.json")
        day = date.fromisoformat(artifact["universeDate"]).isoformat()
        manifest = {r["symbol"]: r for r in artifact["manifest"]}
    except (ResearchProviderError, KeyError, TypeError, ValueError):
        return
    for code, stored in by_code.items():
        if not code.startswith(("0", "3", "6")) or (len(stored) >= 2 and max(stored) >= day):
            continue
        symbol = ("sh" if code.startswith("6") else "sz") + code
        row = manifest.get(symbol)
        if not row or row.get("provider") not in ("sina", "tencent"):
            continue
        try:
            sha = row["sha256"]
            history = _archived_prices(
                hedge_board_data_root(),
                day,
                symbol,
                row["provider"],
                tuple(sha) if isinstance(sha, list) else (sha,),
            )
        except (OSError, KeyError, ValueError, TypeError, IndexError, ArithmeticError):
            continue
        # Never splice prices adjusted on different bases.
        if len(history) >= 2 and (len(stored) < 2 or max(history) > max(stored)):
            by_code[code] = history


def observation_basket(codes: list[str]):
    if (
        not 2 <= len(codes) <= 50
        or len(set(codes)) != len(codes)
        or not all(re.fullmatch("[036489][0-9]{5}", k) for k in codes)
    ):
        raise ValueError("invalid constituents")
    history = read_stored_stock_histories(codes, limit_per_code=260)
    by_code = {
        code: {
            str(p.observed_at)[:10]: Decimal(str(p.close))
            for p in history.get(code, [])
            if _positive(p.close)
        }
        for code in codes
    }
    _include_archived_prices(by_code)
    missing = [k for k, r in by_code.items() if len(r) < 2]
    result = {"codes": codes, "missing": missing, "rows": [], "excludedDates": 0}
    if missing:
        return result
    calendars = [set(series) for series in by_code.values()]
    sessions = sorted(set.intersection(*calendars))
    if len(sessions) < 2:
        return result
    start = sessions[0]
    result["excludedDates"] = len([d for d in set.union(*calendars) if d >= start]) - len(sessions)
    benchmark = {
        str(p["observedAt"])[:10]: Decimal(str(p["close"]))
        for p in read_index_history("000300")
        if _positive(p.get("close"))
    }
    for day in sessions:
        index = sum(series[day] / series[start] for series in by_code.values()) * 100 / len(codes)
        bench = (
            benchmark[day] / benchmark[start] * 100
            if day in benchmark and start in benchmark
            else None
        )
        result["rows"].append(
            {
                "date": day,
                "basket": str(round(index, 4)),
                "benchmark": str(round(bench, 4)) if bench is not None else None,
            }
        )
    return result
