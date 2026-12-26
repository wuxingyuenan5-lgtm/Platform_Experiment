"""Evidence needed to retire an obsolete monitor, without asserting data recovery."""

import json
import math
import re
from datetime import date, datetime

from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError


def notice_kind(item):
    """Expose evidence-backed notices separately from other informational checks."""
    ev = item["evidence"]
    if item["status"] != "info" or ev.get("reviewPending"):
        return None
    reason, key = ev.get("reason"), item["key"]
    if ev.get("marketStatus") == "closed" and ev.get("marketObservedAt"):
        if reason == "mt5_market_closed" and key.startswith("source.mt5"):
            return "休市待校时"
        if reason == "mt5_closed_bar_pending" and key == "artifact.commodity.xauusd_daily_close":
            return "休市待收盘确认"
    if reason == "historical_gap" and key in {
        "history.coverage.macro",
        "history.coverage.crypto",
        "history.coverage.commodity",
        "crypto.coverage.iv",
        "crypto.coverage.gaps",
    }:
        return "历史缺口"
    if reason == "verified_alternate_close" and key.startswith("etf.broad.member."):
        return "收盘已核验"
    if reason == "verified_closed_minutes" and key == "etf.minutes":
        return "收市后提示"
    if ev.get("disclosureJob") and ev.get("sourceCheckedAt") and key.startswith("artifact."):
        if reason == "source_value_missing":
            return "来源待报"
        if reason == "publication_lag":
            return "披露时差"
    return None


def information_resolution(item, previous_json):
    """Resolve only the specific condition that originally opened this alert."""
    if item["status"] != "info" or not previous_json:
        return None
    key, ev = item["key"], item["evidence"]
    if ev.get("reviewPending"):
        return None
    if key.startswith("account.") and ev.get("reason") == "account_sync_paused":
        return "账户已暂停定时同步，保留原故障记录"
    if ev.get("reason") in {"historical_archive", "fixed_rate_series_ended"}:
        return "归档，不再按日更新"
    try:
        previous = json.loads(previous_json)
        if not isinstance(previous, dict):
            return None
        if kind := notice_kind(item):
            if ev.get("reason") == "mt5_market_closed":
                if previous.get("sourceStatus") != ev.get("sourceStatus") or previous.get(
                    "sourceStatus"
                ) not in {
                    "waiting_utc_reference",
                    "waiting_native_clock",
                    "calibrating",
                    "received",
                }:
                    return None
            if ev.get("reason") == "mt5_closed_bar_pending" and (
                previous.get("reason") != "past_due"
                or previous.get("source") != ev.get("source")
                or previous.get("sourceDate") != ev.get("sourceDate")
            ):
                return None
            if previous.get("source") and previous["source"] != ev.get("source"):
                # An SSE review changes the displayed source. Only close the
                # exact discrepancy tied to the original Tencent receipt.
                if not (
                    key.startswith("etf.broad.member.")
                    and ev.get("reason") == "verified_alternate_close"
                    and previous.get("reason") == "daily_minute_turnover_mismatch"
                    and ev.get("source") == "上海证券交易所 / 腾讯行情"
                    and set(ev.get("exchangeSha256") or {}) == {"dayk", "line", "snap"}
                    and all(
                        ev.get(field) and ev[field] == previous.get(field)
                        for field in ("code", "sourceDate", "sourceSha256", "dailyAmountYuan")
                    )
                    and ev["minuteAmountYuan"] == ev["dailyAmountYuan"]
                    and ev["originalMinuteAmountYuan"] == previous["minuteAmountYuan"]
                    and ev["originalMinuteSourceUrl"] == previous["minuteSourceUrl"]
                ):
                    return None
            if previous.get("sourceDate") and (
                date.fromisoformat(ev["sourceDate"]) < date.fromisoformat(previous["sourceDate"])
            ):
                return None
            if previous.get("sourceSeriesId") and previous["sourceSeriesId"] != ev.get(
                "sourceSeriesId"
            ):
                return None
            return "转为提示 · " + kind
        if key in {"source.history:mt5", "source.mt5:recovery"}:
            if (
                previous.get("sourceStatus") == "backfilling"
                and ev.get("sourceStatus") == "range_scanned"
                and datetime.fromisoformat(ev["through"]).tzinfo is not None
            ):
                return "历史窗口扫描已完成，实时报价另行核对"
            return None
        if key.startswith("history.") and ev.get("reason") == "historical_dataset":
            if (
                previous.get("dataset") == ev.get("dataset") == key.removeprefix("history.")
                and date.fromisoformat(ev["end"]) >= date.fromisoformat(previous["end"])
                and not previous.get("reason")
            ):
                return "已核实历史归档范围，不要求日更"
            return None
        if date.fromisoformat(ev["sourceDate"]) < date.fromisoformat(previous["sourceDate"]):
            return None
        if ev.get("reason") in {"closed_cycle", "archived_contract"} and (
            previous.get("daysPastExpected") or previous.get("deadlineHours")
        ):
            return "该周期或合约已结束，保留最后观测"
        if ev.get("expectedDate") or not ev.get("lastSuccessAt"):
            return None
        retrieved = datetime.fromisoformat(ev["lastSuccessAt"])
        if retrieved.tzinfo is None:
            return None
        if (
            ev.get("frequency") == previous.get("frequency") == "disclosure_balance"
            and "treasuryHoldingsHistory" in ev.get("dashboardGroups", [])
            and ev.get("source") == "CoinGecko"
            and previous.get("deadlineHours")
            and not previous.get("reason")
            and retrieved >= datetime.fromisoformat(previous["lastSuccessAt"])
        ):
            return "持仓历史按披露日更新，原固定小时超时规则不适用"
        if (
            previous.get("reason") == "source_stale"
            and ev.get("source")
            and previous.get("source") == ev["source"]
            and ev.get("frequency") in {"irregular", "meeting"}
            and ev.get("frequency") == previous.get("frequency")
            and retrieved > datetime.fromisoformat(previous["retrievedAt"])
        ):
            return "同源已重新采集，继续按事件监控"
    except (KeyError, TypeError, ValueError):
        return None
    return None


