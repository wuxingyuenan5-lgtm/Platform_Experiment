"""Separate verified publication lags from missing or failed collections."""

import gzip
import hashlib
import json
import os
import re
import zlib
from datetime import UTC, date, datetime, time, timedelta
from math import isfinite
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from app.research_local_data import hedge_board_data_root, read_local_json
from app.research_provider_errors import ResearchProviderError


def recent_receipts(now):
    """The containing job can be partial. Require success for the individual source."""
    ready = {}
    for name in ("research-refresh", "china-macro-refresh"):
        try:
            report = read_local_json(f"public/v1/{name}.json")
        except ResearchProviderError:
            continue
        rows = report.get("sources")
        if not isinstance(rows, list):
            continue
        # China reports have no root timestamp. Check the individual file instead.
        stamp = report.get("retrievedAt")
        if name == "research-refresh" and not _recent(stamp, now):
            continue
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("source"), str):
                continue
            key = (name, row["source"])
            if key in ready or row.get("status") != "ready" or row.get("error"):
                ready[key] = None
            else:
                ready[key] = stamp or True
    try:
        latest = read_local_json("logs/refresh-latest.json")
    except ResearchProviderError:
        return ready
    completed = latest.get("completedAt")
    steps = latest.get("steps")
    if isinstance(steps, list) and _recent(completed, now):
        for step in steps:
            if isinstance(step, dict) and step.get("command") == "refresh-global-m2":
                ready[("global-m2", "refresh-global-m2")] = (
                    completed if step.get("exitCode") == 0 else None
                )
    return ready


def _recent(stamp, now):
    try:
        return timedelta() <= now - datetime.fromisoformat(stamp) <= timedelta(days=2)
    except (TypeError, ValueError, OverflowError):
        return False


_MONTHLY_FRED = {
    "us_new_home_sales_yoy": "HSN1F",
    "us_new_home_supply": "MSACSR",
    "jp_unemployment": "LRHUTTTTJPM156S",
}
_EUROSTAT = {"ea_unemployment": "geo:EA21", "de_industrial_yoy": "geo:DE"}
_GOLD_STOCKS = {"comex_gold_registered", "comex_gold_eligible", "comex_gold_total"}

# Job, original archive, source, unit and native session clock. Only these
# disclosures have a measured delay between the close and the next publication.
_SESSION_SOURCES = {
    "jp_treasury_10y": (
        "jp10y",
        "jp10y_current",
        "Japan Ministry of Finance",
        "percent",
        "Asia/Tokyo",
    ),
    "ibit_premium_discount": (
        "ibit_premium",
        "ishares_ibit",
        "iShares / BlackRock",
        "percent",
        "America/New_York",
    ),
    "bitb_premium_discount": (
        "bitb_premium",
        "bitb",
        "Bitwise",
        "percent",
        "America/New_York",
    ),
    **{
        sid: ("spdr", "spdr", "SPDR Gold Shares", "tonnes", "America/New_York")
        for sid in ("spdr_holdings", "spdr_holdings_change")
    },
    "cn_margin_financing_balance": (
        "cn_margin",
        "RPTA_WEB_MARGIN_DAILYTRADE",
        "Eastmoney / SSE / SZSE + Choice history",
        "cny_100million",
        "Asia/Shanghai",
    ),
    "cn_margin_buy_share": (
        "cn_margin",
        "RPTA_WEB_MARGIN_DAILYTRADE",
        "Eastmoney / SSE / SZSE + Choice history",
        "percent",
        "Asia/Shanghai",
    ),
    "cn_sse_realized_vol_20d": (
        "cn_margin",
        "RPTA_WEB_MARGIN_DAILYTRADE",
        "Eastmoney / SSE",
        "percent",
        "Asia/Shanghai",
    ),
}
_SESSION_HOSTS = {
    "cn_margin": "datacenter-web.eastmoney.com",
    "jp10y": "www.mof.go.jp",
    "spdr": "api.spdrgoldshares.com",
    "ibit_premium": "www.ishares.com",
    "bitb_premium": "www.bitwiseetfs.com",
}


