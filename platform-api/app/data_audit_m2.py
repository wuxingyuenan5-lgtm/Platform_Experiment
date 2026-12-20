"""Check the five-region common month against the actual refresh receipt."""

from datetime import UTC, date, datetime, timedelta
from math import isfinite

from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError

_REGIONS = {"us": "美国", "cn": "中国", "eu": "欧元区", "jp": "日本", "gb": "英国"}
_SERIES = {"global_m2_proxy", "global_m2_proxy_yoy"} | {
    f"global_m2_{region}_{kind}" for region in _REGIONS for kind in ("component", "share")
}


def m2_receipt(now):
    try:
        doc = read_local_json("public/v1/global-m2-refresh.json")
        checked = datetime.fromisoformat(doc["checkedAt"])
        if not timedelta() <= now - checked <= timedelta(hours=48):
            return None
        if doc.get("status") == "error":
            return doc
        if doc.get("status") != "ready":
            return None
        batch = read_local_json("logs/refresh-latest.json")
        if batch.get("completedAt") and datetime.fromisoformat(batch["completedAt"]) > checked:
            steps = [s for s in batch["steps"] if s.get("command") == "refresh-global-m2"]
            if len(steps) != 1 or steps[0].get("exitCode") != 0:
                return None
        values = doc["series"]
        if (
            not isinstance(values, dict)
            or set(values) != _SERIES
            or any(type(v) not in (float, int) or not isfinite(v) for v in values.values())
        ):
            return None
        inputs = doc["inputs"]
        if not isinstance(inputs, dict) or set(inputs) != set(_REGIONS):
            return None
        today = now.astimezone(UTC).date()
        months = [date.fromisoformat(month + "-01") for month in inputs.values()]
        common = min(months)
        if (
            common.isoformat() == doc["commonThrough"]
            and max(months) < today.replace(day=1)
            and (today.year - common.year) * 12 + today.month - common.month == 2
        ):
            return doc
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError, ResearchProviderError):
        return None
    return None


def classify_m2(item, row, receipt):
    sid = row["seriesId"]
    ev = item["evidence"]
    if (
        not receipt
        or sid not in _SERIES
        or row.get("source") != "methodology_proxy"
        or row.get("methodologyVersion") != "global_m2_five_region_monthly_fx_v1"
        or ev.get("dateConflict")
        or ev.get("valueConflict")
        or item["status"] not in ("healthy", "warning")
    ):
        return
    if receipt["status"] == "error":
        ev.update(upstreamFailed=True, collector="refresh-global-m2")
        item.update(status="warning", message="全球 M2 采集未完成，保留上次共同月份")
        return
    if (
        item["status"] != "warning"
        or ev.get("reason") != "past_due"
        or receipt["commonThrough"] != ev.get("sourceDate")
        or row.get("latestValue") != receipt["series"][sid]
        or row.get("frequency") != "monthly"
        or row.get("status") != "ready"
        or row.get("isStale")
        or "upstream_refresh_failed" in (row.get("qualityFlags") or [])
        or ev.get("waitingForInputs")
        or ev.get("reviewPending")
    ):
        return
    month = receipt["commonThrough"][:7]
    awaiting = "、".join(
        label for region, label in _REGIONS.items() if receipt["inputs"][region] == month
    )
    ev.update(
        reason="publication_lag",
        disclosureJob="refresh-global-m2",
        sourceCheckedAt=receipt["checkedAt"],
        componentMonths=receipt["inputs"],
    )
    for field in ("daysPastExpected", "expectedDate"):
        ev.pop(field, None)
    item.update(status="info", message=f"五地区及汇率已核验，共同月份为 {month}，{awaiting}待更新")