def _archived_source(sid, observed, current):
    """Only accept the original series and its last real disclosure."""
    if re.fullmatch(r"eth_reserve_cm[a-z0-9]{23}", sid):
        source, flag = "Strategic ETH Reserve", "source_discontinued"
        note = "原 ETH 持仓样本已停更，保留历史；CoinStats 单独采集"
        if not any(
            key.startswith("artifact.crypto.eth_reserve_coinstats_")
            and row["evidence"].get("source") == "CoinStats"
            and "ethReserves" in row["evidence"].get("dashboardGroups", [])
            for key, row in current.items()
        ):
            return None
    elif re.fullmatch(r"btc_addresses_(humpback|whale|shark|fish|crab|shrimp)", sid):
        source, flag = "BGeometrics", "upstream_empty_table"
        note = "原 BTC 地址数量已归档，现有地址余额按独立来源统计"
        active = current.get("artifact.crypto." + sid.replace("addresses", "address_balance"))
        if not active or active["evidence"].get("source") != "ChainQuery":
            return None
    elif re.fullmatch(r"btc_treasury_coinstats_[a-z0-9_]+_history", sid):
        source, flag = "CoinGecko", "coinstats_upstream_reported_balances"
        note = "已退出当前持仓样本，保留原披露历史"
        members = read_local_json("public/v1/crypto/collections/treasuries.json")["seriesIds"]
        if not isinstance(members, list) or not members or sid.removesuffix("_history") in members:
            return None
        if any("artifact.crypto." + member not in current for member in members):
            return None
    else:
        return None
    doc = read_local_json(f"public/v1/crypto/series/{sid}.json")
    last = doc["observations"][-1]
    if (
        doc["seriesId"] == sid
        and doc["source"] == source
        and flag in doc["qualityFlags"]
        and date.fromisoformat(observed).isoformat() == doc["observationDate"] == last["date"]
        and type(last["value"]) in (float, int)
        and math.isfinite(last["value"])
    ):
        return note, {"source": source, "sourceDate": observed, "collectionTask": "历史或参考数据"}
    return None


def retirement(item, current):
    """Absence alone, a failed scan, or a similar name must not clear an alert."""
    key = item["key"]
    if key in current:
        return None
    if re.fullmatch(
        r"source.bybit:(linear:orderbook\.50\.(BTC|XAUT)|spot:orderbook\.50\.BTC)USDT", key
    ):
        active = key.replace("orderbook.50.", "orderbook.1.")
        message = "已停订旧 50 档，当前仅监控最优一档，不替代历史深度"
        expected = "received"
    elif re.fullmatch(r"source.history:spot:(BTC|ETH)USDT:trade:1d:1d", key):
        active = key.removesuffix(":1d")
        message = "重复日线检查标识已停用，按单一日线游标核对"
        expected = "up_to_date"
    elif key == "artifact.macro.vix":
        active = "artifact.macro.cboe_vix_close"
        ev = current.get(active, {}).get("evidence", {})
        if ev.get("referenceSeries") == "FRED VIXCLS" and ev.get("comparedDays"):
            return "原 VIX 展示项已移入 Cboe 同日核对，独立保留 FRED 原值", {
                "currentCheck": active,
                "source": "fred",
                "comparedDays": ev["comparedDays"],
                "sourceDate": ev.get("comparisonEnd"),
            }
        return None
    elif key == "artifact.crypto.cn_usdcnh_choice":
        active = "artifact.macro.cn_usdcnh_choice"
        ev = current.get(active, {}).get("evidence", {})
        if (
            current.get("artifact.crypto", {}).get("status") == "healthy"
            and ev.get("source") == "Choice EDB"
            and ev.get("sourceSeriesId") == "EMM00618963"
            and "cnFx" in ev.get("dashboardGroups", [])
        ):
            return "Choice 离岸人民币已由宏观外汇页独立监控，沿用该项实际状态", {
                "currentCheck": active,
                "source": "Choice EDB",
                "sourceSeriesId": "EMM00618963",
                "sourceDate": item["evidence"].get("sourceDate"),
            }
        return None
    elif (
        key.startswith("artifact.crypto.")
        and current.get("artifact.crypto", {}).get("status") == "healthy"
    ):
        try:
            return _archived_source(
                key.split(".", 2)[2], item["evidence"].get("sourceDate"), current
            )
        except (ResearchProviderError, KeyError, TypeError, ValueError, IndexError, OverflowError):
            return None
    else:
        return None
    peer = current.get(active)
    if peer and peer["status"] == "healthy" and peer["evidence"].get("sourceStatus") == expected:
        return message, {
            "currentCheck": active,
            "lastSuccessAt": item["evidence"].get("lastSuccessAt"),
        }
    return None
