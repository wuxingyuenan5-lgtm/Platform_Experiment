"""Verify a delayed observation against the original FRED Table Data release."""

import gzip
import hashlib
import json
import re
import zlib
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from math import isfinite
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from app.research_local_data import hedge_board_data_root, read_local_json
from app.research_provider_errors import ResearchProviderError

_DAILY = {
    "us_treasury_3m": "DGS3MO",
    "us_10y_real_yield": "DFII10",
    "us_financial_cp_3m": "DCPF3M",
    "baa_10y_spread": "BAA10Y",
    "us_ig_oas": "BAMLC0A0CM",
    "us_hy_oas": "BAMLH0A0HYM2",
    "gold_gvz": "GVZCLS",
    "oil_ovx": "OVXCLS",
}
# Identity, unit, observation weekday, days to issue, next weekly cutoff (Chicago).
# Irregular holiday issues stay under review until independently verified.
_WEEKLY_RELEASE = {
    "oil_wti_spot": ("DCOILWTICO", "usd_per_barrel", 1, 1, 14, 35),
    "oil_gulf_gasoline_spot": ("DGASUSGULF", "usd_per_gallon", 1, 1, 14, 35),
    "oil_gulf_diesel_spot": ("DDFUELUSGULF", "usd_per_gallon", 1, 1, 14, 35),
    "oil_gulf_jet_spot": ("DJFUELUSGULF", "usd_per_gallon", 1, 1, 14, 35),
    "us_continued_claims": ("CCSA", "persons", 5, 12, 7, 30),
}
_MONTHLY = {
    "us_job_openings": "JTSJOL",
    "us_durable_orders": "DGORDER",
    "us_core_capex_orders": "NEWORDER",
    "it_10y_yield_monthly": "IRLTLT01ITM156N",
    "us_real_pce": "PCEC96",
    "us_cfnai": "CFNAI",
    "us_cfnai_ma3": "CFNAIMA3",
    "us_retail_total": "MRTSSM44X72USS",
    "us_retail_auto": "MRTSSM441USS",
    "us_retail_gas": "MRTSSM447USS",
    "us_retail_building": "MRTSSM444USS",
    "us_retail_foodservice": "MRTSSM722USS",
}
_RETAIL = (
    "us_retail_total",
    "us_retail_auto",
    "us_retail_gas",
    "us_retail_building",
    "us_retail_foodservice",
    "us_cpi",
)
_JOINS = {
    "ust_2y_3m_pct": ("us_treasury_2y", "us_treasury_3m"),
    "ust_10y_3m_spread": ("us_treasury_10y", "us_treasury_3m"),
    "it_de_10y_spread": ("it_10y_yield_monthly", "de_10y_yield_monthly"),
    "us_real_pce_mom": ("us_real_pce",),
    "us_real_retail_control": _RETAIL,
    "us_real_retail_control_mom": _RETAIL,
}
_MOM = {
    "us_durable_orders_mom": "us_durable_orders",
    "us_core_capex_orders_mom": "us_core_capex_orders",
}
_INVALID = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    OverflowError,
    ResearchProviderError,
)


def _valid(row):
    points = row.get("observations") or []
    return (
        row.get("status") == "ready"
        and not row.get("isStale")
        and points
        and not {
            "upstream_refresh_failed",
            "stale_latest_observation",
            "upstream_not_ready",
            "upstream_series_unavailable",
        }.intersection(row.get("qualityFlags") or [])
        and points[-1]["date"] == row["observationDate"]
        and points[-1]["value"] == row["latestValue"]
        and type(row["latestValue"]) in (float, int)
        and isfinite(row["latestValue"])
    )


