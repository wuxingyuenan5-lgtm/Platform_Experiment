"""Persisted, read-only data checks. Never refresh sources or alter business facts."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import sqlite3
import time
import zlib
from calendar import monthrange
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app import monitor_health, runtime_transport
from app.auth import require_permission
from app.config import get_settings
from app.data_audit_calendar import cached_sessions, calendar_snapshot, refresh_calendar
from app.data_audit_disclosure import classify_disclosure, recent_receipts
from app.data_audit_fred import classify_fred, fred_receipt
from app.data_audit_m2 import classify_m2, m2_receipt
from app.data_audit_mt5 import classify_mt5_daily, classify_mt5_session, retained_mt5_query
from app.data_audit_quality import (
    archive_differences,
    compare_boards,
    data_priority,
    group_choice_quota,
    triage,
)
from app.data_audit_retired import information_resolution, notice_kind, retirement
from app.database_connection import connection, database_path, read_only_connection
from app.production_monitoring import SCHEMA_SQL as ALERT_SCHEMA
from app.research_publication_calendar import expected_publication_date


def encode_report(report):
    data = json.dumps(report, ensure_ascii=False).encode("utf-8")
    return "zlib:" + base64.b64encode(zlib.compress(data, level=6)).decode("ascii")


def decode_report(value):
    if value.startswith("zlib:"):
        value = zlib.decompress(base64.b64decode(value[5:])).decode("utf-8")
    return json.loads(value)


INTERVAL = 300
LOG = logging.getLogger(__name__)
# Explicit inventory: new tables are visible as unclassified, never silently covered.
EVENT_TABLES = set(
    """execution_batches legal_entities funds portfolios books