def _next_weekday(day):
    return day + timedelta(days=3 if day.weekday() == 4 else 1)


def _session_deadline(job, target):
    # First receipts observed in six weeks of archives, in Beijing time.
    # Conservative cap: never extend beyond the next weekday or infer a holiday.
    zone = ZoneInfo("Asia/Shanghai")
    following = _next_weekday(target)
    if job in {"ibit_premium", "bitb_premium"}:
        cap = datetime.combine(following + timedelta(days=1), time.min, zone)
        if job == "bitb_premium":
            return cap
        return min(cap, datetime.combine(target + timedelta(days=2), time(6, 30), zone))
    return datetime.combine(following, time(12, 30), zone)


def _margin_receipt(row, ev):
    # This job publishes the complete table even if its latest exchange session
    # has not appeared yet. A failed fetch must not qualify as a disclosure lag.
    report = read_local_json("public/v1/a-share/derivatives-refresh.json")
    rows = report.get("sources")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return False
    margin = [r for r in rows if r.get("source") == "cn_margin"]
    if len(margin) != 1:
        return False
    entry = margin[0]
    if (
        entry.get("status") != "stale"
        or entry.get("error")
        or not isinstance(entry.get("records"), int)
        or entry["records"] < 21
        or entry.get("observationDate") != ev["sourceDate"]
        or entry.get("expectedObservationDate") != ev["expectedDate"]
    ):
        return False
    if row["seriesId"] == "cn_sse_realized_vol_20d":
        vol = [r for r in rows if r.get("source") == row["seriesId"]]
        return len(vol) == 1 and vol[0].get("status") == "ready" and not vol[0].get("error")
    return set(row["qualityFlags"]) == {
        "choice_margin_history_prefix",
        "upstream_missing_latest_session",
    }


def _valid_margin_page(folder, record):
    digest = record["sha256"]
    if record.get("encoding") != "gzip" or not re.fullmatch("[0-9a-f]{64}", digest):
        return False
    with gzip.open(folder / "objects" / digest[:2] / (digest + ".json.gz")) as stream:
        data = stream.read(2_000_001)
    if len(data) != record["bytes"] or len(data) > 2_000_000:
        return False
    if hashlib.sha256(data).hexdigest() != digest:
        return False
    page = json.loads(data)
    return (
        page["success"] is True
        and page["code"] == 0
        and isinstance(page["result"]["data"], list)
        and bool(page["result"]["data"])
        and f"&pageNumber={page['result']['pages']}&" in record["url"]
    )


