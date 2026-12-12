"""Public A-share monitors. GET reads local data; background collection is isolated.

No Choice calls, authenticated/premium endpoints, synthetic observations or zero fill.
"""

import asyncio
import hashlib
import json
import logging
import re
import ssl
from functools import lru_cache
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import truststore
from bs4 import BeautifulSoup

from app.research_equity_metrics import number
from app.research_equity_sources import archive, publish_artifact, read_artifact

BASE = "https://legulegu.com"
METRICS = {
    "netProfitYoy": "净利润同比", "orYoy": "营业收入同比", "opYoy": "营业利润同比",
    "trYoy": "营业总收入同比", "ebtYoy": "利润总额同比", "roeYoy": "ROE同比增长率",
}
_LOCK = asyncio.Lock()


def series(rows, fields):
    result = []
    for row in rows:
        day = str(row.get("date", row.get("quarter", "")))
        datetime.strptime(day, "%Y-%m-%d")
        result.append({"date": day, **{target: number(row.get(source)) for target, source in fields.items()}})
    if len({r["date"] for r in result}) != len(result):
        raise ValueError("duplicate_dates")
    if not result or not any(any(r[k] is not None for k in fields) for r in result):
        raise ValueError("empty_series")
    return sorted(result, key=lambda r: r["date"])


def industry_growth(content):
    soup = BeautifulSoup(content, "html.parser")
    table = soup.select_one("table.middle-avg-indicator-table")
    if table is None:
        raise ValueError("industry_growth_table_missing")
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", table.select_one("thead").get_text())[:2]
    if len(dates) != 2 or dates[0] <= dates[1]:
        raise ValueError("industry_growth_dates_invalid")
    rows = []
    for tr in table.select("tr.sw-industry-item"):
        link = tr.select_one('a[href*="sw-industry-2021?"]')
        toggle = tr.select_one(".sw-sub-toggle")
        if toggle is None:  # The final row is the all-A aggregate, not a 32nd industry.
            continue
        code = toggle["data-code"]
        values = [number(tr.select_one("." + key).get_text(strip=True).removesuffix("%"))
                  for key in ["current-value", "before-value", "dif-value"]]
        current, previous, reported_change = values
        change = current - previous if current is not None and previous is not None else None
        if change is not None and reported_change is not None and abs(change - reported_change) > Decimal("0.011"):
            raise ValueError("industry_growth_change_mismatch")
        rows.append({"code": code, "name": link.get_text(strip=True), "date": dates[0],
                     "previousDate": dates[1], "value": current, "previous": previous, "change": change})
    if len(rows) != 31 or len({r["code"] for r in rows}) != 31:
        raise ValueError("industry_growth_coverage_invalid")
    return rows


def parse(key, raw):
    if key == "dividend":
        return [{"code": code, "name": name, "history": series(raw[code], {"value": "addDvTtm", "close": "close"})}
                for code, name in [("shangzheng", "上证A股"), ("shenzheng", "深证A股"),
                                   ("chuangyeban", "创业板"), ("kechuangban", "科创板")]]
    if key.startswith("fund_"):
        result = series(raw, {"value": "position", "close": "close"})
        if any(r["value"] is not None and not 0 <= r["value"] <= 100 for r in result):
            raise ValueError("fund_position_invalid")
        return result
    if key == "growth":
        return series(raw["middleIndicatorItemMap"]["all"]["middleIndicators"], {k: k for k in METRICS})
    if key.startswith("growth_"):
        return industry_growth(raw)
    if key == "industry":
        dates = raw["dates"]
        result = []
        for item in raw["swCodeNames"]:
            values = raw["congestions"][item["indexCode"]]
            if len(dates) != len(values):
                raise ValueError("industry_dates_mismatch")
            history = series([{"date": d, **v} for d, v in zip(dates, values, strict=True)],
                             {"turnover": "turnoverRateFQuantile", "amount": "amountCongestionQuantile"})
            if any(v is not None and not 0 <= v <= 100 for r in history for k, v in r.items() if k != "date"):
                raise ValueError("industry_percentile_invalid")
            result.append({"code": item["indexCode"], "name": item["indexName"], "history": history})
        if len(result) != 31 or len({row["code"] for row in result}) != 31:
            raise ValueError("industry_coverage_invalid")
        return result
    if key == "congestion":
        for r in raw["items"]:
            value, top, total = (number(r.get(k)) for k in ["congestion", "top5Amount", "totalAmount"])
            if value is not None and top is not None and total is not None:
                if total <= 0 or abs(top / total - value) > Decimal("0.000051"):
                    raise ValueError("congestion_ratio_mismatch")
        rows = series(raw["items"], {"value": "congestion", "close": "close"})
        for r in rows:
            if r["value"] is not None:
                if not 0 <= r["value"] <= 1:
                    raise ValueError("congestion_ratio_invalid")
                r["value"] *= 100
        return rows
    raise ValueError("unknown_source")