strategy_definitions strategy_versions strategy_instances venues accounts credential_references
strategy_account_bindings instruments instrument_mappings contract_specifications trade_commands
external_order_references pnl_attribution_items strategy_nav_snapshots strategy_runs risk_decisions
audit_events orders execution_batch_legs fills positions economic_events market_spread_snapshots
pnl_results schema_migrations cross_spread_exit_plans users user_sessions password_reset_tickets
member_fund_holdings fund_nav_snapshots user_research_watchlists user_research_market_layouts
user_workspace_documents
trading_kill_switches
kill_switch_commands execution_risk_policies execution_risk_policy_commands execution_batch_risk
execution_risk_actions venue_reconciliation_runs reconciliation_differences live_trading_sessions
live_trading_session_claims financial_facts formal_positions formal_pnl_results
formal_strategy_nav_snapshots execution_resource_claims execution_balance_reservations
internal_capital_transfers funding_spot_release_commands funding_perpetual_attempts
funding_exit_plans
order_execution_intents account_sync_status account_risk_snapshots research_a_share_refresh_runs
research_a_share_dataset_snapshots research_a_share_history research_a_share_pool_config
research_a_share_market_archive research_a_share_price_history research_a_share_archive_conflicts
account_venue_snapshots venue_account_events balance_snapshots operational_alerts
operational_alert_scan_runs controlled_operation_runs production_backup_records
production_restore_drills account_capital_movements account_capital_coverage account_capital_sync
account_valuation_rates runtime_order_terminals cross_spread_open_triggers account_read_jobs
research_strategy_parts research_strategy_capture research_strategy_experiments
research_strategy_drafts strategy_management_projection research_strategy_projection
management_history_source management_history_changes
research_strategy_projection_cursor research_strategy_candle_cursor research_strategy_price_capture
funding_basis_projection_cursor data_audit_runs data_audit_calendar
 data_audit_history_changes data_audit_history_cursor data_audit_history_findings""".split()
)
SNAPSHOTS = {
    "stock_pool",
    "market_detail",
    "breadth",
    "shenwan",
    "emotion",
    "stocks",
    "crowding",
    "memberships",
}
# Hours are fetch deadlines, not source publication dates (ETF may close on holidays).
HISTORY = {
    "market": 96,
    "hot_stock": 96,
    "index": 96,
    "stock": 96,
    "market_price": 96,
    "crypto_etf_flow": 36,
    "crypto_eth_etf_flow": 36,
    "macro_fedwatch": 2,
    "crypto_iv_snapshot": 36,
    "crypto_iv_term": 36,
    "cumulative_volatility": 2,
}
LEGACY = {"hot_stocks", "shenwan_history"}
ARCHIVAL_HISTORY = {
    "theme_amount_public",
    "stock_choice_qfq",
    "stock_tencent_qfq_native",
    "stock_tencent_day_native",
}


def iso_now():
    return datetime.now(UTC).isoformat()


def age_seconds(value, now):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return (now - parsed).total_seconds()
    except (TypeError, ValueError):
        return None


class AuditCheck(TypedDict):
    key: str
    name: str
    group: str
    status: str
    message: str
    evidence: dict[str, Any]


def check(key, name, group, status="healthy", message="检查通过", **evidence) -> AuditCheck:
    return {
        "key": key,
        "name": name,
        "group": group,
        "status": status,
        "message": message,
        "evidence": evidence,
    }


def freshness(key, name, group, timestamp, hours, now, **evidence):
    age = age_seconds(timestamp, now)
    status = "error" if age is None or age < -300 or age > hours * 3600 else "healthy"
    message = (
        "缺少有效时间戳"
        if age is None
        else "时间戳超前"
        if age < -300
        else "更新已超时"
        if status == "error"
        else "更新在时限内"
    )
    return check(
        key,
        name,
        group,
        status,
        message,
        lastSuccessAt=timestamp,
        deadlineHours=hours,
        ageSeconds=age,
        **evidence,
    )


def valid_number(value, *, positive=False, maximum=None, signed=False):
    if isinstance(value, bool):
        return False
    try:
        number = float(value)
        return (
            math.isfinite(number)
            and (number > 0 if positive else signed or number >= 0)
            and (maximum is None or number <= maximum)
        )
    except (ValueError, TypeError, OverflowError):
        return False


def history_row_valid(dataset, entity, payload):
    if dataset == "market_price":
        source, symbol = payload.get("source"), payload.get("symbol")
        if not source or not symbol or entity != f"{source}:{symbol}":
            return False
        # USD spot prices must be positive. Futures and rate series can be signed.
        spot = source == "Yahoo Finance" and str(symbol).endswith("-USD")
        return valid_number(payload.get("close"), positive=spot, signed=not spot)
    if dataset == "stock_choice_qfq":
        return (
            payload.get("symbol") == entity
            and payload.get("adjustment") == "forward"
            and valid_number(payload.get("close"), signed=True)
        )
    if dataset in {"stock_tencent_qfq_native", "stock_tencent_day_native"}:
        adjusted = dataset == "stock_tencent_qfq_native"
        return (
            entity == f"{payload.get('symbol')}:{payload.get('adjustmentAsOf')}"
            and payload.get("sourceField") == ("qfqday" if adjusted else "day")
            and valid_number(payload.get("close"), signed=adjusted, positive=not adjusted)
        )
    if dataset == "hot_stocks":
        return (
            payload.get("stock_code") == entity
            and valid_number(payload.get("close"), positive=True)
            and valid_number(payload.get("amount_100m"))
        )
    if dataset == "shenwan_history":
        return payload.get("指数代码") == entity and valid_number(
            payload.get("收盘指数"), positive=True
        )
    if dataset in {"crypto_etf_flow", "crypto_eth_etf_flow"}:
        if entity == "__meta__":
            coin = "BTC" if dataset == "crypto_etf_flow" else "ETH"
            return (
                payload.get("unit") == "US$m"
                and payload.get("coinUnit", coin) == coin
                and isinstance(payload.get("tickers"), list)
                and bool(payload["tickers"])
            )
        # Individual rows can predate a fund's listing. Blank values are not zero flows.
        if "flow" not in payload:
            return False
        if payload["flow"] is None:
            return entity != "Total" and payload.get("coinFlow") is None
        return valid_number(payload["flow"], signed=True) and (
            payload.get("coinFlow") is None or valid_number(payload["coinFlow"], signed=True)
        )
    if dataset in {"crypto_iv_snapshot", "crypto_iv_term"}:
        if entity == "__meta__":
            return valid_number(payload.get("index"), positive=True) and (
                payload.get("dvol") is None or valid_number(payload["dvol"])
            )
        return (
            valid_number(payload.get("iv"), positive=True)
            and valid_number(payload.get("daysToExpiry"))
            and (payload.get("strike") is None or valid_number(payload["strike"], positive=True))
        )
    if dataset == "theme_amount_public":
        return valid_number(payload.get("amountYuan"))
    if dataset == "theme_amount":
        return valid_number(payload.get("amountYuan")) and (
            entity != "__market__" or valid_number(payload.get("count"), positive=True)
        )
    if dataset == "cumulative_volatility":
        try:
            return (
                payload["asset"] in {"btc", "gold"}
                and payload["session"] in {"asia", "europe", "americas"}
                and payload["interval"] in {"15m", "1h", "4h"}
                and entity == f"{payload['asset']}:{payload['session']}:{payload['interval']}"
                and datetime.fromisoformat(payload["timestamp"]).tzinfo is not None
                and valid_number(payload.get("value"), signed=True)
                and all(
                    payload.get(k) is None or valid_number(payload[k], positive=True)
                    for k in ("price", "priceBaseline")
                )
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
    if entity.startswith("__"):
        return True  # Explicit empty-day / metadata records are not measurements.
    if dataset == "market":
        return valid_number(payload.get("totalAmountYuan"), positive=True) and all(
            valid_number(payload.get(field)) for field in ["up", "down", "flat"]
        )
    if dataset == "macro_fedwatch":
        values = list((payload.get("probabilities") or {}).values())
        return (
            bool(values)
            and all(valid_number(v, maximum=100) for v in values)
            and abs(sum(float(v) for v in values) - 100) <= 0.2
        )
    if dataset == "hot_stock":
        return (
            valid_number(payload.get("turnoverYuan"), positive=True)
            and float(payload["turnoverYuan"]) > 1e10
        )
    if dataset in {"stock", "index"}:
        return valid_number(payload.get("close"), positive=True)
    return True


def crowding_checks(payload, market_dates):
    result = []
    for field, title in [("history", "四行业拥挤度"), ("innovationHistory", "创新药")]:
        rows = payload.get(field) or []
        bad, dates = [], set()
        for row in rows:
            day = row.get("date")
            dates.add(day)
            values = list((row.get("targets") or {}).values()) if field == "history" else [row]
            codes = {v.get("code") for v in values}
            invalid = field == "history" and codes != {"801102", "801101", "801083", "801081"}
            invalid |= any(
                not valid_number(v.get("amount100m"), positive=True)
                or not valid_number(v.get("amountShareOfA"), maximum=1)
                or not valid_number(v.get("turnoverPct"))
                for v in values
            )
            if invalid:
                bad.append(day)
        missing = sorted(market_dates - dates)
        result.append(
            check(
                "crowding." + field,
                title,
                "A股研究",
                "error" if bad or missing or not rows else "healthy",
                f"无效指标 {len(bad)} 日；跨表缺日 {len(missing)} 日",
                invalidDates=bad[:30],
                missingDates=missing[:30],
                checkedDays=len(rows),
                rule="成交额>0，占比0–1，换手率非负且不得缺失；四行业代码齐全",
            )
        )
    return result


def a_share_archive_check(db: sqlite3.Connection, *, since=None) -> AuditCheck:
    """Validate the owned archive without applying snapshot freshness rules."""
    recent = " WHERE trade_date>=?" if since else ""
    args = (since,) if since else ()
    market_rows = db.execute(
        """SELECT universe_key,COUNT(*) AS rows,MIN(trade_date) AS earliest,
        MAX(trade_date) AS latest,
        SUM(CASE WHEN quality_status NOT IN ('ready','stale') THEN 1 ELSE 0 END) AS invalid
        FROM research_a_share_market_archive"""
        + recent
        + " GROUP BY universe_key",
        args,
    ).fetchall()
    price_rows = db.execute(
        """SELECT instrument_code,COUNT(*) AS rows,MIN(trade_date) AS earliest,
        MAX(trade_date) AS latest,
        SUM(CASE WHEN close IS NULL OR CAST(close AS REAL) <= 0 THEN 1 ELSE 0 END) AS missing,
        SUM(CASE WHEN quality_status NOT IN ('ready','stale') THEN 1 ELSE 0 END) AS invalid
        FROM research_a_share_price_history"""
        + recent
        + " GROUP BY instrument_code",
        args,
    ).fetchall()
    conflict_count = db.execute(
        "SELECT COUNT(*) AS n FROM research_a_share_archive_conflicts "
        "WHERE reason NOT IN ('premature_close_corrected', 'market_pool_verified')"
        + (" AND observed_at>=?" if since else ""),
        args,
    ).fetchone()["n"]
    rounded, conflicts = (
        archive_differences(
            db.execute(
                "SELECT table_name,natural_key,existing_payload_json,incoming_payload_json "
                "FROM research_a_share_archive_conflicts WHERE reason='natural_key_conflict'"
                + (" AND observed_at>=?" if since else "")
                + " ORDER BY observed_at DESC LIMIT 100",
                args,
            )
        )
        if conflict_count
        else (0, [])
    )
    corrected_count = db.execute(
        "SELECT COUNT(*) AS n FROM research_a_share_archive_conflicts "
        "WHERE reason IN ('premature_close_corrected', 'market_pool_verified')"
        + (" AND observed_at>=?" if since else ""),
        args,
    ).fetchone()["n"]
    markets = {row["universe_key"]: dict(row) for row in market_rows}
    prices = {row["instrument_code"]: dict(row) for row in price_rows}
    required_markets = {"all_a", "sh_sz_a"}
    required_prices = {"000300.SH", "801102.SWI", "BK0448", "BK1106"}
    missing_markets = sorted(required_markets - set(markets))
    missing_prices = sorted(required_prices - set(prices))
    invalid_rows = sum(int(row["invalid"] or 0) for row in market_rows) + sum(
        int(row["invalid"] or 0) for row in price_rows
    )
    missing_closes = sum(int(row["missing"] or 0) for row in price_rows)
    status = (
        "error"
        if invalid_rows or missing_closes
        else "warning"
        if missing_markets or missing_prices or conflict_count
        else "healthy"
    )
    message = (
        "归档包含无效质量状态或价格"
        if status == "error"
        else "归档品种不完整"
        if missing_markets or missing_prices
        else f"按两位小数比较一致 {rounded} 条，仍需核对 {conflict_count - rounded} 条"
        if status == "warning"
        else "A股来源归档完整且无待核对冲突"
    )
    if (
        status == "warning"
        and not missing_markets
        and not missing_prices
        and conflict_count == len(conflicts) == 1
        and conflicts[0]["key"].startswith("all_a:")
        and len(conflicts[0]["values"]) == 1
    ):
        field, (stored, incoming) = next(iter(conflicts[0]["values"].items()))
        label = {"limit_down": "跌停数", "limit_up": "涨停数"}.get(field)
        if label and type(stored) is int and type(incoming) is int:
            day = conflicts[0]["key"].split(":", 1)[1]
            message = f"{day} 全 A {label}冲突，归档 {stored} 家，后一次采集 {incoming} 家，待核实"
    return check(
        "a_share.archive",
        "A股来源归档",
        "A股研究",
        status,
        message,
        markets=markets,
        prices=prices,
        missingMarkets=missing_markets,
        missingPrices=missing_prices,
        invalidRows=invalid_rows,
        missingCloses=missing_closes,
        conflicts=conflict_count,
        consistentAfterRounding=rounded,
        unresolvedDifferences=conflict_count - rounded,
        conflictExamples=conflicts,
        correctedConflicts=corrected_count,
        scope="recent_window" if since else "all_stored_archive",
        windowStart=since,
        rule="历史归档按独立品种保留来源、NULL与冲突，不套用短周期快照时效",
    )


def history_inventory(db):
    """Seek dataset boundaries; never count the full intraday archive online."""
    result = {}
    previous = None
    while True:
        row = db.execute(
            "SELECT dataset FROM research_a_share_history "
            + ("WHERE dataset>? " if previous is not None else "")
            + "ORDER BY dataset LIMIT 1",
            (previous,) if previous is not None else (),
        ).fetchone()
        if row is None:
            return result
        name = row[0]
        first = db.execute(
            "SELECT observed_at FROM research_a_share_history WHERE dataset=? "
            "ORDER BY observed_at LIMIT 1",
            (name,),
        ).fetchone()
        last = db.execute(
            "SELECT observed_at,fetched_at FROM research_a_share_history WHERE dataset=? "
            "ORDER BY observed_at DESC,fetched_at DESC LIMIT 1",
            (name,),
        ).fetchone()
        result[name] = dict(dataset=name, start=first[0], end=last[0], fetched=last[1])
        previous = name


def _recent_field_checks():
    """Read small keyset pages so reports cannot hold a live archive read lock."""
    with read_only_connection(timeout=0.075) as db:
        for dataset in ("market", "macro_fedwatch", "hot_stock", "stock", "index"):
            limit = 1000
            checked = 0
            invalid = 0
            examples = []
            cut = None
            complete = True
            deadline = time.monotonic() + 0.45
            db.set_progress_handler(lambda stop=deadline: int(time.monotonic() > stop), 1000)
            while checked < limit:
                count = min(32, limit - checked)
                try:
                    rows = db.execute(
                        "SELECT observed_at,entity_code,payload_json "
                        "FROM research_a_share_history WHERE dataset=? "
                        + ("AND (observed_at,entity_code)<(?,?) " if cut else "")
                        + "ORDER BY observed_at DESC,entity_code DESC LIMIT ?",
                        (dataset, *cut, count) if cut else (dataset, count),
                    ).fetchall()
                except sqlite3.OperationalError as exc:
                    if (getattr(exc, "sqlite_errorcode", 0) & 255) not in (
                        sqlite3.SQLITE_BUSY,
                        sqlite3.SQLITE_LOCKED,
                        sqlite3.SQLITE_INTERRUPT,
                    ):
                        raise
                    complete = False
                    break
                for observed, entity, payload in rows:
                    try:
                        valid = history_row_valid(dataset, entity, json.loads(payload))
                    except (ValueError, TypeError, AttributeError):
                        valid = False
                    if not valid:
                        invalid += 1
                        if len(examples) < 20:
                            examples.append({"date": observed, "entity": entity})
                checked += len(rows)
                if len(rows) < count or checked == limit:
                    break
                if time.monotonic() > deadline:
                    complete = False
                    break
                cut = tuple(rows[-1])[:2]
                time.sleep(0.003)
            yield check(
                "fields." + dataset,
                dataset + " 必需指标与范围",
                "数据有效性",
                "error" if invalid else "healthy" if complete and checked else "warning",
                f"检查最近 {checked} 条；无效 {invalid} 条"
                + ("" if complete else "；繁忙时本轮采样未完成"),
                samples=examples,
                limit=limit,
                checked=checked,
                complete=complete,
            )


def _affected_market_row(row, retrieved):
    details = {
        k: row.get(k) for k in ("id", "name", "symbol", "status", "observationDate", "qualityFlags")
    }
    flags = details["qualityFlags"] or []
    day = details["observationDate"] or "未知日期"
    label = details["name"]
    if not label or label == details["id"]:
        label = details["symbol"] or details["id"]
    explanation = f"截至 {day}"
    if "native_futures_daily_close_missing" in flags:
        explanation = f"{day} 仅有盘中报价，缺少原生日收盘"
    elif "latest_utc_daily_close_missing" in flags:
        explanation = "缺少最近完整 UTC 日收盘"
        try:
            stamp = datetime.fromisoformat(retrieved)
            if stamp.tzinfo is not None:
                missing = stamp.astimezone(UTC).date() - timedelta(days=1)
                details["missingCloseDate"] = missing.isoformat()
                explanation = f"缺少 {missing} 的 UTC 日收盘"
        except (TypeError, ValueError, OverflowError):
            pass
    elif row.get("priceKind") == "intraday" and "official_history_closes" in flags:
        history = row.get("history") or []
        if isinstance(history, list) and history and isinstance(history[-1], dict):
            closed = history[-1].get("date")
            if isinstance(closed, str) and isinstance(day, str) and closed and closed < day:
                details["lastCloseDate"] = closed
                explanation = f"报价截至 {day}，正式收盘截至 {closed}"
    return details, f"{label} {explanation}"


def inspect_database(now):
    checks = []
    with read_only_connection() as db:
        # Bound database work; a timeout is unverified, not success. No long writer lock.
        deadline = time.monotonic() + 2
        db.execute("PRAGMA busy_timeout=250")
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
        tables = [
            r[0]
            for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        unknown = sorted(set(tables) - EVENT_TABLES)
        checks.append(
            check(
                "database.inventory",
                "全库表登记",
                "平台数据库",
                "warning" if unknown else "healthy",
                "有未登记的数据表" if unknown else "所有现有数据表已登记",
                tableCount=len(tables),
                tables=tables,
                unclassified=unknown,
                scope="全表结构/外键；事件驱动表不设置每日新增要求",
            )
        )
        window_start = (now - timedelta(days=90)).date().isoformat()
        checks.append(a_share_archive_check(db, since=window_start))
        snapshots = {
            r["dataset"]: dict(r)
            for r in db.execute("SELECT * FROM research_a_share_dataset_snapshots")
        }
        local = now.astimezone(ZoneInfo("Asia/Shanghai"))
        latest_run = db.execute(
            "SELECT started_at,status FROM research_a_share_refresh_runs "
            "WHERE run_id GLOB 'a-share-*' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        calendar = calendar_snapshot(db, local.date().isoformat())
        china_sessions = [date.fromisoformat(day) for day in calendar["days"]] if calendar else []
        is_trading_day = (
            local.date().isoformat() in calendar["days"] if calendar is not None else None
        )
        due = is_trading_day is True and local.hour >= 16
        attempted_today = bool(
            latest_run
            and datetime.fromisoformat(latest_run["started_at"])
            .astimezone(ZoneInfo("Asia/Shanghai"))
            .date()
            == local.date()
        )
        checks.append(
            check(
                "worker.a_share",
                "A股日度生产执行",
                "后台任务",
                "error"
                if due and (not attempted_today or latest_run["status"] == "error")
                else "warning"
                if (due and latest_run["status"] != "ready")
                or (local.hour >= 16 and is_trading_day is None)
                else "healthy",
                "交易日今日后台未留下执行记录"
                if due and not attempted_today
                else "今日后台执行失败"
                if due and latest_run["status"] == "error"
                else "今日后台尚未取得完整收盘数据"
                if due and latest_run["status"] != "ready"
                else "已过检查时点，但交易日历不可用，无法判断是否应执行"
                if local.hour >= 16 and is_trading_day is None
                else "今日为非交易日，无需日度行情生产"
                if is_trading_day is False
                else "未到时限或已有执行记录",
                lastAttempt=latest_run["started_at"] if latest_run else None,
                lastStatus=latest_run["status"] if latest_run else None,
                tradingDay=is_trading_day,
                rule="仅按平台缓存的独立交易日历判断；交易日16点后应有执行记录",
            )
        )
        for name in sorted(SNAPSHOTS | set(snapshots)):
            # Market snapshots have their own freshness and partial-data rules below.
            if name.startswith("market_detail_"):
                continue
            row = snapshots.get(name)
            if not row:
                checks.append(check("snapshot." + name, name, "A股研究", "error", "应有快照未落库"))
                continue
            item = observation_freshness(
                "snapshot." + name,
                {
                    "seriesId": name,
                    "status": row["status"],
                    "frequency": "exchange_trading_day",
                    "timezone": "Asia/Shanghai",
                    "observationDate": row["observed_at"],
                    "retrievedAt": row["fetched_at"],
                },
                now,
                china_sessions,
                "A股研究",
            )
            item["evidence"]["sourceStatus"] = row["status"]
            if row["status"] != "ready":
                evidence = item["evidence"]
                evidence.pop("lastSuccessAt", None)
                evidence["lastAttemptAt"] = row["fetched_at"]
                item.update(
                    status="error",
                    message="最近生产尝试的结果不完整：" + row["status"],
                    evidence=evidence,
                )
            checks.append(item)
        for market_id in ("us", "global", "gold", "crypto"):
            name = "market_detail_" + market_id
            row = snapshots.get(name)
            if not row:
                checks.append(
                    check("snapshot." + name, name, "市场明细", "error", "市场快照未落库")
                )
                continue
            try:
                payload = json.loads(row["payload_json"] or "{}")
                if not isinstance(payload, dict):
                    raise ValueError("invalid snapshot")
            except ValueError:
                checks.append(check("snapshot." + name, name, "市场明细", "error", "快照格式无效"))
                continue
            item = freshness(
                "snapshot." + name,
                name,
                "市场明细",
                payload.get("retrievedAt"),
                1,
                now,
                sourceDate=payload.get("asOf"),
                sourceStatus=payload.get("status"),
            )
            if payload.get("status") != "ready":
                affected = [
                    _affected_market_row(r, payload.get("retrievedAt"))
                    for r in (payload.get("rows") or [])
                    if isinstance(r, dict) and r.get("status") != "ready"
                ]
                from app.research_provider_market_detail import MARKET_SYMBOLS, US_RETIRED_SYMBOLS

                present = {r.get("id") for r in (payload.get("rows") or []) if isinstance(r, dict)}
                for row_id, code in MARKET_SYMBOLS.get(market_id, {}).items():
                    if (
                        row_id in present
                        or row_id.endswith("-source")
                        or (market_id == "us" and code in US_RETIRED_SYMBOLS)
                    ):
                        continue
                    symbol = code.replace("%5E", "^")
                    label = "彭博商品指数 BCOM" if row_id == "gold-bcom-row" else symbol
                    missing = dict(id=row_id, name=label, symbol=symbol, status="no_data")
                    affected.append((missing, f"{label} 未取得行情"))
                details = [message for _, message in affected[:3]]
                item["evidence"]["affectedRows"] = [evidence for evidence, _ in affected]
                item.update(
                    status="warning"
                    if payload.get("status") == "partial" and item["status"] == "healthy"
                    else "error",
                    message="市场数据不完整：" + ("、".join(details) or str(payload.get("status"))),
                )
            elif item["status"] == "healthy":
                observation = observation_freshness(
                    "snapshot." + name,
                    {
                        "seriesId": name,
                        "status": "ready",
                        "timezone": "UTC" if market_id == "crypto" else "America/New_York",
                        "frequency": "daily" if market_id == "crypto" else "exchange_trading_day",
                        "observationDate": payload.get("asOf"),
                        "retrievedAt": payload.get("retrievedAt"),
                    },
                    now,
                    [],
                    "市场明细",
                )
                item["evidence"].update(observation["evidence"])
                if observation["status"] != "healthy":
                    item.update(status=observation["status"], message=observation["message"])
            checks.append(item)
        groups = history_inventory(db)
        for name in sorted(set(HISTORY) | set(groups)):
            row = groups.get(name)
            if name in LEGACY:
                checks.append(
                    check("history." + name, name, "历史归档", "info", "旧版归档，不再要求日更")
                )
            elif name in ARCHIVAL_HISTORY:
                checks.append(
                    check(
                        "history." + name,
                        name,
                        "历史归档",
                        "info",
                        "按原始来源与复权版本归档，不设日更要求",
                        reason="historical_dataset",
                        **(row or {}),
                    )
                )
            elif name == "theme_amount" and row:
                checks.append(
                    observation_freshness(
                        "history.theme_amount",
                        {
                            "seriesId": name,
                            "label": "主题代表股票收盘成交额",
                            "frequency": "exchange_trading_day",
                            "status": "ready",
                            "observationDate": row["end"],
                            "retrievedAt": row["fetched"],
                        },
                        now,
                        china_sessions,
                        "A股研究",
                    )
                )
            elif name not in HISTORY:
                checks.append(
                    check(
                        "history." + name,
                        name,
                        "研究数据",
                        "warning",
                        "新数据集尚未定义更新时限",
                        **(row or {}),
                    )
                )
            elif not row:
                checks.append(check("history." + name, name, "研究数据", "error", "应有历史未落库"))
            else:
                checks.append(
                    freshness(
                        "history." + name,
                        name,
                        "研究数据",
                        row["fetched"],
                        HISTORY[name],
                        now,
                        historyStart=row["start"],
                        sourceDate=row["end"],
                        rows=row.get("rows"),
                    )
                )
        # A cross-table check is useful but cannot replace an independent exchange calendar.
        dates = {
            r[0][:10]
            for r in db.execute(
                "SELECT DISTINCT observed_at FROM research_a_share_history "
                "WHERE dataset='market' AND observed_at>=?",
                (window_start,),
            )
        }
        # Global MAX would hide gold stopping while BTC continues to update.
        for asset in ["btc", "gold"]:
            for interval in ["15m", "1h", "4h"]:
                latest = db.execute(
                    "SELECT observed_at FROM research_a_share_history "
                    "WHERE dataset='cumulative_volatility' "
                    "AND json_extract(payload_json,'$.asset')=? "
                    "AND json_extract(payload_json,'$.interval')=? "
                    "ORDER BY observed_at DESC LIMIT 1",
                    (asset, interval),
                ).fetchone()
                latest = latest[0] if latest is not None else None
                checks.append(
                    freshness(
                        "volatility." + asset + "." + interval,
                        asset.upper() + " 累计波动 · " + interval,
                        "研究数据",
                        latest,
                        {"15m": 2, "1h": 3, "4h": 8}[interval],
                        now,
                    )
                )
        if "crowding" in snapshots:
            checks.extend(
                crowding_checks(json.loads(snapshots["crowding"]["payload_json"] or "{}"), dates)
            )
        checks.append(
            check(
                "calendar.coverage",
                "独立交易日历",
                "完整性边界",
                "healthy" if calendar else "warning",
                "平台独立缓存的新浪交易日历"
                if calendar
                else "日历缺失或覆盖过期，整日完整性未验证",
                source=calendar["source"] if calendar else None,
            )
        )
        if calendar:
            checks.append(
                freshness(
                    "calendar.refresh",
                    "交易日历刷新",
                    "后台任务",
                    calendar["fetchedAt"],
                    8 * 24,
                    now,
                )
            )
            cutoff = local.date() if local.hour >= 16 else local.date() - timedelta(days=1)
            for dataset in ["market", "hot_stock"]:
                actual = {
                    r[0][:10]
                    for r in db.execute(
                        "SELECT DISTINCT observed_at FROM research_a_share_history "
                        "WHERE dataset=? AND observed_at>=?",
                        (dataset, window_start),
                    )
                }
                expected = {
                    d
                    for d in calendar["days"]
                    if max(
                        window_start,
                        (groups.get(dataset) or {}).get("start", cutoff.isoformat())[:10],
                    )
                    <= d
                    <= cutoff.isoformat()
                }
                missing_days = sorted(expected - actual)
                checks.append(
                    check(
                        "calendar.gaps." + dataset,
                        dataset + " 交易日连续性",
                        "A股研究",
                        "error" if missing_days else "healthy",
                        f"缺失 {len(missing_days)} 个交易日",
                        missingDates=missing_days[:50],
                        checkedDays=len(expected),
                        scope="recent_90_days",
                        windowStart=window_start,
                        source=calendar["source"],
                    )
                )
        for row in db.execute(
            "SELECT s.account_id,s.last_success_at,s.error_code,s.last_attempt_at,"
            "a.status AS account_state "
            "FROM account_sync_status s LEFT JOIN accounts a ON a.id=s.account_id"
        ):
            item = freshness(
                "account." + row["account_id"],
                "账户同步 · " + row["account_id"],
                "账户与会计",
                row["last_success_at"],
                0.25,
                now,
                lastAttemptAt=row["last_attempt_at"],
            )
            if row["account_state"] == "paused":
                item.update(
                    status="info",
                    message="账户已暂停同步，保留最近成功快照",
                    evidence={**item["evidence"], "reason": "account_sync_paused"},
                )
            elif row["error_code"]:
                item.update(
                    status="error",
                    message=(
                        "MT5 认证失败，请在对应终端核对账户和登录服务器"
                        if row["error_code"] == "mt5_authorization_failed"
                        else "账户同步失败"
                    ),
                    evidence={**item["evidence"], "errorCode": row["error_code"]},
                )
            checks.append(item)
    checks.extend(_recent_field_checks())
    from app.management_history import prepare_store, store

    prepare_store()
    with store(read_only=True) as projection_db:
        for row in projection_db.execute(
            "SELECT strategy_instance_id,account_id,kind,updated_at,error_code,requested_at "
            "FROM strategy_management_projection"
        ):
            if row["kind"] == "detail" and (age_seconds(row["requested_at"], now) or 0) > 900:
                checks.append(
                    check(
                        "projection." + ".".join(row[:3]),
                        "按需策略详情",
                        "策略与会计",
                        "info",
                        "无近期查看请求，不要求持续刷新",
                    )
                )
                continue
            item = freshness(
                "projection." + ".".join(row[:3]),
                "策略投影 · " + row["kind"],
                "策略与会计",
                row["updated_at"],
                0.25,
                now,
            )
            if row["error_code"]:
                item.update(status="error", message="策略投影失败")
            checks.append(item)
    from app.strategy_research_database import read_only_connection as research_read

    with research_read() as research_db:
        parts = [
            dict(r) for r in research_db.execute("SELECT path,last_at FROM research_strategy_parts")
        ]
    # File checks outside SQLite read transaction. Do not hash terabytes every five minutes.
    from app.strategy_research_repository import root_path

    root = root_path()
    missing = [p["path"] for p in parts if not (root / p["path"]).is_file()]
    checks.append(
        check(
            "archive.manifest",
            "策略 Parquet 归档清单",
            "策略行情",
            "error" if missing else "healthy" if parts else "warning",
            f"{len(parts)} 个登记分片，{len(missing)} 个文件缺失",
            missing=missing[:20],
            scope="文件存在性；内容校验和不在轻量巡检内",
        )
    )
    return checks


OBSERVATION_GRACE_DAYS = {
    "daily": 2,
    "daily_collected_snapshot": 2,
    "daily_last_collected_snapshot": 2,
    "daily_weekly_release": 14,
    "weekly": 10,
    "monthly": 45,
    "quarterly": 120,
}
CHINA_CLOSE_SERIES = {
    "theme_amount",
    "cn_dr001",
    "cn_dr007",
    "cn-industry-strength",
    "cn-industry-valuation",
}


def observation_freshness(key, row, now, china_sessions, group="研究文件库"):
    series_id = row["seriesId"]
    frequency = str(row.get("frequency") or "").lower()
    china_close = series_id in CHINA_CLOSE_SERIES
    margin = series_id.startswith("cn_margin_")
    try:
        local = now.astimezone(
            ZoneInfo("Asia/Shanghai" if china_close or margin else row.get("timezone") or "UTC")
        )
    except (KeyError, ValueError):
        local = now.astimezone(UTC)
    today = local.date()
    source_date = row.get("observationDate")
    expected = None
    grace = OBSERVATION_GRACE_DAYS.get(frequency)
    if frequency in {"daily_business_day", "exchange_trading_day"}:
        cutoff = today - timedelta(days=1)
        if series_id == "gold-options":
            # CME's final metals bulletin is due at 10:00 Chicago time on the
            # following business day. Friday's final is not due on Saturday.
            release = today - timedelta(days=int(local.hour < 10))
            while release.weekday() >= 5:
                release -= timedelta(days=1)
            cutoff = release - timedelta(days=1)
        if china_close and local.hour >= 18:
            cutoff = today
        if series_id in SNAPSHOTS and local.hour >= 18:
            cutoff = today
        if margin and local.hour < 10:
            cutoff -= timedelta(days=1)
        if (china_close or margin or local.tzinfo == ZoneInfo("Asia/Shanghai")) and china_sessions:
            expected = max((day for day in china_sessions if day <= cutoff), default=None)
        if expected is None:
            while cutoff.weekday() >= 5:
                cutoff -= timedelta(days=1)
            expected = cutoff
    elif grace is not None:
        expected = today - timedelta(days=grace)

    expected = expected_publication_date(row, now) or expected
    item = check(
        key,
        row.get("label", series_id),
        group,
        frequency=frequency,
        sourceDate=source_date,
        retrievedAt=row.get("retrievedAt"),
        lastSuccessAt=row.get("retrievedAt")
        if row.get("status") in {"ready", "available"}
        else None,
        expectedDate=expected.isoformat() if expected else None,
    )
    try:
        observed = date.fromisoformat(str(source_date)[:10])
    except ValueError:
        item.update(status="error", message="缺少有效观测日期")
        return item
    if observed > today:
        item.update(status="error", message="观测日期超前")
        return item
    retrieved = row.get("retrievedAt")
    if retrieved and age_seconds(retrieved, now) is not None:
        retrieved_on = (
            datetime.fromisoformat(retrieved.replace("Z", "+00:00")).astimezone(local.tzinfo).date()
        )
        if retrieved_on < observed - timedelta(days=1):
            item.update(status="error", message="采集时间早于观测日期")
            return item
    period_end = observed
    if frequency in {"monthly", "quarterly"}:
        month = observed.month if frequency == "monthly" else (observed.month + 2) // 3 * 3
        period_end = observed.replace(month=month, day=monthrange(observed.year, month)[1])
    if expected and period_end < expected:
        late = (expected - period_end).days
        item["evidence"]["reason"] = "past_due"
        item["evidence"]["daysPastExpected"] = late
        item.update(
            status="error" if late > (grace or 3) else "warning", message="实际观测已落后于发布时限"
        )
    elif (
        row.get("isStale")
        or row.get("status") not in {"ready", "available"}
        or {"upstream_refresh_failed", "upstream_not_ready"}.intersection(
            row.get("qualityFlags") or []
        )
    ):
        item["evidence"]["reason"] = "source_stale"
        item.update(status="warning", message="来源未就绪或声明数据陈旧")
    elif (
        series_id == "gold-options"
        and observed == expected
        and (row.get("snapshot") or {}).get("preliminary")
    ):
        item["evidence"]["reason"] = "preliminary_only"
        item.update(status="warning", message="仅取得 CME 初步公告，等待正式公告")
    elif expected is None:
        item.update(status="info", message="按事件或披露更新，暂无固定发布时限")
    return item


def _paper_release(now, observation):
    """A fresh DCPN3M response can end weeks before the collection date."""
    from app.research_local_data import hedge_board_data_root

    directory = hedge_board_data_root() / "raw/research/us_nonfinancial_cp_3m"
    try:
        raw = max(directory.glob("*.csv"), key=lambda path: path.name, default=None)
        if not raw:
            return None
        stamp = datetime.strptime(raw.stem, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
        if not timedelta() <= now - stamp <= timedelta(hours=30):
            return None
        rows = raw.read_text(encoding="utf-8-sig").strip().splitlines()
        if len(rows[0].split(",")) != 2 or rows[0].split(",")[-1] != "DCPN3M":
            return None
        last = next(r for r in reversed(rows[1:]) if r.split(",")[-1] not in {"", "."})
        if last.split(",")[0] == observation and math.isfinite(float(last.split(",")[-1])):
            return stamp.isoformat()
    except (OSError, ValueError, IndexError, StopIteration):
        return None
    return None


def _series_check(key, row, now, china_sessions, paper_receipt):
    item = observation_freshness(key, row, now, china_sessions)
    sid = row["seriesId"]
    flags = row.get("qualityFlags") or []
    evidence = item["evidence"]
    evidence.update(source=row.get("source"), sourceSeriesId=row.get("sourceSeriesId"))
    if evidence.get("reason") not in {"past_due", "source_stale"}:
        return item
    day = evidence["sourceDate"]
    if "upstream_refresh_failed" in flags:
        evidence["upstreamFailed"] = True
        item["message"] = f"上游采集失败，保留原观测日期 {day}"
    elif "upstream_not_ready" in flags:
        evidence["waitingForInputs"] = [f[6:] for f in flags if f.startswith("input:")]
        item["message"] = f"部分输入未就绪，计算结果截至 {day}"
    elif (
        sid.startswith("wgc_reserves_")
        and row.get("source") == "World Gold Council / IMF IFS"
        and row.get("status") == "no_data"
        and "source_value_missing" in flags
        and (points := row.get("observations"))
        and points[-1].get("date") == day
        and "value" in points[-1]
        and points[-1]["value"] is None
    ):
        evidence.update(
            reason="source_value_missing",
            issueKey="wgc.reserves." + day,
            issueName="世界黄金协会 · 季末储备待披露",
            lastValidDate=next(
                (p["date"] for p in reversed(points) if p.get("value") is not None), None
            ),
        )
        item["message"] = f"世界黄金协会 {day} 季报未提供该项，保留空值"
    elif (
        (sid.startswith("wgc_purchases_") or sid == "wgc_reported_monthly_net")
        and str(row.get("source")).startswith("World Gold Council · monthly")
        and "not_estimated_unreported_purchases" in flags
    ):
        evidence.update(issueKey="wgc.activity." + day[:7], issueName="世界黄金协会 · 月度购金披露")
        item["message"] = f"月度购金披露截至 {day}，未披露的国家或月份不按零处理"
    elif (
        sid.startswith("global_m2_")
        and row.get("source") == "methodology_proxy"
        and {
            "common_month_intersection",
            "global_m2_component",
            "global_m2_component_share",
        }.intersection(flags)
    ):
        evidence.update(issueKey="m2.common." + day, issueName="全球 M2 · 共同月份")
        item["message"] = f"各经济体及汇率共同覆盖到 {day[:7]}，不沿用前值"
    if (
        sid.startswith("btc_halving_")
        and row.get("source") == "Blockchain.com"
        and "ongoing_cycle" in flags
        and "as_of_is_input_dataset_cutoff" in flags
        and row.get("asOf") == evidence["sourceDate"]
    ):
        if "upstream_refresh_failed" in flags:
            item["message"] = "Blockchain.com 日价采集失败，减半周期保留上次结果"
        elif "stale_latest_observation" in flags:
            item["message"] = "Blockchain.com 日价未覆盖后续日期，减半周期只计算到原始日价末日"
            evidence["sourceCheckedAt"] = row.get("retrievedAt")
            if "upstream_cache_stale" in flags:
                item["message"] = (
                    f"Blockchain.com 返回过期缓存，减半周期只能计算到原始日价末日 {day}"
                )
                evidence["cacheStatus"] = "STALE"
                for flag in flags:
                    age = flag.removeprefix("upstream_cache_age_seconds:")
                    if age != flag and age.isdecimal() and len(age) <= 12:
                        evidence["cacheAgeSeconds"] = int(age)
    if (
        sid.startswith("flowmonkey_ibit_")
        and row.get("source") == "FlowMonkey"
        and "vendor_model_eod" in flags
        and evidence.get("reason") == "past_due"
    ):
        # A missing Gamma flip can coexist with a valid close in the same file.
        # Group only a shared late delivery, never an individual missing field.
        points = row.get("observations") or []
        last = points[-1] if points else {}
        through = last.get("date")
        if isinstance(through, str) and through < evidence["expectedDate"]:
            evidence.update(
                issueKey="flowmonkey.ibit." + through,
                issueName="IBIT 期权日度文件",
            )
            item["message"] = f"FlowMonkey 导入文件截至 {through}，待更新同源日度文件"
        if (
            isinstance(through, str)
            and through > evidence["sourceDate"]
            and last.get("value") is None
        ):
            item["message"] = f"FlowMonkey 文件截至 {through}，末日未提供该指标，保留空值"
    if (
        sid
        in {
            "bykaranteli_deribit_call_oi",
            "bykaranteli_deribit_put_oi",
            "bykaranteli_deribit_put_call_ratio",
        }
        and "historical_archive" in flags
    ):
        item.update(status="info", message="历史归档，后续持仓由 Deribit 日度快照接续")
        evidence.update(reason="historical_archive", expectedDate=None)
    elif (
        sid == "cn_omo_7d"
        and row.get("sourceSeriesId") == "EMM00088132"
        and evidence["sourceDate"] == "2026-10-30"
        and now.date() >= date(2026, 11, 2)
    ):
        item.update(status="info", message="原固定利率口径截至 10 月 30 日，后续为多重价位招标")
        evidence.update(
            reason="fixed_rate_series_ended",
            expectedDate=None,
            reference="https://www.beijing.gov.cn/ywdt/zybwdt/202611/t20261102_4928131.html",
        )
    elif (
        sid in {"us_nonfinancial_cp_3m", "nonfinancial_cp_sofr_spread"}
        and paper_receipt
        and paper_receipt[0] == evidence["sourceDate"]
        and "upstream_refresh_failed" not in flags
    ):
        item.update(status="warning", message="FRED 未给出更新的有效报价，利差只按同日数据计算")
        evidence.update(
            reason="no_new_quote",
            sourceCheckedAt=paper_receipt[1],
            issueKey="fred.dcpn3m.no_quote",
            issueName="90 天 AA 非金融商业票据及利差",
        )
    if item["status"] == "info":
        evidence.pop("daysPastExpected", None)
        evidence["frequency"] = "historical_archive"
    return item


def _job_names(path, field, key):
    """Optional local receipts describe jobs, never the freshness of a series."""
    from app.research_local_data import read_local_json
    from app.research_provider_errors import ResearchProviderError

    try:
        rows = read_local_json(path).get(field)
    except (OSError, ValueError, ResearchProviderError):
        return set()
    if not isinstance(rows, list):
        return set()
    return {r[key] for r in rows if isinstance(r, dict) and isinstance(r.get(key), str)}


# Match the producer's declared series, never a partial match on a label or URL.
# A receipt confirms the job name only. Its result is independent of freshness.
_EXTENSION_SERIES = {
    "commodity": {
        "CFTC Disaggregated Futures Only": {"comex_gold_open_interest": "comex_gold_open_interest"},
        "CME Group": {"comex_gold_": "comex_gold"},
        "ChartExchange / Interactive Brokers": {"gld_borrow_": "gld_borrow_fee"},
        "SPDR Gold Shares": {"spdr_holdings": "spdr", "spdr_holdings_change": "spdr"},
        "MT5 · Bybit-Live-2 · XAUUSD+": {"xauusd_daily_close": "xauusd"},
        "World Gold Council": {
            "wgc_central_bank_quarterly_purchases": "wgc_central_bank_history",
            "wgc_etf_": "wgc_flows",
            "wgc_china_etf_": "wgc_china_flows",
        },
        "World Gold Council / IMF IFS": {"wgc_reserves_": "wgc_reserves"},
        "World Gold Council · monthly reported activity": {"wgc_purchases_": "wgc_purchases"},
        "World Gold Council · monthly central bank statistics": {
            "wgc_reported_monthly_net": "wgc_purchases"
        },
    },
    "crypto": {
        "CoinStats": {
            "btc_treasury_coinstats_": "treasuries",
            "eth_reserve_coinstats_": "eth_reserves",
        },
        "BGeometrics": {"urpd_": "urpd"},
        "OKX P2P public ads": {"okx_usdt_cny_": "okx_cny"},
        "Alternative.me": {"fear_greed": "sentiment"},
        "Bitview": {"bitview_btc_address_balance_": "bitcoin_addresses_bitview"},
        "ChainQuery": {"btc_address_balance_": "bitcoin_addresses"},
        "Blockchain.com": {"btc_halving_": "bitcoin_halving"},
        "Bybit public VIP margin data": {"bybit_usdt_borrow": "margin_rate"},
        "Coinbase Exchange / Binance": {"coinbase_premium": "coinbase_premium"},
        "DefiLlama": {
            "stablecoin_market_cap": "stablecoins",
            "stablecoin_cap_": "stablecoin_composition",
        },
        "Yahoo Finance": {"strc_close": "strc"},
        "Bitwise": {"bitb_premium_discount": "bitb_premium"},
        "VanEck": {"hodl_premium_discount": "hodl_premium"},
        "iShares / BlackRock": {"ibit_premium_discount": "ibit_premium"},
    },
    "macro": {
        "宏观边际": {"fed_hawk_dove_": "fed_hawk_dove"},
        "Bank for International Settlements": {"bis_offshore_usd_credit": "bis_usd_credit"},
        "Cboe Global Indices": {"vxeem": "cboe_vxeem", "cboe_vix_close": "cboe_vix_close"},
        "Choice EDB": {
            "ea_zew_expectations": "article_choice",
            "jp_industrial_index": "article_choice",
            "in_manufacturing_pmi": "article_choice",
            "in_services_pmi": "article_choice",
        },
        "Eurostat": {"ea_": "europe_public", "de_industrial_yoy": "europe_public"},
        "Federal Reserve Bank of Cleveland": {"nowcast_": "nowcast"},
        "Federal Reserve Bank of New York": {
            "soma_tbill_holdings": "soma_bills",
            "primary_dealer_treasury_net": "primary_dealer_treasuries",
            "tgcr": "nyfed_secured_rates",
            "bgcr": "nyfed_secured_rates",
        },
        "Federal Reserve Bank of New York (SCE)": {"sce_": "nyfed_sce"},
        "Federal Reserve Bank of Philadelphia · SPF": {"us_profit_forecast_": "spf_profits"},
        "ISM / Jin10 / Choice EDB": {"us_ism_": "us_ism_pmi"},
        "Japan Ministry of Finance": {"jp_treasury_10y": "jp10y"},
        "Statistics Bureau of Japan via e-Stat": {"jp_": "japan_cpi"},
        "U.S. Treasury Fiscal Data": {"treasury_gross_issuance": "treasury_auctions"},
        "Yahoo Finance / ICE BofA": {"move": "move_index"},
    },
}

# FRED is shared by several producers. Only these upstream codes belong to fred_macro.
_FRED_CORE = frozenset(
    "VIXCLS DFF SOFR DFII10 T10YIE CPIAUCSL PCEPI UNRATE M2SL WALCL WDTGAL RRPONTSYD "
    "GDPC1 INDPRO IC4WSA CFNAI CFNAIMA3 CPILFESL PCEPILFE PPIFIS T5YIE T5YIFR "
    "DFEDTARL DFEDTARU IORB RRPONTSYAWARD EFFR BAMLH0A0HYM2 BAMLC0A1CAAAEY "
    "BAMLC0A4CBBBEY BAMLH0A3HYCEY WALCL-WDTGAL-RRPONTSYD*1000".split()
)


def _extension_job(domain, source, sid):
    if domain == "commodity" and source == "Shanghai Futures Exchange":
        if sid == "shfe_gold_open_interest":
            return "shfe_gold_open_interest"
        if sid.startswith("shfe_au_") and sid.endswith("_settlement"):
            return "shfe_gold"
        if sid.startswith("shfe_au") and sid.endswith("_iv"):
            return "shfe_gold_iv"
    for key, job in _EXTENSION_SERIES.get(domain, {}).get(source, {}).items():
        if sid == key or (key.endswith("_") and sid.startswith(key)):
            return job
    return None


def _collection_task(domain, row, steps, extensions):
    sid, source = row["seriesId"], row.get("source")
    upstream = row.get("sourceSeriesId")
    if source in {"derived", "methodology_proxy"} or (source, sid) in {
        ("fred", "fed_on_rrp_million"),
        ("fred", "fed_treasury_under_1y"),
        ("U.S. Treasury · 30Y minus 10Y", "us_treasury_30y_10y_spread"),
        ("NAR via FRED / Choice EDB", "us_existing_home_sales_yoy"),
    }:
        return {"collectionTask": "看板计算，无独立采集"}
    if domain == "crypto":
        if (
            source == "CoinGecko"
            and sid.startswith("btc_treasury_coinstats_")
            and sid.endswith("_history")
        ):
            return {
                "collectionTask": "企业持仓历史回补",
                "importer": "crypto_treasuries.backfill_btc_treasury_history",
            }
        if source == "Tardis · Deribit" and sid.startswith("tardis_deribit_"):
            return {
                "collectionTask": "期权月初样本回补",
                "importer": "platform-api/scripts/backfill_deribit_monthly.py",
            }
        if source == "FlowMonkey" and sid.startswith("flowmonkey_ibit_"):
            return {
                "collectionTask": "IBIT 历史文件导入",
                "importer": "platform-data/scripts/import_ibit_gamma_csv.py",
            }
        if (
            sid == "strategy_btc_disclosures"
            and source == "Strategy official Bitcoin Ledger / CoinStats"
        ):
            if "treasuries" in extensions:
                return {
                    "collectionTask": "官方披露与 CoinStats 后续变动合并",
                    "collector": "refresh-research-extensions",
                    "collectionJob": "treasuries",
                }
    candidates = [_extension_job(domain, source, sid)]
    if domain == "macro" and source == "fred":
        candidates.extend([f"liquidity_{sid}", f"macro_{sid}", upstream])
    for job in candidates:
        if job and job in extensions:
            return {
                "collectionTask": "研究扩展采集",
                "collector": "refresh-research-extensions",
                "collectionJob": job,
            }

    if source == "fred" and upstream in _FRED_CORE and domain in {"macro", "commodity"}:
        task = ("FRED 核心宏观数据", "refresh-fred-macro-core")
    elif (sid, upstream) in {("usdcnh", "CNH=X"), ("dxy", "DX-Y.NYB")} and source in {
        "yahoo_chart",
        "TradingView 历史 / yahoo_chart",
    }:
        task = ("外汇行情", "refresh-yahoo-macro-market")
    elif source == "Choice EDB" and domain == "macro" and sid.startswith("cn_"):
        task = ("中国宏观数据 · Choice", "refresh-china-macro")
    else:
        task = {
            "Eastmoney / NBS / PBOC / CSDC": ("中国宏观数据", "refresh-china-macro"),
            "CFETS / 中国货币网（历史前段 Choice）": ("银行间回购利率", "refresh-china-macro"),
            "Eastmoney / Shanghai Interbank Offered Rate": (
                "上海银行间同业拆放利率",
                "refresh-china-macro",
            ),
            "National Bureau of Statistics of China": ("国家统计局就业数据", "refresh-china-macro"),
            "Eastmoney / SSE": ("上证波动率", "refresh-cn-equity"),
            "Eastmoney / SSE / SZSE + Choice history": ("沪深两融", "refresh-cn-equity"),
            "binance_public_api": ("币安公开行情", "refresh-binance-crypto-core"),
            "cftc_pre": ("CFTC 持仓", "refresh-cftc-commodity-core"),
            "eia_api_v2": ("EIA 能源数据", "refresh-eia-commodity-core"),
            "us_treasury": ("美国国债收益率", "refresh-treasury-market-tenors"),
            "chinabond": ("中债收益率", "refresh-chinabond-market-tenors"),
            "Deribit": ("Deribit 期权", "refresh-deribit-options"),
        }.get(source)
    if task and task[1] in steps:
        return {"collectionTask": task[0], "collector": task[1]}
    return {}


def _link_dashboard_checks(checks, domain, groups, series, steps, extensions, references):
    membership = {}
    for group, rows in groups.items():
        for row in rows:
            membership.setdefault(row.get("seriesId"), set()).add(group)
    for item in checks:
        sid = item["key"].removeprefix(f"artifact.{domain}.")
        row = series[sid]
        evidence = item["evidence"]
        source = row.get("source")
        source_id = row.get("sourceSeriesId")
        evidence.update(
            source=source, sourceSeriesId=source_id, dashboardGroups=sorted(membership[sid])
        )
        # Only link across domains with a matching provider, instrument and internal series.
        evidence["boards"] = [domain]
        if source and source_id:
            peers = references.setdefault((sid, source, source_id), [])
            peers.append((domain, item, row))
        build = f"build-{domain}-dashboard"
        if build in steps:
            evidence["dashboardBuild"] = build
        inactive = (
            evidence.get("reason")
            in {
                "closed_cycle",
                "archived_contract",
                "source_discontinued",
                "historical_archive",
                "fixed_rate_series_ended",
            }
            or "historical_archive" in (row.get("qualityFlags") or [])
            or row.get("status") in {"permission_required", "reference", "external_link"}
        )
        if inactive:
            evidence["collectionTask"] = "历史或参考数据"
        else:
            evidence.update(_collection_task(domain, row, steps, extensions))


def _compare_vix(item):
    """The independent FRED release can lag Cboe. Never fill one from the other."""
    from decimal import Decimal, InvalidOperation

    from app.research_local_data import read_local_json
    from app.research_provider_errors import ResearchProviderError

    def values(sid, source):
        row = read_local_json(f"public/v1/macro/series/{sid}.json")
        if (
            row.get("seriesId") != sid
            or row.get("source") != source
            or row.get("unit") != "index"
            or (sid == "vix" and row.get("sourceSeriesId") != "VIXCLS")
        ):
            raise ValueError("unexpected VIX series")
        points = {}
        for point in row["observations"]:
            day = date.fromisoformat(point["date"])
            if day in points:
                raise ValueError("duplicate VIX day")
            value = Decimal(str(point["value"])) if point["value"] is not None else None
            if value is not None and not value.is_finite():
                raise ValueError("invalid VIX value")
            points[day] = value
        return {day: value for day, value in points.items() if value is not None}

    try:
        primary = values("cboe_vix_close", "Cboe Global Indices")
        reference = values("vix", "fred")
        common = primary.keys() & reference.keys()
        if not common:
            raise ValueError("no shared VIX dates")
        conflicts = [day for day in common if primary[day] != reference[day]]
    except (ResearchProviderError, InvalidOperation, KeyError, TypeError, ValueError):
        message = "VIX 同日收盘核对缺少有效数据，保留 Cboe 原值"
    else:
        item["evidence"].update(
            referenceSeries="FRED VIXCLS",
            comparedDays=len(common),
            comparisonEnd=max(common).isoformat(),
            differentDays=len(conflicts),
        )
        if not conflicts:
            return
        day = max(conflicts)
        item["evidence"]["valueConflict"] = {
            "FRED": {
                "date": day.isoformat(),
                "value": str(primary[day]),
                "reference": str(reference[day]),
            }
        }
        message = f"VIX 有 {len(conflicts)} 个共同交易日收盘不一致，保留 Cboe 原值"
    if item["status"] == "healthy":
        item.update(status="warning", message=message)


def inspect_artifacts(now):
    from app.research_chart_catalog import (
        dashboard_chart_id,
        dashboard_comparisons,
        dashboard_series,
    )
    from app.research_equity_sources import read_artifact
    from app.research_local_data import read_local_json

    china_today = now.astimezone(ZoneInfo("Asia/Shanghai")).date()
    china_sessions = [date.fromisoformat(day) for day in cached_sessions(china_today.isoformat())]
    results = []
    for artifact, label in (
        ("cn-industry-strength", "申万一级行业强弱矩阵"),
        ("cn-industry-valuation", "申万一级行业完整估值 · Choice"),
    ):
        key = f"artifact.equity.{artifact}"
        try:
            doc = read_artifact(artifact)
            results.append(
                observation_freshness(
                    key,
                    {
                        "seriesId": artifact,
                        "label": label,
                        "frequency": "exchange_trading_day",
                        "observationDate": doc.get("date"),
                        "retrievedAt": doc.get("fetchedAt"),
                        "status": doc.get("status", "ready" if doc.get("rows") else "no_data"),
                    },
                    now,
                    china_sessions,
                    "A股研究",
                )
            )
            official = None
            confirmed = False
            if artifact == "cn-industry-valuation":
                full = results[-1]
                official = doc.get("officialLatest") or {}
                headline = official.get("values") or {}
                confirmed = (
                    len(headline) == 31
                    and set(headline) == set(doc.get("catalogue") or {})
                    and all(
                        valid_number(v.get("pb"), positive=True)
                        and valid_number(v.get("pe"), positive=True)
                        for v in headline.values()
                    )
                )
                if confirmed:
                    full["evidence"]["headlineThrough"] = official.get("date")
                if "10001029" in (doc.get("error") or "") and full["status"] != "healthy":
                    full["evidence"]["sourceLimit"] = "10001029"
                    full["message"] = "Choice 查询受限，完整估值仍保留原日期"
            if official:
                results.append(
                    observation_freshness(
                        key + ".pe-pb",
                        {
                            "seriesId": artifact,
                            "label": "申万一级行业 PE TTM / PB MRQ",
                            "frequency": "exchange_trading_day",
                            "observationDate": official.get("date"),
                            "retrievedAt": official.get("fetchedAt"),
                            "status": "ready" if confirmed else "partial",
                        },
                        now,
                        china_sessions,
                        "A股研究",
                    )
                )
        except (OSError, ValueError, RuntimeError) as exc:
            results.append(
                check(
                    key, label, "A股研究", "error", "研究文件不可读取", errorType=type(exc).__name__
                )
            )
    steps = _job_names("logs/refresh-latest.json", "steps", "command")
    try:
        bulletin = read_local_json("public/v1/commodity/gold-options.json")
        gold = observation_freshness(
            "artifact.commodity.gold-options",
            {
                **bulletin,
                "seriesId": "gold-options",
                "label": "CME 黄金期权日报",
                "frequency": "exchange_trading_day",
                "timezone": "America/Chicago",
            },
            now,
            china_sessions,
        )
        gold["evidence"].update(
            source="CME Group",
            sourceSeriesId="Section 64",
            boards=["commodity"],
            rule="正式公告按下一工作日芝加哥时间 10:00 核对",
        )
        if "refresh-gold-options" in steps:
            gold["evidence"].update(collector="refresh-gold-options", collectionTask="金属期权日报")
        if (
            gold["evidence"].get("reason") in {"past_due", "source_stale"}
            and bulletin.get("lastAttemptAt")
            and bulletin.get("error")
            and bulletin.get("snapshot")
        ):
            gold["evidence"]["lastAttemptAt"] = bulletin["lastAttemptAt"]
            gold["message"] = "CME 日报更新失败，保留上次通过校验的公告"
        results.append(gold)
    except (OSError, ValueError, RuntimeError) as exc:
        results.append(
            check(
                "artifact.commodity.gold-options",
                "CME 黄金期权日报",
                "研究文件库",
                "error",
                "研究文件不可读取",
                errorType=type(exc).__name__,
            )
        )
    extensions = _job_names("public/v1/research-refresh.json", "sources", "source")
    disclosure_receipts = recent_receipts(now)
    m2 = m2_receipt(now)
    references = {}
    for name in ["macro", "crypto", "commodity"]:
        key = "artifact." + name
        try:
            document = read_local_json(f"public/v1/{name}/dashboard.json")
            series, inconsistent = dashboard_series(document.get("groups", {}))
            comparisons = dashboard_comparisons(document.get("groups", {}), series)
            results.append(
                check(
                    key,
                    name + " 本地研究库",
                    "研究文件库",
                    "healthy" if series else "warning",
                    f"登记 {len(series)} 条序列",
                )
            )
            active_contracts = {
                r.get("seriesId") for r in document.get("groups", {}).get("shfeGoldCurve", [])
            }
            historical_contracts = {
                r.get("seriesId")
                for r in document.get("groups", {}).get("shfeGoldCurveHistory", [])
            }
            archived_contracts = (
                historical_contracts - active_contracts if active_contracts else set()
            )
            paper_receipt = None
            if name == "macro":
                for candidate in document.get("groups", {}).get("commercialPaperRates", []):
                    if candidate.get(
                        "sourceSeriesId"
                    ) == "DCPN3M" and "upstream_refresh_failed" not in (
                        candidate.get("qualityFlags") or []
                    ):
                        day = candidate.get("observationDate")
                        if candidate.get("sourceUrl") == "https://fred.stlouisfed.org/data/DCPN3M":
                            if proof := fred_receipt(candidate, "DCPN3M", now):
                                paper_receipt = (day, proof["retrievedAt"])
                        elif receipt := _paper_release(now, day):
                            paper_receipt = (day, receipt)
            start = len(results)
            for series_row in series.values():
                series_id = series_row.get("seriesId", "unknown")
                status = series_row.get("status")
                if "closed_cycle" in series_row.get("qualityFlags", []):
                    results.append(
                        check(
                            key + "." + series_id,
                            series_row.get("label", series_id),
                            "研究文件库",
                            "info",
                            "周期已结束，保留原始观测终点",
                            sourceDate=series_row.get("observationDate"),
                            reason="closed_cycle",
                        )
                    )
                    continue
                if status in {"permission_required", "reference", "external_link"}:
                    results.append(
                        check(
                            key + "." + series_id,
                            series_row.get("label", series_id),
                            "研究文件库",
                            "info",
                            "外部参考入口，不是平台持久数据",
                        )
                    )
                    continue
                if series_id in archived_contracts:
                    results.append(
                        check(
                            key + "." + series_id,
                            series_row.get("label", series_id),
                            "研究文件库",
                            "info",
                            "不在来源当前合约清单；保留历史，不要求日更",
                            sourceDate=series_row.get("observationDate"),
                            reason="archived_contract",
                        )
                    )
                    continue
                if "source_discontinued" in series_row.get("qualityFlags", []):
                    results.append(
                        check(
                            key + "." + series_id,
                            series_row.get("label", series_id),
                            "研究文件库",
                            "warning",
                            "来源已停止维护；保留历史数据，不能视为当前持仓",
                            sourceDate=series_row.get("observationDate"),
                            reason="source_discontinued",
                        )
                    )
                    continue
                item = _series_check(
                    key + "." + series_id, series_row, now, china_sessions, paper_receipt
                )
                if series_row.get("observations"):
                    item["evidence"]["chartId"] = dashboard_chart_id(name, series_id)
                ev = item["evidence"]
                ev.update(comparisons.get(series_id, {}))
                if series_id in inconsistent:
                    dates = inconsistent[series_id]
                    ev["observationByGroup"] = dates
                    shared = ev.get("comparisonThrough", {})
                    if any(
                        day != series_row.get("observationDate") and group not in shared
                        for group, day in dates.items()
                    ):
                        ev["dateConflict"] = True
                        if item["status"] != "error":
                            item.update(
                                status="warning", message="同一指标在不同模块中的最新观测日期不一致"
                            )
                    elif item["status"] == "healthy":
                        item["message"] = "单项按最新月份展示，对比图截至共同月份"
                if ev.get("valueConflict") and item["status"] != "error":
                    item.update(
                        status="warning", message="同一指标在不同模块的同日数值或单位不一致"
                    )
                if name == "macro" and series_id == "cboe_vix_close":
                    _compare_vix(item)
                if (
                    series_id == "xauusd_daily_close"
                    and ev.get("reason") == "past_due"
                    and "forming_bar_excluded" in series_row.get("qualityFlags", [])
                ):
                    item["message"] = "MT5 仅收录已确认收盘的日线，尚未取得目标日收盘记录"
                    ev["closedOnly"] = True
                if "upstream_empty_table" in series_row.get("qualityFlags", []):
                    item.update(
                        status="error",
                        message="来源当日报表为空；保留上次有效观测",
                        reason="upstream_empty_table",
                    )
                if series_id.startswith("global_m2_") and m2:
                    classify_m2(item, series_row, m2)
                else:
                    classify_disclosure(item, series_row, disclosure_receipts, now)
                    classify_fred(item, series_row, now)
                results.append(item)
            _link_dashboard_checks(
                results[start:],
                name,
                document.get("groups", {}),
                series,
                steps,
                extensions,
                references,
            )
        except Exception as exc:
            results.append(
                check(
                    key,
                    name + " 本地研究库",
                    "研究文件库",
                    "error",
                    "研究文件不可读取",
                    errorType=type(exc).__name__,
                )
            )
    for peers in references.values():
        if len(peers) > 1:
            for _, item, _ in peers:
                item["evidence"]["boards"] = [domain for domain, _, _ in peers]
            compare_boards(peers)
            if all(
                item["status"] == "warning"
                and item["evidence"].get("reason") == "past_due"
                and not item["evidence"].get("valueConflict")
                and not item["evidence"].get("dateConflict")
                and row.get("source") == "fred"
                and row.get("latestValue") is not None
                for _, item, row in peers
            ):
                for _, item, row in peers:
                    item["evidence"].update(
                        issueKey="fred.shared." + row["sourceSeriesId"],
                        issueName=item["name"],
                    )
    try:
        doc = read_local_json("public/v1/macro/expectations.json")
        item = freshness(
            "artifact.expectations", "宏观事件概率", "研究文件库", doc.get("updatedAt"), 1, now
        )
        if doc.get("status") != "ready" or not doc.get("events"):
            item.update(status="error", message="概率数据未就绪或为空")
        results.append(item)
    except Exception as exc:
        results.append(
            check(
                "artifact.expectations",
                "宏观事件概率",
                "研究文件库",
                "error",
                "数据不可读取",
                errorType=type(exc).__name__,
            )
        )
    minutes = None
    try:
        from app.research_etf_audit import minute_etf_check

        doc = read_local_json("public/v1/etf-observation/live.json")
        results.append(minute_etf_check(doc, now, cached_sessions(china_today.isoformat())))
        minutes = doc
    except Exception as exc:
        results.append(
            check(
                "etf.minutes",
                "25只ETF分钟与累计成交额",
                "ETF数据",
                "error",
                "分钟审计证据不可读取",
                errorType=type(exc).__name__,
            )
        )
    try:
        from app.research_etf_audit import broad_etf_checks

        results.extend(
            broad_etf_checks(
                read_local_json("public/v1/etf-native/broad-quality.json"),
                now,
                cached_sessions(china_today.isoformat()),
                minutes=minutes,
            )
        )
    except Exception as exc:
        results.append(
            check(
                "etf.broad.producer",
                "宽基ETF生产与目录",
                "ETF数据",
                "error",
                "ETF审计证据不可读取",
                errorType=type(exc).__name__,
            )
        )
    for item in results:
        if item["key"].startswith("etf.broad."):
            item["evidence"].update(
                boards=["a-share"],
                collectionTask="宽基 ETF 日度采集",
                collector="research_etf_tracking.run_periodic",
            )
        elif item["key"] == "etf.minutes":
            item["evidence"].update(
                boards=["a-share"],
                collectionTask="ETF 盘中分钟采集",
                collector="research_etf_observation.run_periodic",
            )
    return results


def source_check(source, value, now):
    key = "source." + source
    status = value.get("status")
    timestamp = value.get("lastReceivedAt")
    waiting = {
        ("mt5", "waiting_utc_reference"): "MT5 正在等待 UTC 参考时间",
        ("mt5:XAUUSD", "waiting_native_clock"): "黄金报价正等待 MT5 时钟校准",
        ("mt5:clock", "calibrating"): "MT5 时钟校准中，暂不能确认报价连续性",
    }
    if (source, status) in waiting:
        return check(
            key,
            source,
            "策略行情",
            "warning",
            waiting[source, status],
            sourceStatus=status,
            observedAt=timestamp,
            reason=value.get("reason"),
            issueKey="mt5.clock.calibration",
            issueName="MT5 时间校准与黄金报价",
        )
    if status == "deferred" and value.get("reason") == "research_yielded_to_account_operations":
        result = freshness(
            key,
            source,
            "策略行情",
            value.get("lastReadAt"),
            0.25,
            now,
            sourceStatus=status,
            reason=value.get("reason"),
        )
        if result["status"] == "healthy":
            result.update(status="info", message="账户操作优先，研究采集短暂让路")
        return result
    if (
        source in {"mt5", "mt5:XAUUSD"}
        and status == "received"
        and value.get("lastRangeTickCount", 0) > 0
    ):
        timestamp = value.get("lastReadAt")
    if (
        source in {"mt5", "mt5:XAUUSD"}
        and status == "empty_range"
        and value.get("marketStatus") == "closed"
    ):
        result = freshness(
            key,
            source,
            "策略行情",
            value.get("lastReadAt"),
            0.25,
            now,
            sourceStatus=status,
            marketStatus="closed",
        )
        if result["status"] == "healthy":
            result.update(status="info", message="MT5 交易时段已关闭，本次扫描无新报价")
        return result
    if source in {"history:mt5", "mt5:recovery"} and status == "range_scanned":
        return check(
            key,
            source,
            "策略行情",
            "info",
            "历史窗口已扫描完成",
            sourceStatus=status,
            through=value.get("target"),
        )
    if status == "up_to_date" and value.get("lastCheckedAtMs") is not None:
        if int(value.get("through", -1)) >= int(value.get("expectedClosedThroughMs", 0)):
            timestamp = datetime.fromtimestamp(
                int(value["lastCheckedAtMs"]) / 1000, UTC
            ).isoformat()
    if timestamp is None and value.get("lastReceivedAtMs") is not None:
        try:
            timestamp = datetime.fromtimestamp(
                float(value["lastReceivedAtMs"]) / 1000, UTC
            ).isoformat()
        except (ValueError, TypeError, OverflowError, OSError):
            timestamp = None
    if status in {"gap", "error", "disconnected"}:
        return check(
            key,
            source,
            "策略行情",
            "error",
            "数据源报告中断或缺口",
            reason=value.get("reason"),
            observedAt=value.get("at") or timestamp,
            sourceStatus=status,
        )
    if status in {"received", "receiving", "up_to_date", "interval_measured"}:
        deadline = 0.25
        if source.endswith(":1d") or source in {"bybit:daily_review", "bybit:spot_catalog"}:
            deadline = 26
        elif source.startswith(("bybit:rates:", "bybit:open_interest:")) or source in {
            "bybit:borrow", "bybit:borrow_history", "bybit:open_interest"
        }:
            deadline = 2
        return freshness(
            key,
            source,
            "策略行情",
            timestamp,
            deadline,
            now,
            sourceStatus=status,
            sourceDate=value.get("through"),
        )
    return check(
        key,
        source,
        "策略行情",
        "warning",
        "当前状态不足以证明数据持续更新",
        sourceStatus=status,
        observedAt=timestamp,
        reason=value.get("reason"),
    )


def inspect_runtime(now):
    result = []
    for path, key, name in [
        ("/status", "runtime.journal", "Runtime 执行日志"),
        ("/v1/market-data/status", "runtime.capture", "Runtime 行情采集与持久化"),
    ]:
        try:
            response = runtime_transport.get(get_settings().runtime_base_url + path, timeout=5)
            response.raise_for_status()
            data = response.json()
            if key.endswith("journal"):
                result.append(
                    check(
                        key,
                        name,
                        "执行数据库",
                        "healthy"
                        if data.get("status") == "available" and data.get("journal")
                        else "error",
                        "通过 Runtime 所有者接口检查日志可读性；不以无交易判断断更",
                    )
                )
            else:
                if data.get("status") == "disabled":
                    result.append(check(key, name, "策略行情", "info", "采集已配置为停用"))
                    continue
                result.append(
                    freshness(
                        key,
                        name,
                        "策略行情",
                        data.get("lastDurableAt"),
                        0.25,
                        now,
                        dropped=data.get("dropped"),
                        sourceStatus=data.get("status"),
                    )
                )
                used = int(data.get("bytes", 0))
                budget = int(data.get("budgetBytes", 0))
                if budget > 0:
                    ratio = used / budget
                    result.append(
                        check(
                            "runtime.capacity",
                            "原始行情 spool 容量",
                            "策略行情",
                            "error" if used >= budget else "warning" if ratio >= 0.8 else "healthy",
                            (
                                "采集空间已达到预算"
                                if used >= budget
                                else "采集空间接近预算"
                                if ratio >= 0.8
                                else "采集空间在预算内"
                            ),
                            usedBytes=used,
                            budgetBytes=budget,
                            remainingBytes=max(0, budget - used),
                        )
                    )
                sources = data.get("sources", {})
                for source, value in sources.items():
                    # ``bybit`` is an aggregate subscription lifecycle state;
                    # freshness is reported by its concrete spot/linear/rates
                    # child streams below.
                    bybit_children = [name for name in sources if name.startswith("bybit:")]
                    if source == "bybit" and bybit_children:
                        result.append(
                            check(
                                "source.bybit",
                                "bybit",
                                "策略行情",
                                "healthy",
                                "Bybit 聚合订阅状态由子流接收时间检查",
                                childStreams=bybit_children,
                            )
                        )
                        continue
                    result.append(source_check(source, value, now))
                classify_mt5_session(result, data, now)
                if "dropped" in data and "recoveryGaps" in data:
                    result.append(
                        check(
                            "runtime.loss",
                            "采集丢弃 / 恢复缺口",
                            "策略行情",
                            "error"
                            if data.get("dropped") or data.get("recoveryGaps")
                            else "healthy",
                            "采集器记录丢失数据"
                            if data.get("dropped") or data.get("recoveryGaps")
                            else "采集器未记录丢弃或恢复缺口",
                            dropped=data.get("dropped"),
                            gaps=data.get("recoveryGaps", [])[:10],
                        )
                    )
        except Exception as exc:
            result.append(
                check(
                    key,
                    name,
                    "执行数据库",
                    "error",
                    "所有者接口不可读取",
                    errorType=type(exc).__name__,
                )
            )
    try:
        response = runtime_transport.get(
            get_settings().runtime_base_url + "/gateway/capabilities", timeout=5
        )
        response.raise_for_status()
        payload = response.json()
        adapters = payload.get("adapters") if isinstance(payload, dict) else None
        if not isinstance(adapters, list) or not adapters:
            raise ValueError("Runtime capabilities are malformed")
        for adapter in adapters:
            if not isinstance(adapter, dict) or not adapter.get("adapter"):
                raise ValueError("Invalid Runtime adapter")
            account_statuses = adapter.get("accountStatuses")
            if account_statuses is not None and not isinstance(account_statuses, list):
                raise ValueError("Invalid Runtime accounts")
            if account_statuses:
                for account in account_statuses:
                    if (
                        not isinstance(account, dict)
                        or not account.get("accountId")
                        or not isinstance(account.get("operational"), bool)
                    ):
                        raise ValueError("Invalid Runtime account status")
                    operational = account["operational"]
                    result.append(
                        check(
                            "runtime.adapter.account." + str(account["accountId"]),
                            "Runtime 账户适配器 · " + str(account["accountId"]),
                            "账户与会计",
                            "healthy" if operational else "error",
                            "账户专属 Runtime 条件满足"
                            if operational
                            else "账户专属 Runtime 条件不满足",
                            adapter=adapter.get("adapter"),
                            configured=account.get("configured"),
                            missingRequirements=account.get("missingRequirements", []),
                        )
                    )
            else:
                if not isinstance(adapter.get("operational"), bool):
                    raise ValueError("Invalid Runtime adapter status")
                operational = adapter["operational"]
                result.append(
                    check(
                        "runtime.adapter." + str(adapter.get("adapter", "unknown")),
                        "Runtime 适配器 · " + str(adapter.get("adapter", "unknown")),
                        "账户与会计",
                        "healthy" if operational else "error",
                        "适配器共享条件满足" if operational else "适配器共享条件不满足",
                        accountIds=adapter.get("accountIds", []),
                        missingRequirements=adapter.get("missingRequirements", []),
                    )
                )
        result.append(
            check(
                "runtime.capabilities",
                "Runtime 账户适配器状态",
                "账户与会计",
                message="适配器状态接口可读，各账户运行条件单独核对",
                adapterCount=len(adapters),
            )
        )
    except Exception as exc:
        result.append(
            check(
                "runtime.capabilities",
                "Runtime 账户适配器状态",
                "账户与会计",
                "error",
                "Runtime 适配器状态不可读取",
                errorType=type(exc).__name__,
            )
        )
    for name, label, seconds in [
        ("account_sync", "账户后台任务", 180),
        ("account_history", "账户历史回补任务", 600),
        ("management_projection", "策略损益投影任务", 120),
        ("funding_runner", "Funding 指令推进任务", 60),
        ("funding_exit", "Funding 价差自动平仓任务", 60),
    ]:
        state = monitor_health.snapshot(name, enabled=True, deadline=seconds)
        result.append(
            check(
                "worker." + name,
                label,
                "后台任务",
                "healthy"
                if state["status"] == "healthy"
                else "warning"
                if state["status"] == "starting"
                else "error",
                state["status"],
                **{k: v for k, v in state.items() if k not in {"error", "status"}},
            )
        )
    return result


def persist_report(checks, now):
    # Track the current run of consecutive failed checks, not the alert's lifetime.
    for item in checks:
        if item["status"] in {"error", "warning"}:
            item["evidence"]["unresolvedSince"] = now.isoformat()
        else:
            item["evidence"].pop("unresolvedSince", None)
    # Daily structural results remain visible between light scans with their own timestamp.
    for item in checks:
        item["checkedAt"] = now.isoformat()
    with read_only_connection() as db:
        previous = db.execute(
            "SELECT report_json FROM data_audit_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if previous:
        current = {item["key"]: item for item in checks}
        for item in decode_report(previous[0])["checks"]:
            successor = current.get(item["key"])
            if (
                successor
                and successor["status"] in {"error", "warning"}
                and item["status"] in {"error", "warning"}
                and item["evidence"].get("issueKey") == successor["evidence"].get("issueKey")
            ):
                prior = item["evidence"].get("unresolvedSince") or item["checkedAt"]
                last_success = successor["evidence"].get("lastSuccessAt")
                if not last_success or last_success == item["evidence"].get("lastSuccessAt"):
                    successor["evidence"]["unresolvedSince"] = prior
            if item["key"] not in current and (pending := retained_mt5_query(item, current, now)):
                checks.append(pending)
                continue
            if (
                item["key"] in {"database.integrity", "database.foreign_keys"}
                and item["key"] not in current
            ):
                checks.append(item)
            elif (
                item["key"] not in current
                and item["status"] == "info"
                and item["evidence"].get("retiredMonitor")
            ):
                # Preserve the dated retirement decision, not a new observation.
                checks.append(item)
            elif item["key"] not in current and item["status"] in {"error", "warning"}:
                if verified := retirement(item, current):
                    message, evidence = verified
                    archived = check(
                        item["key"],
                        item["name"],
                        item["group"],
                        "info",
                        message,
                        reason="historical_archive",
                        retiredMonitor=True,
                        **evidence,
                    )
                    checks.append({**archived, "checkedAt": now.isoformat()})
                    continue
                checks.append(
                    {
                        **item,
                        "status": "warning",
                        "message": "本轮未取得复核证据，不能确认此前问题已恢复",
                        "evidence": {**item["evidence"], "reviewPending": True},
                    }
                )
    report = dict(
        checkedAt=now.isoformat(),
        intervalSeconds=INTERVAL,
        checks=checks,
        summary={
            s: sum(c["status"] == s for c in checks)
            for s in ["healthy", "warning", "error", "info"]
        },
    )
    with connection() as db:
        db.execute(
            "INSERT INTO data_audit_runs(checked_at,report_json) VALUES (?,?)",
            (report["checkedAt"], encode_report(report)),
        )
        # Retain 30 days of audit evidence; business facts are never changed.
        db.execute(
            "DELETE FROM data_audit_runs WHERE checked_at < ?",
            ((now - timedelta(days=30)).isoformat(),),
        )
        open_alerts = dict(
            db.execute(
                "SELECT fingerprint,details_json FROM operational_alerts "
                "WHERE category='data_audit' AND status!='closed'"
            )
        )
        for item in checks:
            if item["checkedAt"] != now.isoformat():
                continue  # Retained evidence is not a new observation or a recovery.
            fingerprint = "data_audit:" + item["key"]
            if item["status"] in {"error", "warning"}:
                db.execute(
                    """INSERT INTO operational_alerts
                    (id,fingerprint,category,severity,status,subject_type,subject_id,owner,message,details_json,occurrence_count,first_seen_at,last_seen_at)
                    VALUES (?,?, 'data_audit',?,'open','dataset',?,'platform',?,?,1,?,?)
                    ON CONFLICT(fingerprint) DO UPDATE SET
                    severity=excluded.severity, message=excluded.message,
                    details_json=excluded.details_json,
                    status=CASE WHEN operational_alerts.status='closed' THEN 'open'
                        ELSE operational_alerts.status END,
                    occurrence_count=operational_alerts.occurrence_count+1,last_seen_at=excluded.last_seen_at,
                    closed_at=NULL,closed_by=NULL,resolution_reason=NULL""",
                    (
                        fingerprint,
                        fingerprint,
                        "critical" if item["status"] == "error" else "warning",
                        item["key"],
                        item["name"] + "：" + item["message"],
                        json.dumps(item["evidence"], ensure_ascii=False),
                        now.isoformat(),
                        now.isoformat(),
                    ),
                )
            elif fingerprint in open_alerts:
                resolution = (
                    "检查已恢复"
                    if item["status"] == "healthy"
                    else information_resolution(item, open_alerts[fingerprint])
                )
                if not resolution:
                    continue
                db.execute(
                    "UPDATE operational_alerts SET status='closed',closed_at=?,"
                    "closed_by='data_audit',resolution_reason=? "
                    "WHERE fingerprint=? AND status!='closed'",
                    (now.isoformat(), resolution, fingerprint),
                )
    return report


def run_audit():
    now = datetime.now(UTC)
    try:
        checks = inspect_database(now)
        checks.append(check("database.scan", "数据库审计执行", "平台数据库"))
    except Exception as exc:
        LOG.exception("Data audit database scan did not complete")
        checks = [
            check(
                "database.scan",
                "数据库审计执行",
                "平台数据库",
                "error",
                "审计未完成，不能确认数据正常",
                errorType=type(exc).__name__,
            )
        ]
    checks.extend(inspect_runtime(datetime.now(UTC)))
    checks.extend(inspect_artifacts(now))
    classify_mt5_daily(checks, now)
    from app.data_audit_history import track_macro_versions

    failed_versions = track_macro_versions(checks, now)
    if failed_versions:
        checks.append(
            check(
                "history.macro_versions",
                "宏观数据版本",
                "历史核对",
                "warning",
                "部分指标原始序列或版本记录无法核对",
                series=failed_versions,
            )
        )
    elif any(c["key"].startswith("artifact.macro.") for c in checks):
        tracked = sum("trackedSince" in c["evidence"] for c in checks)
        if tracked:
            checks.append(
                check(
                    "history.macro_versions",
                    "宏观数据版本",
                    "历史核对",
                    "healthy",
                    f"已记录 {tracked} 项核心指标的可见版本",
                    tracked=tracked,
                )
            )
    from app.research_crypto_coverage import crypto_coverage_checks

    checks.extend(crypto_coverage_checks(now))
    from app.research_history_coverage import research_history_checks

    checks.extend(research_history_checks(now))
    group_choice_quota(checks, now)
    from app.data_audit_history import inspect_changes, inspect_stock_returns, read_full_report

    changes = inspect_changes(now)
    checks.append(
        check(
            "history.incremental",
            "历史新增与修订检查",
            "数据有效性",
            str(changes["status"]),
            "增量检查完成" if changes["status"] == "healthy" else "增量检查有异常、积压或未完成",
            **{k: v for k, v in changes.items() if k != "status"},
        )
    )
    returns = inspect_stock_returns()
    checks.append(
        check(
            "calculations.stock_returns",
            "股票池5日/20日收益复算",
            "计算一致性",
            str(returns["status"]),
            "已复算本轮可用收益" if returns["status"] == "healthy" else "收益复算异常或未完成",
            **{k: v for k, v in returns.items() if k != "status"},
        )
    )
    try:
        full = read_full_report()
    except (OSError, ValueError):
        full = None
    if full and Path(full.get("source", "")).resolve() != database_path().resolve():
        full = None
    baseline = full if full and full.get("complete") else (full or {}).get("lastComplete")
    if baseline and Path(baseline.get("source", "")).resolve() != database_path().resolve():
        baseline = None
    full_status = (full or {}).get("status", "warning")
    if full_status == "running":
        full_status = "warning"
    if baseline and baseline.get("status") == "error" and not (full or {}).get("complete"):
        full_status = "error"
    if baseline and (age_seconds(baseline.get("finishedAt"), now) or 0) > 8 * 86400:
        full_status = "warning" if full_status != "error" else "error"
    invalid = (full or {}).get("invalidRows") or {}
    full_message = "尚未完成本轮全量副本核对"
    if full and full.get("complete"):
        full_message = f"副本核对完成，共 {full.get('checkedRows', 0):,} 条"
        archive = full.get("sourceArchiveCheck") or {}
        if archive.get("status") in {"warning", "error"}:
            full_message += "。A股来源归档：" + archive.get("message", "待核对")
        if invalid:
            full_message += "，字段异常 " + "、".join(f"{k} {n} 条" for k, n in invalid.items())
            samples = full.get("samples") or []
            if (
                samples
                and len(samples) == sum(invalid.values())
                and all(
                    s.get("problem") == "nonpositive_usd_spot_close"
                    and s.get("entity") == samples[0].get("entity")
                    for s in samples
                )
            ):
                days = [s["date"] for s in samples]
                full_message += (
                    f"。{samples[0]['entity']} 在 {min(days)} 至 {max(days)} 存在非正现货价"
                )
    checks.append(
        check(
            "history.full",
            "历史全量副本核对",
            "历史核对",
            full_status,
            full_message,
            report=full,
            observedAt=(baseline or {}).get("snapshotAt"),
            fetched=(full or {}).get("finishedAt"),
            independentSourceValuesVerified=False,
            originalDatabasePhysicalIntegrityVerified=False,
        )
    )
    if full and full.get("complete") and full_status == "warning" and not invalid:
        local = next((c for c in checks if c["key"] == "a_share.archive"), None)
        source = (full.get("sourceArchiveCheck") or {}).get("evidence", {})
        examples = source.get("conflictExamples") or []
        elapsed = age_seconds(full.get("finishedAt"), now)
        if (
            local
            and local["status"] == "warning"
            and examples
            and len(examples) == source.get("unresolvedDifferences")
            and all(e.get("key") and e.get("values") for e in examples)
            and all(
                source.get(k) == local["evidence"].get(k)
                for k in (
                    "conflicts",
                    "unresolvedDifferences",
                    "conflictExamples",
                    "missingMarkets",
                    "missingPrices",
                )
            )
            and not source.get("missingMarkets")
            and not source.get("missingPrices")
            and elapsed is not None
            and 0 <= elapsed <= 8 * 86400
        ):
            for item in (local, checks[-1]):
                item["evidence"].update(
                    issueKey="archive.conflict." + ",".join(e["key"] for e in examples),
                    issueName="A股来源归档与全量副本核对",
                    unresolvedDifferences=len(examples),
                )
    for key, field in [("integrity", "integrity"), ("foreign_keys", "foreignKeyViolations")]:
        evidence = (baseline or {}).get(field)
        healthy = evidence == [["ok"]] if key == "integrity" else evidence == []
        structure_status = (
            "error"
            if evidence is not None and not healthy
            else "healthy"
            if healthy
            and baseline
            and (age_seconds(baseline.get("finishedAt"), now) or 0) <= 8 * 86400
            else "warning"
        )
        checks.append(
            check(
                "database." + key,
                "研究副本结构 · " + key,
                "平台数据库",
                structure_status,
                "副本结构检查通过" if healthy else "副本结构检查未通过或未完成",
                evidence=evidence,
                observedAt=(baseline or {}).get("snapshotAt"),
                fetched=(baseline or {}).get("finishedAt"),
                snapshotAt=(baseline or {}).get("snapshotAt"),
            )
        )
    return persist_report(checks, now)


def read_report(*, summary_only=False):
    with read_only_connection() as db:
        row = db.execute(
            "SELECT report_json FROM data_audit_runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
        alerts = (
            []
            if summary_only
            else [
                dict(r)
                for r in db.execute(
                    "SELECT id,subject_id,message,severity,status,first_seen_at,last_seen_at,"
                    "occurrence_count,resolution_reason,closed_at "
                    "FROM operational_alerts WHERE category='data_audit' "
                    "ORDER BY CASE WHEN status='closed' THEN closed_at "
                    "ELSE last_seen_at END DESC,id"
                )
            ]
        )
    report: dict[str, Any] = (
        decode_report(row[0]) if row else dict(checkedAt=None, checks=[], summary={})
    )
    age = age_seconds(report["checkedAt"], datetime.now(UTC))
    # Preserve each dataset's acknowledgement and recovery history. Collapse only
    # the presentation of a shared cause, before applying the recent-alert limit.
    issues = {
        c["key"]: c["evidence"].get("issueKey", c["key"])
        for c in report["checks"]
        if c["status"] in {"error", "warning"}
    }
    report["issueCount"] = len(set(issues.values()))
    priority_issues: dict[str, set[str]] = {}
    for item in report["checks"]:
        if item["key"] in issues:
            priority_issues.setdefault(data_priority(item), set()).add(issues[item["key"]])
    priority = min(priority_issues, default=None)
    report["highestIssuePriority"] = priority
    report["highestIssueCount"] = len(priority_issues[priority]) if priority else 0
    if summary_only:
        return {
            "checkedAt": report["checkedAt"],
            "summary": report["summary"],
            "issueCount": report["issueCount"],
            "highestIssuePriority": priority,
            "highestIssueCount": report["highestIssueCount"],
            "monitorStale": age is None or age > INTERVAL * 3,
        }
    for item in report["checks"]:
        item["dataPriority"] = data_priority(item)
        item["triage"] = triage(item, item["dataPriority"])
        if kind := notice_kind(item):
            item["evidence"]["noticeKind"] = kind
    by_key = {c["key"]: c for c in report["checks"]}
    grouped = {}
    for alert in alerts:
        subject = alert["subject_id"]
        issue = issues.get(subject, subject) if alert["status"] != "closed" else subject
        bucket = (issue, alert["status"], alert["severity"])
        if bucket not in grouped:
            grouped[bucket] = {**alert, "affected": 1}
        else:
            first = grouped[bucket]
            first["affected"] += 1
            first["occurrence_count"] = max(first["occurrence_count"], alert["occurrence_count"])
            first["first_seen_at"] = min(first["first_seen_at"], alert["first_seen_at"])
            if subject in by_key and issue != subject:
                first["message"] = (
                    by_key[subject]["evidence"]["issueName"] + " · " + by_key[subject]["message"]
                )

    # Sort shared audit timestamps by impact before limiting the display.
    def priority(alert):
        closed = alert["status"] == "closed"
        stamp = alert["closed_at"] if closed else alert["last_seen_at"]
        return stamp or "", alert["severity"] == "critical", alert["affected"]

    latest = sorted(grouped.values(), key=priority, reverse=True)[:100]
    report.update(monitorStale=age is None or age > INTERVAL * 3, alerts=latest)
    return report


def ensure_alert_schema():
    with connection() as db:
        db.executescript(ALERT_SCHEMA)


def _startup_audit_delay(now: datetime) -> float:
    # Preserve the persisted five-minute cadence across restarts and give the
    # API time to serve its first requests when the report is already due.
    try:
        with read_only_connection(timeout=0.075) as db:
            latest = db.execute(
                "SELECT checked_at FROM data_audit_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
    except sqlite3.OperationalError:
        return 15
    age = age_seconds(latest[0], now) if latest else None
    return max(15, INTERVAL - age) if age is not None else 15


@asynccontextmanager
async def lifespan(_):
    await asyncio.to_thread(ensure_alert_schema)

    async def monitor():
        await asyncio.sleep(await asyncio.to_thread(_startup_audit_delay, datetime.now(UTC)))
        while True:
            try:
                monitor_health.begin("data_audit")
                if get_settings().research_refresh_enabled:
                    try:
                        await asyncio.to_thread(refresh_calendar)
                    except Exception:
                        LOG.warning(
                            "Independent calendar refresh failed; audit reports coverage explicitly"
                        )
                await asyncio.to_thread(run_audit)
                from app.data_audit_history import launch_full_audit_if_due

                await asyncio.to_thread(launch_full_audit_if_due, datetime.now(UTC))
                if get_settings().strategy_research_enabled:
                    from app.storage_inventory import launch_if_due

                    try:
                        await asyncio.to_thread(launch_if_due)
                    except OSError:
                        LOG.exception("Storage inventory unavailable")
                monitor_health.finish("data_audit")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOG.exception("Data audit persistence failed")
                monitor_health.finish("data_audit", type(exc).__name__)
            await asyncio.sleep(INTERVAL)

    task = asyncio.create_task(monitor())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


router = APIRouter(
    prefix="/api/v1/risk/data-audit",
    tags=["data-audit"],
    dependencies=[Depends(require_permission("risk.read"))],
)


@router.get("")
def data_audit_report(summary_only: bool = False):
    return JSONResponse(
        content=read_report(summary_only=summary_only), headers={"Cache-Control": "no-store"}
    )


@router.get("/storage", dependencies=[Depends(require_permission("system.read"))])
def storage_inventory():
    from app.storage_inventory import current_inventory

    return JSONResponse(content=current_inventory(), headers={"Cache-Control": "no-store"})
