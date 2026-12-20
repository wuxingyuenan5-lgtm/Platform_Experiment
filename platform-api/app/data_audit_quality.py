"""Presentation and evidence rules. Never change an alert's severity or its lifecycle."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CORE_MACRO = {
    "us_cpi_yoy",
    "us_core_cpi_yoy",
    "us_nonfarm_change",
    "us_real_gdp_yoy",
    "us_ism_manufacturing_pmi",
    "us_ism_services_pmi",
    "cn_cpi_yoy",
    "cn_core_cpi_yoy",
    "cn_gdp_ytd_yoy",
    "cn_nonmanufacturing_pmi",
    "cn_manufacturing_pmi",
    "cn_tsf_flow",
    "cn_tsf_stock_yoy",
}
ARCHIVE_REASONS = {
    "source_discontinued",
    "closed_cycle",
    "archived_contract",
    "historical_archive",
    "fixed_rate_series_ended",
}


def group_choice_quota(checks, now):
    """Show the scope of one quota incident, keeping each individual warning."""
    producers = {c["key"]: c for c in checks if c["key"].startswith("research.producer.")}
    key = "research.producer.choice-edb-refresh"
    state = producers.get(key, {})
    ev = state.get("evidence", {})
    if state.get("status") != "warning" or ev.get("errorCode") != "10001029":
        return
    try:
        beijing = now.astimezone(UTC) + timedelta(hours=8)
        stopped = datetime.fromisoformat(ev["quotaStopDay"]).date()
        reset = ev.get("quotaResetDate")
        expected = stopped + timedelta(days=7 - stopped.weekday() if reset else 1)
        checked = datetime.fromisoformat(ev["checkedAt"])
        if (reset and reset != expected.isoformat()) or not (
            stopped <= beijing.date() < expected and checked <= now
            and (checked.astimezone(UTC) + timedelta(hours=8)).date() == stopped
        ):
            return
    except (ValueError, TypeError, KeyError):
        return
    jobs = set()
    affected = [state]
    for name, producer in producers.items():
        if name == key or producer["status"] != "warning":
            continue
        failed = producer["evidence"].get("failedSources") or []
        limited = {
            row.get("source")
            for row in failed
            if "Choice EDB 10001029" in str(row.get("error", ""))
        }
        jobs.update(limited)
        if limited and len(limited) == len(failed):
            affected.append(producer)
    for item in checks:
        info = item["evidence"]
        if (
            not item["key"].startswith("artifact.macro.")
            or item["status"] != "warning"
            or not info.get("upstreamFailed")
            or info.get("valueConflict")
            or info.get("dateConflict")
        ):
            continue
        job = info.get("collectionJob")
        if info.get("collector") == "refresh-china-macro":
            job = "choice_macro"
        if (
            job in jobs
            and job in {"choice_macro", "article_choice", "us_ism_pmi"}
            and info.get("source") in {"Choice EDB", "ISM / Jin10 / Choice EDB"}
        ):
            affected.append(item)
    for item in affected:
        item["evidence"].update(
            sourceLimit="10001029",
            issueKey="choice.edb.limit." + ev["quotaStopDay"],
            issueName="Choice EDB · 数据额度受限",
            quotaStopDay=ev["quotaStopDay"],
        )
        item["message"] = f"Choice EDB 额度受限，受影响批次预计北京时间 {expected} 恢复尝试"
        if day := item["evidence"].get("sourceDate"):
            item["message"] += f"，保留原观测 {day}"


def data_priority(item):
    key, ev = item["key"], item["evidence"]
    if item["group"] in {"账户与会计", "策略与会计", "策略行情", "执行数据库", "平台数据库"}:
        return "P0"
    if key.startswith(("account.", "runtime.", "source.", "projection.", "database.")):
        return "P0"
    if (
        item["group"] in {"历史归档", "历史核对"}
        or key == "a_share.archive"
        or ev.get("collectionTask") == "历史或参考数据"
        or ev.get("reason") in ARCHIVE_REASONS
        or ev.get("importer")
        or ev.get("frequency")
        in {
            "disclosure_event",
            "disclosure_balance",
            "collected_disclosure_snapshot",
            "reported_snapshot",
            "historical_archive",
        }
    ):
        return "P2"
    return "P1"


def triage(item, priority):
    """Only classify open problems. Absence is never proof of recovery."""
    status, key, ev = item["status"], item["key"], item["evidence"]
    if status not in {"warning", "error"}:
        return None
    if status == "error":
        return "impact"
    if ev.get("reason") in ARCHIVE_REASONS and priority != "P0":
        return "archive"
    if ev.get("reviewPending"):
        return "action"
    if (
        ev.get("valueConflict")
        or (
            ev.get("reason") == "past_due"
            and ev.get("frequency") in {"daily_business_day", "exchange_trading_day"}
        )
        or ev.get("dateConflict")
        or ev.get("missingByFund")
        or ev.get("missingMarkets")
        or ev.get("missingPrices")
        or ev.get("unresolvedDifferences")
        or ev.get("missingRegisteredCodes")
    ):
        return "impact"
    if key.startswith("etf.broad.member."):
        if ev.get("reason") == "daily_minute_turnover_mismatch":
            return "impact"
        if (
            ev.get("sourceError")
            and ev.get("flowReady")
            and ev.get("turnoverReady")
            and ev.get("sourceDate")
            and ev["sourceDate"] == ev.get("auditExpectedDate")
            and ev["sourceDate"] == ev.get("expectedDate")
        ):
            return "watch"
        return "impact"
    if (
        ev.get("reason") == "no_new_quote"
        or ev.get("retainedComplete")
        or ev.get("complete") is False
        and key.startswith("fields.")
    ):
        return "watch"
    return "action"


def compare_boards(peers):
    """Compare the latest observations of the same instrument in separate dashboards."""
    if len(peers) < 2:
        return
    for domain, item, row in peers:
        for other_domain, _, other in peers:
            if domain == other_domain:
                continue
            date = row.get("observationDate")
            if not date or not other.get("observationDate"):
                continue
            ev = item["evidence"]
            if date != other["observationDate"]:
                ev["dateConflict"] = True
                ev["observationByBoard"] = {d: r.get("observationDate") for d, _, r in peers}
                message = "同一来源指标在不同看板的最新观测日期不一致"
            else:
                value, reference = row.get("latestValue"), other.get("latestValue")
                if value is None or reference is None:
                    continue
                units = (row.get("unit"), other.get("unit"))
                equivalent = units[0] == units[1] or (
                    row.get("seriesId") == "usdcnh" and set(units) == {"fx_rate", "cny_per_unit"}
                )
                try:
                    if equivalent and Decimal(str(value)) == Decimal(str(reference)):
                        continue
                except InvalidOperation:
                    pass
                ev.setdefault("valueConflict", {})[other_domain] = {
                    "date": date,
                    "value": str(value),
                    "reference": str(reference),
                    "units": list(units),
                }
                message = "同一来源指标在不同看板的同日数值或单位不一致"
            if item["status"] != "error":
                item.update(status="warning", message=message)


def archive_differences(rows):
    """Partition conflicts for review without editing either immutable payload."""
    aligned = 0
    examples = []
    for row in rows:
        try:
            old = json.loads(row["existing_payload_json"])
            new = json.loads(row["incoming_payload_json"])
            if row["table_name"] == "price":
                a, b = Decimal(str(old["close"])), Decimal(str(new["close"]))
                if (
                    a.is_finite()
                    and b.is_finite()
                    and a > 0
                    and b > 0
                    and a.as_tuple().exponent == -3
                    and b.as_tuple().exponent in {-1, -2}
                    and a.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == b
                    and old.get("quality_status") == new.get("quality_status")
                    and old.get("definition_version") == new.get("definition_version")
                    and old.get("source_name") == new.get("source_name")
                ):
                    aligned += 1
                    continue
                fields = ("close",)
            else:
                fields = ("limit_down", "limit_up", "up", "down", "flat", "amount_yuan")
            differences = {k: [old.get(k), new.get(k)] for k in fields if old.get(k) != new.get(k)}
        except (ValueError, TypeError, AttributeError, InvalidOperation, KeyError):
            differences = {}
        if len(examples) < 12:
            examples.append({"key": row["natural_key"], "values": differences})
    return aligned, examples