def merge_history(old, new):
    # Preserve history outside the public rolling window and actual same-day revisions.
    return sorted({r["date"]: r for r in [*old, *new]}.values(), key=lambda r: r["date"])


@lru_cache(maxsize=2)
def _monitor_view(revision):
    return read_artifact("cn-monitor") or {"sources": {}, "generatedAt": None}


def _congestion_with_indices(source):
    from app.research_etf_tracking import read

    closes = {}
    for key in ("hs300", "chinext", "star50"):
        history = read(f"index-turnover/{key}").get("data", {}).get("rows", [])
        closes[key] = {
            row["date"]: close for row in history
            if (close := number(row.get("close"))) is not None and close > 0
        }
    return {**source, "data": [
        {**row, **{key: days.get(row["date"]) for key, days in closes.items()}}
        for row in source.get("data", [])
    ]}


def read_monitor(keys=None):
    if keys is not None:
        from app.research_local_data import local_json_revision
        data = _monitor_view(local_json_revision("public/v1/equity/cn-monitor.json"))
        allowed = {"dividend", "congestion", "industry", "growth",
                   *["fund_"+k for k in ["stock", "pingheng", "linghuo"]],
                   *["growth_"+k for k in METRICS]}
        if not set(keys) <= allowed:
            raise ValueError("unknown_monitor_source")
        sources = {k: v for k, v in data.get("sources", {}).items() if k in keys and k != "congestion"}
        if "congestion" in keys:
            from app.data_audit_calendar import cached_sessions

            reference = data.get("sources", {}).get("congestion", {})
            equity = read_artifact("cn") or {}
            local = {
                row["date"]: row["top5PctAmountShare"]
                for row in equity.get("structureHistory", [])
                if row.get("top5PctAmountShare") is not None
            }
            first_local = min(local, default=None)
            archived = {
                row["date"]: row["value"] for row in reference.get("data", [])
                if row.get("value") is not None and (first_local is None or row["date"] < first_local)
            }
            values = {**archived, **local}
            first, latest = min(values, default=""), max(values, default="")
            dates = values.keys() | {
                row["date"] for row in reference.get("data", [])
                if first <= row["date"] <= latest
            }
            if first_local and archived:
                last_archived = max(archived)
                dates.update(day for day in cached_sessions(latest) if last_archived < day <= latest)
            sources["congestion"] = _congestion_with_indices({
                "status": "ready" if dates else "no_data",
                "fetchedAt": equity.get("generatedAt"),
                "data": [{"date": day, "value": values.get(day)} for day in sorted(dates)],
                "referenceEnd": max(archived, default=None),
                "platformStart": first_local,
            })
        return {"generatedAt": data.get("generatedAt"), "sources": sources}
    return read_artifact("cn-monitor") or {"sources": {}, "generatedAt": None}


def industry_observation_date(data):
    dates = []
    for row in data:
        dates.append(next((
            point["date"]
            for point in reversed(row.get("history", []))
            if point.get("amount") is not None and point.get("turnover") is not None
        ), ""))
    return min(dates, default="")


