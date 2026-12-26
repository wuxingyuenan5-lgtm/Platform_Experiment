"""Build the latest 20-session factor observation from archived research inputs."""

import argparse
import json
from bisect import bisect_right
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from akshare.stock.cons import hk_js_decode
from py_mini_racer import MiniRacer

from app.data_audit_calendar import cached_sessions
from app.research_a_share_repository import read_dataset, read_dataset_metadata
from app.research_local_data import hedge_board_data_root, write_local_json
from app.research_raw_cache import cached_price
from app.research_style_attribution import INDUSTRIES, IndexWeights, calculate_attribution

OUTPUT = "public/v1/equity/cn-style-attribution.json"
INDUSTRY_ALIAS = {
    "公用事业": "电力及公用事业",
    "环保": "电力及公用事业",
    "建筑装饰": "建筑",
    "建筑材料": "建材",
    "机械设备": "机械",
    "美容护理": "商贸零售",
    "社会服务": "消费者服务",
    "家用电器": "家电",
    "纺织服饰": "纺织服装",
    "医药生物": "医药",
    "电子": "电子元器件",
}
FINANCE = {"证券II": "证券", "保险II": "保险", "多元金融": "多元金融"}
CSI_INDICES = {"000016": 50, "000300": 300, "000905": 500}
CNI_INDICES = {"399001": 500, "399005": 100, "399006": 100}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def number(value):
    try:
        result = float(value)
        return result if np.isfinite(result) else np.nan
    except (TypeError, ValueError):
        return np.nan


def statement(path: Path, cutoff: str) -> dict[str, dict]:
    selected = {}
    for row in read_json(path)["rows"]:
        notice = str(row.get("NOTICE_DATE") or "")[:10]
        code = row["SECURITY_CODE"]
        if (
            notice
            and notice <= cutoff
            and (code not in selected or notice > selected[code]["NOTICE_DATE"])
        ):
            selected[code] = {**row, "NOTICE_DATE": notice}
    return selected


def exchange(code: str) -> str:
    if code.startswith("6"):
        return "sh"
    if code.startswith(("00", "30")):
        return "sz"
    return ""


def industry_code(rows) -> dict[str, int]:
    result = {}
    for row in rows:
        first = row["swL1Name"]
        industry = (
            FINANCE.get(row["swL2Name"])
            if first == "非银金融"
            else INDUSTRY_ALIAS.get(first, first)
        )
        if industry in INDUSTRIES:
            result[row["securityCode"]] = INDUSTRIES.index(industry)
    return result


def read_daily(cache: Path, symbol: str, decoder: MiniRacer):
    qq = cached_price(cache / f"{symbol}.json")
    if qq:
        price = json.loads(qq).get("data", {}).get(symbol, {})
        rows = price.get("qfqday", price.get("day", []))
        if rows:
            return [(r[0], number(r[2]), number(r[5]) * 100) for r in rows]
    sina = cached_price(cache / f"{symbol}-sina.txt")
    fractions = cached_price(cache / f"{symbol}-factor.txt")
    if not sina or not fractions:
        return []
    encoded = sina.decode("utf-8").split("=", 1)[1].split(";", 1)[0].strip().strip('"')
    adjustment = fractions.decode("utf-8").split("=", 1)[1].splitlines()[0].rstrip(";")
    factors = sorted((r["d"], number(r["f"])) for r in json.loads(adjustment)["data"])
    factor_days = [day for day, _ in factors]
    result = []
    for row in decoder.call("recentRows", encoded):
        day = row["date"][:10]
        index = bisect_right(factor_days, day) - 1
        if index >= 0 and factors[index][1] > 0:
            result.append((day, number(row["close"]) / factors[index][1], number(row["volume"])))
    return result


def weights_from_rows(
    rows: list[tuple[str, float]],
    expected: int,
    stamp: str,
    source: str,
    codes: list[str],
) -> IndexWeights:
    weights = dict(rows)
    if len(weights) != expected or not 98 <= sum(weights.values()) <= 102:
        raise ValueError(f"incomplete published index weights: {source} {stamp}")
    return IndexWeights(
        np.array([weights.get(code, 0) for code in codes]), source, stamp, sum(weights.values())
    )


