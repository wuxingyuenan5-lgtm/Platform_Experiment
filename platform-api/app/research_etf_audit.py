"""Read the producer's compact ETF evidence, without fetching or scanning history."""

import re
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from app.research_etf_cumulative import MINUTES, SLOTS, YI, day_curve
from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError

_CHINA = ZoneInfo("Asia/Shanghai")
_SLOTS = frozenset(MINUTES)
_REQUIRED = _SLOTS - {"14:58", "14:59"}


def _closed_amount(minutes, symbol, day):
    """Check the actual archived slots, including the optional auction minutes."""
    coverage = minutes["minuteCoverage"][symbol]
    rows = minutes["data"]["klines"][symbol]
    interval = coverage.get("intervalMinutes", 1)
    required = set(SLOTS) if interval == 5 else _REQUIRED
    if (
        coverage["date"] != day
        or coverage["through"] != "15:00"
        or coverage["missingTimes"] != []
        or coverage["covered"] != coverage["expected"]
        or coverage["expected"] != len(required)
        or not coverage["sourceUrl"]
        or not rows
        or rows[-1]["day"] != day + " 15:00:00"
    ):
        return None
    slots = {
        row["day"][11:16] for row in rows if row["day"] == day + " " + row["day"][11:16] + ":00"
    }
    if len(slots) != len(rows) or not required <= slots <= (required if interval == 5 else _SLOTS):
        return None
    curve = day_curve(rows, day, interval)
    return curve[-1] * YI if curve else None


def _alternate_close_checks(members, minutes, expected, now):
    """Verify one original quote receipt against the already loaded minute basket."""
    from app.research_etf_native import (
        _QUOTE_LINES,
        DAILY_MARKET,
        TENCENT_DAILY_QUOTE,
        _tencent_close,
    )
    from app.research_etf_observation import LIVE_SYMBOLS

    if not minutes or not expected or minutes.get("observationTime") != expected + " 15:00:00":
        return {}
    stamp = minutes.get("retrievedAt")
    url = TENCENT_DAILY_QUOTE + ",".join(LIVE_SYMBOLS)
    candidates = {
        m["code"]: m["sourceSha256"]
        for m in members
        if m.get("sourceError")
        and m.get("primarySourceUrl") == DAILY_MARKET
        and m.get("sourceUrl") == url
        and m.get("sourceRetrievedAt") == stamp
        and re.fullmatch("[0-9a-f]{64}", str(m.get("sourceSha256")))
    }
    if len(set(candidates.values())) != 1:
        return {}
    digest = next(iter(candidates.values()))
    try:
        receipt = read_local_json(f"raw/research/etf-observation/quotes/{digest}.json")
        retrieved = datetime.fromisoformat(stamp)
        lines = _QUOTE_LINES.findall(receipt["body"])
        if (
            minutes.get("status") not in {"ready", "stale", "partial"}
            or minutes.get("observationDate") != expected
            or minutes.get("quoteSha256", digest) != digest
            or receipt["sourceUrl"] != url
            or receipt["observedAt"] != stamp
            or receipt["sha256"] != digest
            or receipt["encoding"] != "gbk"
            or sha256(receipt["body"].encode("gbk")).hexdigest() != digest
            or retrieved.tzinfo is None
            or retrieved > now
            or len(lines) != len(LIVE_SYMBOLS)
            or {s for s, _ in lines} != set(LIVE_SYMBOLS)
        ):
            return {}
    except (ResearchProviderError, KeyError, TypeError, ValueError):
        return {}
    from app.research_etf_sse import matches, verified_sessions

    exchange = None
    checked = {}
    for symbol, raw in lines:
        code = symbol[2:]
        if code not in candidates or symbol not in LIVE_SYMBOLS[1:]:
            continue
        quote = _tencent_close(symbol, raw, expected)
        if not quote or datetime.fromisoformat(quote["quoteObservedAt"]) > retrieved:
            continue
        try:
            total = _closed_amount(minutes, symbol, expected)
            daily = Decimal(quote["amount"])
            if total is None or daily <= 0:
                continue
            close = minutes["data"]["klines"][symbol][-1]["close"]
            if Decimal(str(close)) != Decimal(quote["close"]):
                continue
            difference = abs(total - daily) / daily
        except (InvalidOperation, KeyError, TypeError, ValueError):
            continue
        checked[code] = {
            "reason": "verified_alternate_close"
            if difference <= Decimal("0.001")
            else "daily_minute_turnover_mismatch",
            "dailyAmountYuan": str(daily),
            "minuteAmountYuan": format(total.normalize(), "f"),
            "relativeDifference": str(difference),
            "minuteSourceUrl": minutes["minuteCoverage"][symbol]["sourceUrl"],
        }
        if checked[code]["reason"] == "daily_minute_turnover_mismatch":
            if exchange is None:
                exchange = verified_sessions(expected, now)
            session = exchange.get(symbol)
            if matches(session, quote):
                checked[code].update(
                    reason="verified_alternate_close",
                    source="上海证券交易所 / 腾讯行情",
                    originalMinuteAmountYuan=checked[code]["minuteAmountYuan"],
                    originalRelativeDifference=str(difference),
                    originalMinuteSourceUrl=checked[code]["minuteSourceUrl"],
                    minuteAmountYuan=str(session["amount"]),
                    relativeDifference="0",
                    minuteSourceUrl=session["url"],
                    exchangeCheckedAt=session["retrievedAt"],
                    exchangeSha256=session["hashes"],
                    exchangeVolume=session["volume"],
                )
    return checked


