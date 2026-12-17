"""Published index weights. Never estimate undisclosed constituents."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

import xlrd

from app.research_a_share_repository import read_dataset
from app.research_local_data import hedge_board_data_root

CSI = "https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/closeweight/"
CNI = "https://www.cnindex.com.cn/sample-detail/detail"
INDICES = {
    "000300": ("沪深300", 300),
    "000905": ("中证500", 500),
    "000852": ("中证1000", 1000),
    "930050": ("中证A50", 50),
    "000903": ("中证A100", 100),
    "000510": ("中证A500", 500),
    "000016": ("上证50", 50),
    "000010": ("上证180", 180),
    "000009": ("上证380", 380),
    "000688": ("科创50", 50),
    "399001": ("深证成指", 500),
    "399006": ("创业板指", 100),
    "399330": ("深证100", 100),
    "399673": ("创业板50", 50),
    "000922": ("中证红利", 100),
    "H30269": ("红利低波", 50),
    "930955": ("红利低波100", 100),
    "000015": ("上证红利", 50),
    "000825": ("央企红利", 50),
    "000824": ("国企红利", 100),
    "931468": ("红利质量", 50),
}


def parse_weights(code, content):
    if code.startswith("399"):
        import json

        payload = json.loads(content)
        if "data" in payload:
            if payload.get("code") != 200:
                raise ValueError("index response")
            rows = payload["data"]["rows"]
        else:
            if "indexcode=" + code + "&" not in payload["source"]:
                raise ValueError("index mismatch")
            rows = payload["rows"]
        raw = [(r["dateStr"], r["seccode"], r["secname"], r["weight"]) for r in rows]
    else:
        sheet = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
        raw = []
        for n in range(1, sheet.nrows):
            day, idx, _, _, stock, name, *rest = sheet.row_values(n)
            if str(idx).zfill(6) != code:
                raise ValueError("index mismatch")
            raw.append((day, stock, name, rest[3]))
    if (
        len(raw) != INDICES[code][1]
        or len({r[1] for r in raw}) != len(raw)
        or len({r[0] for r in raw}) != 1
    ):
        raise ValueError("incomplete index")
    day = date.fromisoformat(str(raw[0][0])).isoformat()
    members = []
    for _, security, name, value in raw:
        if value == "--" and code.startswith("399"):
            continue
        weight = Decimal(str(value))
        if not weight.is_finite() or not 0 <= weight <= 100:
            raise ValueError("invalid weight")
        members.append({"code": str(security).zfill(6), "name": name, "weight": str(weight)})
    total = sum(Decimal(v["weight"]) for v in members)
    if len(members) == len(raw):
        if abs(total - 100) > Decimal("0.6"):
            raise ValueError("invalid total")
    elif not code.startswith("399") or len(members) != 10 or total > 100:
        raise ValueError("unexpected partial index")
    return {
        "date": day,
        "members": sorted(members, key=lambda v: Decimal(v["weight"]), reverse=True),
    }


def initial_comparison(code, day):
    # Original provider files already retained by the platform's style attribution job.
    root = hedge_board_data_root() / "raw/research/a-share-style-factors"
    pattern = f"*/{code}-*.json" if code.startswith("399") else f"*/{code}-closeweight.xls"
    for p in sorted(root.glob(pattern), reverse=True):
        try:
            data = parse_weights(code, p.read_bytes())
        except (ValueError, KeyError, TypeError, OSError, xlrd.XLRDError):
            continue
        if data["date"] < day:
            return data
    return None


def composition(code, latest, old):
    previous = old.get("previous")
    current = old.get("current")
    if current and current["date"] > latest["date"]:
        raise ValueError("regressed weight date")
    if current and current["date"] < latest["date"]:
        previous = current
    if not current:
        previous = initial_comparison(code, latest["date"])
    return {"code": code, "name": INDICES[code][0], "current": latest, "previous": previous}


def composition_view(items):
    industry = {
        r["securityCode"]: r["swL1Name"]
        for r in read_dataset("memberships") or []
        if r.get("swL1Name")
    }

    def summarize(batch, expected):
        if not batch:
            return None
        weights = defaultdict(Decimal)
        if len(batch["members"]) == expected and industry:
            for row in batch["members"]:
                weights[industry.get(row["code"], "未分类")] += Decimal(row["weight"])
        return {
            "date": batch["date"],
            "top": batch["members"][:10],
            "industries": {k: str(v) for k, v in weights.items()},
        }

    return [
        {
            "code": item["code"],
            "name": item["name"],
            "source": "国证指数" if item["code"].startswith("399") else "中证指数",
            "stale": item.get("stale", False),
            **{k: summarize(item[k], INDICES[item["code"]][1]) for k in ("current", "previous")},
        }
        for item in items
    ]