def _raw_table(folder, url, now):
    path = max(folder.glob("*.metadata.json"))
    metadata = json.loads(path.read_text(encoding="utf8"))
    stamp = datetime.fromisoformat(metadata["retrievedAt"])
    digest = metadata["sha256"]
    if (
        path.stem != stamp.astimezone(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".metadata"
        or not timedelta() <= now - stamp <= timedelta(hours=24)
        or metadata["url"] != url
        or metadata["encoding"] != "gzip"
        or not re.fullmatch("[0-9a-f]{64}", digest)
    ):
        raise ValueError("Invalid or expired release receipt")
    raw = folder / "objects" / digest[:2] / (digest + ".html.gz")
    content = gzip.decompress(raw.read_bytes())
    if len(content) != metadata["bytes"] or hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("Release receipt checksum mismatch")
    return metadata, content


def fred_receipt(row, code, now):
    """Never infer publication from a fresh dashboard rebuild or aggregate job."""
    try:
        if (
            not _valid(row)
            or row["source"] != "fred"
            or row["sourceSeriesId"] != code
            or row["sourceUrl"] != f"https://fred.stlouisfed.org/data/{code}"
        ):
            return None
        folder = hedge_board_data_root() / "raw/research" / f"fred_table_{code}"
        metadata, _ = _raw_table(folder, row["sourceUrl"], now)
        if (
            metadata["seriesId"] != code
            or metadata["observationDate"] != row["observationDate"]
            or metadata["latestValue"] != row["latestValue"]
        ):
            return None
        return metadata
    except (*_INVALID, EOFError, zlib.error):
        return None


def _release(row, expected, now):
    sid = row["seriesId"]
    weekly = _WEEKLY_RELEASE.get(sid)
    code = weekly[0] if weekly else _DAILY.get(sid) or _MONTHLY.get(sid)
    if not code or not (proof := fred_receipt(row, code, now)):
        return None
    updated = date.fromisoformat(proof["lastUpdated"].split()[0])
    day = date.fromisoformat(row["observationDate"])
    today = now.astimezone(UTC).date()
    if not day <= updated <= today:
        return None
    if weekly:
        _, unit, weekday, lag, hour, minute = weekly
        local = now.astimezone(ZoneInfo("America/Chicago"))
        deadline = datetime.combine(updated + timedelta(days=7), datetime.min.time(), local.tzinfo)
        claims = sid == "us_continued_claims"
        if (
            row["frequency"] == ("weekly" if claims else "daily_business_day")
            and row["unit"] == unit
            and proof["frequency"] == ("Weekly, Ending Saturday" if claims else "Daily")
            and day.weekday() == weekday
            and updated == day + timedelta(days=lag)
            and updated
            <= datetime.fromisoformat(proof["retrievedAt"]).astimezone(local.tzinfo).date()
            and local < deadline + timedelta(hours=hour, minutes=minute)
        ):
            return proof
        return None
    if sid in _DAILY and row["frequency"] == "daily_business_day":
        following = day + timedelta(days=1)
        while following.weekday() >= 5:
            following += timedelta(days=1)
        if day.weekday() < 5 and following == updated == expected and (today - updated).days <= 3:
            return proof
    if sid in _MONTHLY and row["frequency"] == "monthly" and day.day == 1:
        if (
            (today.year - day.year) * 12 + today.month - day.month == 2
            and (today - updated).days <= 31
            and (updated.year, updated.month) != (day.year, day.month)
        ):
            return proof
    return None


_CP_URL = "https://www.federalreserve.gov/releases/cp/rates.htm"


def _previous_weekday(day):
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def _paper_days(body, now, paper):
    # Read only the daily AA nonfinancial 90-day column. The same page also
    # contains weekly averages (including the unfinished Friday) and AA financial.
    page = BeautifulSoup(body, "html.parser")
    local = now.astimezone(ZoneInfo("America/New_York"))
    posted = local.date()
    if posted.weekday() >= 5 or local.hour < 13:
        posted = _previous_weekday(posted)
    updated = page.select_one("#lastUpdate")
    if not updated or updated.get_text(strip=True) not in {
        f"Last Update: {posted:%B} {posted.day}, {posted.year}",
        posted.strftime("Last Update: %B %d, %Y"),
    }:
        return []
    table = page.find("table")
    if not table or any(
        len(cells := table.select("th#" + key)) != 1 or cells[0].get_text(strip=True) != title
        for key, title in (("h1_1", "AA nonfinancial"), ("h2_5", "90-day"), ("b", "Daily"))
    ):
        return []
    target = date.fromisoformat(paper["observationDate"])
    missing = []
    for row in reversed(table.select("tr")):
        if row.select_one("th#b"):
            break
        day = _previous_weekday(posted)
        label = row.find("th")
        values = row.select('td[headers~="b"][headers~="h1_1"][headers~="h2_5"]')
        if not label or len(values) != 1:
            return []
        expected = f"{day:%b} {day.day}"
        if label.get_text(strip=True).replace(".", "").replace("Sept ", "Sep ") != expected:
            return []
        value = values[0].get_text(strip=True)
        if day == target:
            if re.fullmatch(r"-?\d+\.\d+", value) and Decimal(value) == Decimal(
                str(paper["latestValue"])
            ):
                return list(reversed(missing))
            return []
        if value != "n.a." or day < target:
            return []
        missing.append(day.isoformat())
        posted = day
    return []


def _classify_paper(item, row, now):
    ev = item["evidence"]
    sid = row["seriesId"]
    if sid not in {"us_nonfinancial_cp_3m", "nonfinancial_cp_sofr_spread"}:
        return
    spread = sid == "nonfinancial_cp_sofr_spread"
    day = ev["sourceDate"]
    paper = read_local_json("public/v1/macro/series/us_nonfinancial_cp_3m.json") if spread else row
    if (
        paper["seriesId"] != "us_nonfinancial_cp_3m"
        or paper["unit"] != "percent"
        or paper["frequency"] != "daily_business_day"
        or paper["observationDate"] != day
        or not (proof := fred_receipt(paper, "DCPN3M", now))
        or proof["retrievedAt"] != ev["sourceCheckedAt"]
    ):
        return
    meta, body = _raw_table(hedge_board_data_root() / "raw/research/fed_cp_rates", _CP_URL, now)
    days = _paper_days(body, now, paper)
    if not days:
        return
    if spread:
        sofr = read_local_json("public/v1/macro/series/sofr.json")
        rates = [x["value"] for x in sofr["observations"] if x["date"] == day]
        if (
            row["source"] != "derived"
            or row["sourceSeriesId"] != "us_nonfinancial_cp_3m;sofr"
            or row["unit"] != "basis_points"
            or row["frequency"] != paper["frequency"]
            or "exact_date_join_no_fill" not in row["qualityFlags"]
            or not _valid(sofr)
            or sofr["seriesId"] != "sofr"
            or sofr["source"] != "fred"
            or sofr["sourceSeriesId"] != "SOFR"
            or sofr["unit"] != "percent"
            or sofr["observationDate"] < days[-1]
            or len(rates) != 1
            or type(rates[0]) not in (int, float)
            or not isfinite(rates[0])
            or (Decimal(str(paper["latestValue"])) - Decimal(str(rates[0]))) * 100
            != Decimal(str(row["latestValue"]))
        ):
            return
    ev.update(
        reason="source_value_missing",
        disclosureJob="Federal Reserve CP",
        reference=_CP_URL,
        releaseCheckedAt=meta["retrievedAt"],
        missingQuoteDates=days,
    )
    ev.pop("expectedDate", None)
    ev.pop("daysPastExpected", None)
    note = "同日利差" if spread else "有效报价"
    item.update(status="info", message=f"美联储日表截至 {days[-1]} 未报新值，{note}保留至 {day}")


def classify_fred(item, row, now):
    ev = item["evidence"]
    weekly = row.get("seriesId") in _WEEKLY_RELEASE
    if (
        (
            item["status"] != "warning"
            and not (weekly and item["status"] == "error" and ev.get("reason") == "past_due")
        )
        or ev.get("reason") not in {"past_due", "no_new_quote"}
        or any(
            ev.get(k)
            for k in (
                "upstreamFailed",
                "waitingForInputs",
                "dateConflict",
                "valueConflict",
                "reviewPending",
            )
        )
    ):
        return
    try:
        sid = row["seriesId"]
        if ev.get("reason") == "no_new_quote":
            if _valid(row) and row["observationDate"] == ev["sourceDate"]:
                _classify_paper(item, row, now)
            return
        if (
            not weekly
            and sid not in _DAILY
            and sid not in _MONTHLY
            and sid not in _JOINS
            and sid not in _MOM
        ):
            return
        if not _valid(row) or ev["sourceDate"] != row["observationDate"]:
            return
        expected = date.fromisoformat(ev["expectedDate"])
        flags = row.get("qualityFlags") or []
        if sid in _JOINS:
            inputs = _JOINS[sid]
            if (
                row["source"] != "derived"
                or "exact_observation_date_join_no_fill" not in flags
                or {x[6:] for x in flags if x.startswith("input:")} != set(inputs)
            ):
                return
        elif sid in _MOM:
            inputs = (_MOM[sid],)
            if (
                row["source"] != "fred"
                or row["sourceSeriesId"] != _MONTHLY[inputs[0]]
                or "exact_calendar_month_lag:1" not in flags
            ):
                return
        else:
            inputs = (sid,)
        limited = []
        for key in inputs:
            data = row if key == sid else read_local_json(f"public/v1/macro/series/{key}.json")
            if (
                data["seriesId"] != key
                or not _valid(data)
                or data["frequency"] != row["frequency"]
                or data["observationDate"] < ev["sourceDate"]
            ):
                return
            if data["observationDate"] == ev["sourceDate"]:
                proof = _release(data, expected, now)
                if not proof:
                    return
                limited.append(proof)
        if not limited:
            return
    except (*_INVALID, EOFError, zlib.error):
        return
    ev.update(
        reason="publication_lag",
        disclosureJob="FRED",
        sourceCheckedAt=min(p["retrievedAt"] for p in limited),
        fredReleases={p["seriesId"]: p["lastUpdated"] for p in limited},
    )
    ev.pop("expectedDate", None)
    ev.pop("daysPastExpected", None)
    through = ev["sourceDate"][:7] if row["frequency"] == "monthly" else ev["sourceDate"]
    note = "按共同观测日计算" if sid in _JOINS else "仍在披露窗口内"
    if weekly:
        note = "续领人数仍在周度披露窗口内" if sid == "us_continued_claims" else "日数据按周发布"
    item.update(status="info", message=f"FRED 最新发布已核对，{note}，数据截至 {through}")