def _session_receipt(row, job, archive, report_at, now):
    """Tie a successful producer result to its original, post-close receipt."""
    folder = f"raw/research/{archive}"
    root = hedge_board_data_root() / folder
    filename = max((f for f in os.listdir(root) if f.endswith(".metadata.json")), default=None)
    if not filename:
        return None
    record = read_local_json(f"{folder}/{filename}")
    stamp = record["retrievedAt"]
    checked = datetime.strptime(stamp, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
    reported = datetime.fromisoformat(report_at)
    if (
        filename != stamp + ".metadata.json"
        or record.get("error")
        or datetime.fromisoformat(row["retrievedAt"]) > now
        or not timedelta() <= now - checked <= timedelta(hours=12)
        or not timedelta() <= reported - checked <= timedelta(hours=1)
        or reported > now
    ):
        return None
    url = row["sourceUrl"]
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != _SESSION_HOSTS[job]:
        return None
    if job == "jp10y":
        url = "https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
    if not url or record.get("url") != url:
        return None
    if job == "cn_margin":
        if f"?reportName={archive}&" not in url or not _valid_margin_page(root, record):
            return None
        return checked
    suffix = {"jp10y": ".csv", "spdr": ".xlsx"}.get(job, ".html")
    raw = root / (stamp + suffix)
    return checked if raw.is_file() and raw.stat().st_size else None


def _daily_disclosure(item, row, receipts, now, day):
    sid, ev = row["seriesId"], item["evidence"]
    job, archive, source, unit, zone = _SESSION_SOURCES[sid]
    target = _next_weekday(day)
    deadline = _session_deadline(job, target)
    margin = sid.startswith("cn_margin_")
    value = row.get("latestValue")
    if (
        day.weekday() >= 5
        or ev.get("expectedDate") != target.isoformat()
        or now >= deadline
        or row.get("frequency") != "daily_business_day"
        or row.get("sourceSeriesId") != ("10Y" if job == "jp10y" else None)
        or (row.get("source"), row.get("unit"), row.get("timezone")) != (source, unit, zone)
        or row.get("error")
        or row.get("status") != ("stale" if margin else "ready")
        or row.get("isStale") is not margin
        or not isinstance(row.get("qualityFlags"), list)
        or (
            not margin
            and any(
                str(flag).startswith("upstream_") or flag == "source_value_missing"
                for flag in row["qualityFlags"]
            )
        )
        or type(value) not in (int, float)
        or not isfinite(value)
    ):
        return
    try:
        domain = item["key"].split(".")[1]
        if domain not in {"macro", "commodity", "crypto"}:
            return
        published = read_local_json(f"public/v1/{domain}/series/{sid}.json")
        if published.get("error") or any(
            published[k] != row[k]
            for k in (
                "seriesId",
                "source",
                "sourceSeriesId",
                "sourceUrl",
                "unit",
                "frequency",
                "timezone",
                "observationDate",
                "latestValue",
                "status",
                "isStale",
                "retrievedAt",
                "qualityFlags",
            )
        ):
            return
        for data in (published, row):
            point = data["observations"][-1]
            if point["date"] != day.isoformat() or point["value"] != value:
                return
        if job == "cn_margin":
            if not _margin_receipt(row, ev):
                return
            report_at = row["retrievedAt"]
        else:
            report_at = receipts.get(("research-refresh", job))
        checked = _session_receipt(row, job, archive, report_at, now)
        close = datetime.combine(target, time(16), ZoneInfo(zone))
        if not checked or checked < close:
            return
    except (
        ResearchProviderError,
        OSError,
        EOFError,
        zlib.error,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        OverflowError,
    ):
        # Missing or malformed proof must leave the original past-due warning intact.
        return
    ev.update(
        reason="publication_lag",
        sourceCheckedAt=checked.isoformat(),
        disclosureJob=job,
        estimatedThrough=deadline.isoformat(),
        pendingSession=target.isoformat(),
    )
    ev.pop("daysPastExpected", None)
    ev.pop("expectedDate", None)
    item.update(
        status="info",
        message=f"最新观测为 {day}，{target} 数据待披露。按近期采集记录估计，"
        f"北京时间 {deadline:%m-%d %H:%M} 前仍在披露窗口内",
    )


def _publication(row, ev, today, day):
    sid, source = row["seriesId"], row.get("source")
    flags = row.get("qualityFlags") or []
    age = (today - day).days
    if age < 0:
        return None
    if ev.get("reason") == "source_value_missing":
        # The report arrived on time even though a country did not report.
        if (
            sid.startswith("wgc_reserves_")
            and source == "World Gold Council / IMF IFS"
            and row.get("status") == "no_data"
            and row.get("frequency") == "quarterly"
            and "source_value_missing" in flags
            and "country_reporting_lags" in flags
            and age <= 120
            and day.isoformat() >= str(ev.get("expectedDate"))
        ):
            return "wgc_reserves", "季报已到，来源明确留空"
        return None
    if ev.get("reason") != "past_due" or row.get("status") != "ready":
        return None
    value = row.get("latestValue")
    if type(value) not in (int, float) or not isfinite(value):
        return None
    if row.get("frequency") == "monthly":
        # Permit only the immediately preceding completed month to await release.
        # This does not extend the deadline for the same vintage next month.
        if (today.year - day.year) * 12 + today.month - day.month != 2:
            return None
        if (
            source == "fred"
            and sid in _MONTHLY_FRED
            and row.get("sourceSeriesId") == _MONTHLY_FRED[sid]
        ):
            return _MONTHLY_FRED[sid], "月度数据待下一期披露"
        if source == "Eurostat" and sid in _EUROSTAT and _EUROSTAT[sid] in flags:
            return "europe_public", "月度数据待下一期披露"
        if (
            sid in {"cn_consumer_confidence", "cn_consumer_expectations"}
            and source == "Eastmoney / NBS / PBOC / CSDC"
            and "monthly_observation_label_not_release_date" in flags
        ):
            return "RPT_ECONOMY_FAITH_INDEX", "月度数据待下一期披露"
        if (
            (sid == "wgc_reported_monthly_net" or sid.startswith("wgc_purchases_"))
            and str(source).startswith("World Gold Council · monthly")
            and "not_estimated_unreported_purchases" in flags
        ):
            return "wgc_purchases", "月度购金待披露"
    if (
        sid == "us_continued_claims"
        and source == "fred"
        and row.get("sourceSeriesId") == "CCSA"
        and row.get("frequency") == "weekly"
        and day.weekday() == 5
        and age <= 14
    ):
        return "CCSA", "续领失业金人数仍在周度披露窗口内"
    if (
        sid == "bis_offshore_usd_credit"
        and source == "Bank for International Settlements"
        and row.get("sourceSeriesId") == "Q.USD.3P.N.A.I.B.USD"
        and row.get("frequency") == "quarterly"
        and "quarter_end_observation_not_release_date" in flags
        and age <= 200
    ):
        return "bis_usd_credit", "美元信贷仍在 BIS 季度披露窗口内"
    if (
        sid in _GOLD_STOCKS
        and source == "CME Group"
        and row.get("frequency") == "daily_business_day"
    ):
        report = row.get("asOf")
        next_weekday = day + timedelta(days=1)
        while next_weekday.weekday() >= 5:
            next_weekday += timedelta(days=1)
        if (
            report == ev.get("expectedDate") == next_weekday.isoformat()
            and f"report_date:{report}" in flags
            and next_weekday <= today
        ):
            return "comex_gold", f"CME 已发布 {report} 报告，库存按业务日记录"
    return None


def classify_disclosure(item, row, receipts, now):
    ev = item["evidence"]
    if (
        item["status"] == "warning"
        and ev.get("reason") == "past_due"
        and row.get("methodologyVersion") == "global_m2_five_region_monthly_fx_v1"
        and receipts.get(("global-m2", "refresh-global-m2"), False) is None
        and not ev.get("valueConflict")
        and not ev.get("dateConflict")
    ):
        ev.update(upstreamFailed=True, collector="refresh-global-m2")
        item["message"] = f"全球 M2 最新采集失败，保留共同月份 {str(ev['sourceDate'])[:7]}"
        return
    if (
        item["status"] != "warning"
        or ev.get("reason") not in {"past_due", "source_value_missing"}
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
        or {
            "upstream_refresh_failed",
            "upstream_not_ready",
            "stale_latest_observation",
            "upstream_empty_table",
        }.intersection(row.get("qualityFlags") or [])
    ):
        return
    try:
        day = date.fromisoformat(ev.get("sourceDate"))
    except (TypeError, ValueError):
        return
    if ev.get("reason") == "past_due" and row.get("seriesId") in _SESSION_SOURCES:
        _daily_disclosure(item, row, receipts, now, day)
        return
    if row.get("isStale") or "upstream_missing_latest_session" in (row.get("qualityFlags") or []):
        return
    rule = _publication(row, ev, now.astimezone(UTC).date(), day)
    if not rule:
        return
    job, explanation = rule
    if job == "RPT_ECONOMY_FAITH_INDEX":
        if not receipts.get(("china-macro-refresh", job)):
            return
        stamp = row.get("retrievedAt")
    else:
        stamp = receipts.get(("research-refresh", job))
    if not _recent(stamp, now):
        return
    if ev["reason"] != "source_value_missing":
        ev["reason"] = "publication_lag"
        item["message"] = f"{explanation}，最新有效观测为 {ev['sourceDate']}"
    ev.update(sourceCheckedAt=stamp, disclosureJob=job)
    ev.pop("daysPastExpected", None)
    ev.pop("expectedDate", None)
    item["status"] = "info"
