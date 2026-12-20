"""Verify a delayed observation against the original FRED Table Data release."""

import gzip
import hashlib
import json
import re
import zlib
from datetime import UTC, date, datetime, timedelta
from math import isfinite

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
        path = max(folder.glob("*.metadata.json"))
        metadata = json.loads(path.read_text(encoding="utf8"))
        stamp = datetime.fromisoformat(metadata["retrievedAt"])
        digest = metadata["sha256"]
        if (
            path.stem != stamp.astimezone(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".metadata"
            or not timedelta() <= now - stamp <= timedelta(hours=24)
            or metadata["seriesId"] != code
            or metadata["url"] != row["sourceUrl"]
            or metadata["observationDate"] != row["observationDate"]
            or metadata["latestValue"] != row["latestValue"]
            or metadata["encoding"] != "gzip"
            or not re.fullmatch("[0-9a-f]{64}", digest)
        ):
            return None
        raw = folder / "objects" / digest[:2] / (digest + ".html.gz")
        content = gzip.decompress(raw.read_bytes())
        if len(content) != metadata["bytes"] or hashlib.sha256(content).hexdigest() != digest:
            return None
        return metadata
    except (*_INVALID, EOFError, zlib.error):
        return None


def _release(row, expected, now):
    sid = row["seriesId"]
    code = _DAILY.get(sid) or _MONTHLY.get(sid)
    if not code or not (proof := fred_receipt(row, code, now)):
        return None
    updated = date.fromisoformat(proof["lastUpdated"].split()[0])
    day = date.fromisoformat(row["observationDate"])
    today = now.astimezone(UTC).date()
    if not day <= updated <= today:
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


def classify_fred(item, row, now):
    ev = item["evidence"]
    if (
        item["status"] != "warning"
        or ev.get("reason") != "past_due"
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
        if sid not in _DAILY and sid not in _MONTHLY and sid not in _JOINS and sid not in _MOM:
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
    except _INVALID:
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
    item.update(status="info", message=f"FRED 最新发布已核对，{note}，数据截至 {through}")