def index_weights(folder: Path, dates: list[str], codes: list[str], caps, float_caps):
    portfolios = {}
    float_by_stock = dict(zip(codes, float_caps, strict=True))
    for code, expected in CSI_INDICES.items():
        file = folder / f"{code}-closeweight.xls"
        if not file.is_file():
            continue
        frame = pd.read_excel(file, engine="xlrd")
        if frame["日期Date"].nunique() != 1:
            raise ValueError(f"mixed weight dates for {code}")
        stamp = date.fromisoformat(str(frame["日期Date"].iloc[0])).isoformat()
        if stamp in dates[:-5]:
            rows = [
                (str(c).zfill(6), number(w))
                for c, w in zip(
                    frame["成份券代码Constituent Code"],
                    frame["权重(%)weight"],
                    strict=True,
                )
            ]
            portfolios[code] = weights_from_rows(rows, expected, stamp, "中证指数", codes)
    for code, expected in CNI_INDICES.items():
        files = sorted(folder.glob(f"{code}-*.json"))
        for file in reversed(files):
            records = read_json(file)["rows"]
            stamps = {r["dateStr"] for r in records}
            if len(stamps) != 1:
                raise ValueError(f"mixed weight dates for {code}")
            stamp = next(iter(stamps))
            if stamp in dates:
                rows = [(r["seccode"], number(r["weight"])) for r in records]
                if len({stock for stock, _ in rows}) != expected:
                    raise ValueError(f"incomplete CNI members for {code}")
                omitted = [stock for stock, weight in rows if not np.isfinite(weight)]
                source = "国证指数"
                if omitted:
                    known = sum(weight for _, weight in rows if np.isfinite(weight))
                    proxies = np.array([float_by_stock.get(stock, 0) for stock in omitted])
                    if not 0 < known < 100 or np.count_nonzero(proxies) < 0.8 * len(omitted):
                        break
                    estimates = dict(
                        zip(omitted, proxies / proxies.sum() * (100 - known), strict=True)
                    )
                    rows = [(stock, estimates.get(stock, weight)) for stock, weight in rows]
                    source = "国证样本 · 缺项按流通市值估算"
                portfolios[code] = weights_from_rows(rows, expected, stamp, source, codes)
                break
    shanghai = np.array([exchange(code) == "sh" for code in codes])
    shanghai_cap = np.where(shanghai, caps, 0)
    portfolios["000001"] = IndexWeights(
        shanghai_cap, "沪市 A 股总市值近似", dates[-1], float(shanghai_cap.sum())
    )
    if np.count_nonzero(float_caps) > 4000:
        portfolios["881001.WI"] = IndexWeights(
            float_caps, "沪深 A 股流通市值近似", dates[-1], float(float_caps.sum())
        )
    return portfolios