def broad_etf_checks(document, now, sessions, *, minutes=None):
    from app.data_audit import check, freshness

    group = "ETF数据"
    codes = document.get("catalogCodes", [])
    members = document.get("members", [])
    local = now.astimezone(ZoneInfo("Asia/Shanghai"))
    today = local.date().isoformat()
    due = [
        day for day in sessions if day < today or (day == today and local.time() >= time(15, 10))
    ]
    expected = max(due, default=None)
    valid_catalog = (
        bool(codes)
        and len(codes) == len(set(codes))
        and sorted(codes) == sorted(m["code"] for m in members)
        and not document.get("missingRegisteredCodes")
    )
    result = [
        freshness(
            "etf.broad.producer",
            "宽基ETF生产与目录",
            group,
            document.get("updatedAt"),
            6,
            now,
            sourceDate=document.get("sourceDate"),
            expectedDate=expected,
            members=len(codes),
            missingRegisteredCodes=document.get("missingRegisteredCodes", []),
        )
    ]
    if not valid_catalog:
        result[0].update(status="error", message="宽基目录与成员证据不一致或为空")
    elif expected is None:
        result[0].update(status="warning", message="交易日历不可用，无法验证ETF应更新日期")
    verified = (
        _alternate_close_checks(members, minutes, expected, now)
        if valid_catalog and document.get("sourceDate") == expected
        else {}
    )
    for member in members:
        source_error = member.get("sourceError")
        cached = (
            expected is not None
            and member.get("expectedDate") == expected
            and member.get("sourceDate") == expected
            and member.get("turnoverReady")
            and member.get("flowReady")
        )
        ready = cached and not source_error
        result.append(
            check(
                "etf.broad.member." + member["code"],
                member["code"] + " · " + member["name"],
                group,
                "healthy" if ready else "warning",
                "当日成交额与净申购输入齐备"
                if ready
                else "行情源请求失败，已保留当日完整输入"
                if cached and source_error
                else "成员输入缺失、滞后或采集异常",
                **{k: v for k, v in member.items() if k not in {"missingDates", "name"}},
                auditExpectedDate=expected,
                lastSuccessAt=member.get("sourceRetrievedAt"),
            )
        )
        comparison = verified.get(member["code"])
        if cached and comparison:
            result[-1]["evidence"].update(comparison)
            if comparison["reason"] == "verified_alternate_close":
                result[-1].update(
                    status="info",
                    message=(
                        f"{expected} 上交所日线、快照和截至 15:00 的分钟成交额均与腾讯一致，"
                        f"原分钟汇总差异 {Decimal(comparison['originalRelativeDifference']):.4%}"
                        if comparison.get("exchangeSha256")
                        else "东方财富请求失败，腾讯收盘与同日分钟成交额核对通过"
                    ),
                )
            else:
                daily = Decimal(comparison["dailyAmountYuan"])
                minute = Decimal(comparison["minuteAmountYuan"])
                delta = Decimal(comparison["relativeDifference"])
                direction = "低于" if minute < daily else "高于"
                difference = f"{delta:.4%}" if delta >= Decimal("0.0010005") else "超过 0.1%"
                result[-1]["message"] = (
                    f"{expected} 新浪分钟成交额合计{direction}腾讯收盘成交额 {difference}，待核实"
                )
                result[-1]["evidence"]["source"] = "腾讯行情 / 新浪财经"
        host = urlsplit(member.get("primarySourceUrl") or member.get("sourceUrl") or "").hostname
        if host:
            result[-1]["evidence"].setdefault("source", host)
            if (
                source_error
                and cached
                and (not comparison or comparison["reason"] == "verified_alternate_close")
            ):
                signature = sha256(f"{host}|{source_error}|{expected}".encode()).hexdigest()[:16]
                result[-1]["evidence"].update(
                    issueKey="etf.quotes." + signature,
                    issueName=f"宽基 ETF 行情采集 · {host}",
                )
    gaps = {m["code"]: m["missingDates"] for m in members if m.get("missingDates")}
    result.append(
        check(
            "etf.broad.history",
            "宽基ETF历史完整性",
            group,
            "warning" if gaps else "healthy",
            "历史缺失成员需维护" if gaps else "已登记历史的应交易成员成交额齐备",
            sourceDate=document.get("sourceDate"),
            rows=document.get("historyDates"),
            partialDates=document.get("partialDates"),
            missingInputs=document.get("missingInputs"),
            missingByFund=gaps,
        )
    )
    return result