async def collect(force=False, *, keys=None):
    async with _LOCK:
        now = datetime.now(UTC)
        stamp = now.isoformat()
        document = read_monitor()
        sources = document.setdefault("sources", {})
        definitions = {
            "dividend": ("guxilv", "guxilv", {}),
            "congestion": ("ashares-congestion", "ashares-congestion", {}),
            "industry": ("sw-congestion", "sw-congestion", {"level": 1, "severalTradeDays": 30}),
            "growth": ("middle-avg-indicator?indicatorCode=roeYoy", "middle-indicators-all", {}),
            **{f"fund_{k}": (f"fund-position/pos-{k}", "fund-position", {"type": f"pos_{k}", "category": "总仓位", "marketId": 5})
               for k in ["stock", "pingheng", "linghuo"]},
            **{f"growth_{k}": (f"middle-avg-indicator?indicatorCode={k}", None, {}) for k in METRICS},
        }
        local_now = now.astimezone(ZoneInfo("Asia/Shanghai"))
        local_day = local_now.date().isoformat()
        expected_industry_date = None
        if local_now.hour >= 16 and (keys is None or "industry" in keys):
            from app.data_audit_calendar import cached_sessions

            if local_day in await asyncio.to_thread(cached_sessions, local_day):
                expected_industry_date = local_day
        context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        async with httpx.AsyncClient(verify=context, timeout=httpx.Timeout(25, connect=10), follow_redirects=True,
                                    headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json,text/html"}) as client:
            for key, (page, api, params) in definitions.items():
                if keys is not None and key not in keys:
                    continue
                old = sources.get(key, {})
                last = old.get("attemptedAt")
                if not force and last:
                    awaiting_close = (
                        key == "industry"
                        and expected_industry_date is not None
                        and industry_observation_date(old.get("data", [])) < expected_industry_date
                    )
                    hours = 1 if old.get("status") == "error" or awaiting_close else 20
                    if now - datetime.fromisoformat(last) < timedelta(hours=hours):
                        continue
                try:
                    response = await client.get(f"{BASE}/stockdata/{page}")
                    response.raise_for_status()
                    page_content = response.content
                    if api:
                        csrf = BeautifulSoup(page_content, "html.parser").select_one('meta[name="_csrf"]')["content"]
                        token = hashlib.md5(now.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat().encode()).hexdigest()
                        response = await client.get(f"{BASE}/api/stockdata/{api}", params={"token": token, **params},
                                                    headers={"X-CSRF-Token": csrf})
                        response.raise_for_status()
                        raw = json.loads(response.content, parse_float=Decimal)
                    else:
                        raw = page_content
                    data = parse(key, raw)
                    previous = old.get("data", [])
                    if key == "industry" or key == "dividend":
                        lookup = {r["code"]: r for r in previous}
                        for r in data:
                            r["history"] = merge_history(lookup.get(r["code"], {}).get("history", []), r["history"])
                    elif not key.startswith("growth_"):
                        data = merge_history(previous, data)
                    digest = await asyncio.to_thread(archive, f"legu_{key}", response.content, stamp)
                    sources[key] = {"status": "ready", "fetchedAt": stamp, "attemptedAt": stamp,
                                    "sourceUrl": f"{BASE}/stockdata/{page}", "rawSha256": digest, "data": data}
                except Exception as exc:
                    logging.getLogger(__name__).warning("CN monitor %s: %s", key, type(exc).__name__)
                    sources[key] = {**old, "status": "error", "attemptedAt": stamp, "error": type(exc).__name__,
                                    "sourceUrl": f"{BASE}/stockdata/{page}"}
                document["generatedAt"] = stamp
                await asyncio.to_thread(publish_artifact, "cn-monitor", document)
        return document


async def run_periodic():
    while True:
        try:
            await collect()
        except Exception:
            logging.getLogger(__name__).exception("CN monitor refresh failed")
        try:
            from app.research_cn_crowding import collect_crowding, collect_industry_crowding
            await collect_crowding()
            await collect_industry_crowding()
        except Exception:
            logging.getLogger(__name__).exception("CN crowding refresh failed")
        try:
            from app.research_cn_price_breadth import collect_price_breadth
            await collect_price_breadth()
        except Exception:
            logging.getLogger(__name__).exception("CN price breadth refresh failed")
        await asyncio.sleep(300)