def build(as_of: str, cache: Path, inputs: Path) -> dict:
    dates = [d for d in cached_sessions(as_of) if d <= as_of][-320:]
    if not dates or dates[-1] != as_of:
        raise ValueError("as-of date must be a known trading session")
    archived = inputs / "platform-snapshots.json"
    if archived.is_file():
        snapshot = read_json(archived)
    else:
        meta = read_dataset_metadata("stocks") or {}
        members_meta = read_dataset_metadata("memberships") or {}
        if meta.get("status") != "ready" or (meta.get("observed_at") or "")[:10] != as_of:
            raise ValueError("a ready platform stock snapshot is required for the selected date")
        if (members_meta.get("observed_at") or "")[:10] != as_of:
            raise ValueError("the industry snapshot must match the selected date")
        snapshot = {
            "date": as_of,
            "source": meta["source"],
            "quotes": read_dataset("stocks"),
            "memberships": read_dataset("memberships"),
        }
        if any((r.get("observedAt") or "")[:10] > as_of for r in snapshot["quotes"]):
            raise ValueError("re-read the stock snapshot after the current refresh finishes")
        write_local_json(
            f"raw/research/a-share-style-factors/{as_of}/platform-snapshots.json", snapshot
        )
    if snapshot["date"] != as_of:
        raise ValueError("archived stock snapshot date mismatch")

    anchor = date.fromisoformat(as_of)
    year = anchor.year if anchor.month >= 11 else anchor.year - 1
    balance = statement(inputs / f"RPT_DMSK_FN_BALANCE-{year}-09-30.json", as_of)
    current = statement(inputs / f"RPT_LICO_FN_CPD-{year}-09-30.json", as_of)
    previous = statement(inputs / f"RPT_LICO_FN_CPD-{year - 1}-09-30.json", as_of)
    annual = statement(inputs / f"RPT_LICO_FN_CPD-{year - 1}-12-31.json", as_of)
    industry = industry_code(snapshot["memberships"])
    prices_map = {
        row["code"]: number(row.get("nmc"))
        for row in json.loads(cached_price(cache / "universe.json"))
    }
    quotes = [
        r
        for r in snapshot["quotes"]
        if exchange(r["securityCode"])
        and number(r.get("marketCapYuan")) > 0
        and number(r.get("price")) > 0
        and (r.get("observedAt") or "")[:10] == as_of
    ]
    codes = [r["securityCode"] for r in quotes]
    positions = {d: i for i, d in enumerate(dates)}
    prices = np.full((len(dates), len(codes)), np.nan)
    volume = np.full_like(prices, np.nan)
    cap = np.array([number(r["marketCapYuan"]) for r in quotes])
    close = np.array([number(r["price"]) for r in quotes])
    pb = np.array([number(r.get("pb")) for r in quotes])
    book = cap / np.where(pb != 0, pb, np.nan)
    free_float = np.array([prices_map.get(code, np.nan) for code in codes])
    free_float = np.where(np.isfinite(free_float) & (free_float > 0), free_float, 0)
    earnings = np.full(len(codes), np.nan)
    growth = np.full((len(codes), 2), np.nan)
    leverage = np.full(len(codes), np.nan)
    announcements = ["9999-12-31"] * len(codes)
    industries = np.array([industry.get(code, -1) for code in codes], dtype=np.int64)
    with MiniRacer() as decoder:
        decoder.eval(hk_js_decode)
        decoder.eval("function recentRows(encoded) { return d(encoded).slice(-420); }")
        for col, code in enumerate(codes):
            for day, price, shares in read_daily(cache, exchange(code) + code, decoder):
                if day in positions and price > 0:
                    prices[positions[day], col] = price
                    if shares >= 0:
                        volume[positions[day], col] = shares
            if not np.isclose(prices[-1, col], close[col], rtol=0.003, atol=0.005):
                prices[:, col] = np.nan
                volume[:, col] = np.nan
            if any(code not in table for table in (balance, current, previous, annual)):
                continue
            report = current[code]
            earnings[col] = (
                number(report["PARENT_NETPROFIT"])
                + number(annual[code]["PARENT_NETPROFIT"])
                - number(previous[code]["PARENT_NETPROFIT"])
            )
            growth[col] = [number(report["YSTZ"]), number(report["SJLTZ"])]
            assets = number(balance[code]["TOTAL_ASSETS"])
            if assets > 0:
                leverage[col] = number(balance[code]["TOTAL_LIABILITIES"]) / assets
            announcements[col] = max(
                t[code]["NOTICE_DATE"] for t in (balance, current, previous, annual)
            )
    result = calculate_attribution(
        dates,
        prices,
        volume,
        cap,
        close,
        book,
        earnings,
        growth,
        leverage,
        announcements,
        industries,
        index_weights(inputs, dates, codes, cap, free_float),
    )
    return {
        **result,
        "schemaVersion": 1,
        "universe": len(codes),
        "financialPeriod": f"{year}-09-30",
        "sources": ["腾讯／新浪复权日线", "东方财富行情与财报", "中证指数", "国证指数"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of", required=True, type=date.fromisoformat)
    parser.add_argument("--price-cache-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    root = hedge_board_data_root()
    stamp = str(args.as_of)
    cache = root / "raw/equity/crowding_price_cache" / str(args.price_cache_date)
    inputs = root / "raw/research/a-share-style-factors" / stamp
    result = build(stamp, cache, inputs)
    write_local_json(OUTPUT, result)
    print(stamp, result["samples"], result["universe"])
    print([(r["id"], r["weightDate"], r["coverage"]) for r in result["indices"]])


if __name__ == "__main__":
    main()