def _verified_closed_minutes(document, expected, local, sessions, symbols):
    if document.get("observationTime") != expected + " 15:00:00" or document.get("error") not in {
        "RemoteProtocolError",
        "ReadTimeout",
        "ConnectTimeout",
        "ReadError",
        "ConnectError",
    }:
        return False

    def after_close(stamp):
        day = stamp.date().isoformat()
        if day == expected:
            return stamp.time() > time(15, 10)
        return day not in sessions and (stamp.weekday() >= 5 or day <= max(sessions))

    try:
        retrieved = datetime.fromisoformat(document["retrievedAt"])
        attempted = datetime.fromisoformat(document["attemptedAt"])
        close = datetime.fromisoformat(document["observationTime"]).replace(tzinfo=_CHINA)
        return (
            close <= retrieved < attempted <= local
            and after_close(attempted.astimezone(_CHINA))
            and after_close(local)
            and all(_closed_amount(document, s, expected) is not None for s in symbols)
        )
    except (KeyError, TypeError, ValueError):
        return False


def minute_etf_check(document, now, sessions):
    from app.data_audit import check
    from app.research_etf_observation import LIVE_SYMBOLS

    local = now.astimezone(ZoneInfo("Asia/Shanghai"))
    today = local.date().isoformat()
    due = [d for d in sessions if d < today or (d == today and local.time() >= time(9, 35))]
    expected = max(due, default=None)
    coverage = document.get("minuteCoverage", {})
    gaps = {s: c["missingTimes"] for s, c in coverage.items() if c.get("missingTimes")}
    ready = (
        expected is not None
        and document.get("status") == "ready"
        and document.get("observationDate") == expected
        and set(coverage) == set(LIVE_SYMBOLS)
        and not gaps
        and all(c.get("date") == expected for c in coverage.values())
    )
    stamp = document.get("observationTime")
    age = None
    try:
        observed = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").replace(tzinfo=local.tzinfo)
        age = (local - observed).total_seconds()
        trading = today in sessions and (
            time(9, 35) <= local.time() <= time(11, 35)
            or time(13, 5) <= local.time() <= time(15, 10)
        )
        tolerance = 600 if coverage and all(
            c.get("intervalMinutes") == 5 for c in coverage.values()
        ) else 300
        if (trading and age > tolerance) or age < -300:
            ready = False
    except (ValueError, TypeError):
        ready = False
    if expected and (expected < today or local.time() >= time(15, 10)):
        ready = ready and all(c.get("through") == "15:00" for c in coverage.values())
    retained_complete = (
        document.get("status") == "stale"
        and expected is not None
        and document.get("observationDate") == expected
        and set(coverage) == set(LIVE_SYMBOLS)
        and not gaps
        and (expected < today or local.time() >= time(15, 10))
        and all(
            c.get("date") == expected and c.get("through") == "15:00" for c in coverage.values()
        )
    )
    verified = retained_complete and _verified_closed_minutes(
        document, expected, local, sessions, LIVE_SYMBOLS
    )
    return check(
        "etf.minutes",
        "25只ETF分钟与累计成交额",
        "ETF数据",
        "healthy" if ready else "info" if verified else "warning",
        "分钟输入齐备"
        if ready
        else "收盘分钟完整，休市期间请求失败，保留原始记录"
        if verified
        else "最近收盘分钟完整，最新请求未成功"
        if retained_complete
        else "分钟输入有缺口、日期滞后或采集异常",
        retainedComplete=retained_complete,
        **({"reason": "verified_closed_minutes"} if verified else {}),
        lastAttemptAt=document.get("attemptedAt"),
        sourceError=document.get("error"),
        sourceDate=document.get("observationDate"),
        expectedDate=expected,
        lastSuccessAt=document.get("retrievedAt"),
        observationTime=stamp,
        ageSeconds=age,
        missingByFund=gaps,
        members=len(coverage),
        recoveredFunds=[s for s, c in coverage.items() if c.get("recovered")],
    )
