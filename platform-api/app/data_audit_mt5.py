"""Explain a confirmed session closure without certifying a quote or a clock."""

import gzip
import hashlib
import json
import re
import sqlite3
import zlib
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.data_audit_mt5_repository import latest_mt5_session
from app.research_local_data import hedge_board_data_root, read_local_json
from app.research_provider_errors import ResearchProviderError

_WAITING = {
    "mt5": "waiting_utc_reference",
    "mt5:XAUUSD": "waiting_native_clock",
    "mt5:clock": "calibrating",
}
_CLOSED = "mt5_market_closed"
_QUERY = "source.mt5:clock_query"
_SOURCE = "MT5 · Bybit-Live-2 · XAUUSD+"
_BAD_EVIDENCE = (KeyError, TypeError, ValueError, AttributeError, OverflowError)


def _stamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("timestamp must include its offset")
    return stamp.astimezone(UTC)


def _fresh(value, now, seconds):
    # inspect_runtime timestamps the scan before reading the five-second endpoint.
    return -5 <= (now - _stamp(value)).total_seconds() <= seconds


def _closed_session(capture, now):
    sources = capture["sources"]
    bybit, clock = sources["bybit:clock"], sources["mt5:clock"]
    calibration = capture["clockCalibration"]
    if not (
        capture["status"] == "collecting"
        and not capture["error"]
        and capture["dropped"] == 0
        and capture["recoveryGaps"] == []
        and _fresh(capture["lastDurableAt"], now, 120)
        and bybit["status"] == "interval_measured"
        and bybit["methodVersion"] == "bybit-clock-interval.v1"
        and bybit["collectorSessionId"] == capture["sessionId"]
        and bybit["eventId"] == calibration["bybit"]["eventId"]
        and bybit["maxAgeNs"] == "120000000000"
        and _fresh(bybit["lastReceivedAt"], now, 120)
        and _fresh(clock["lastReceivedAt"], now, 30)
        and clock["evidence"] is None
        and calibration["mt5"] == "unverified"
    ):
        return None
    for name, expected in _WAITING.items():
        source = sources[name]
        if (
            source["status"] != expected
            or source.get("reason")
            or source.get("error")
            or source.get("marketStatus") not in (None, "closed")
            or source.get("nativeSymbol") not in (None, "XAUUSD+")
        ):
            return None
    query = sources.get("mt5:clock_query")
    if query is not None and (
        query["status"] != "received"
        or query.get("reason")
        or query.get("error")
        or query.get("marketStatus") not in (None, "closed")
        or query.get("nativeSymbol") not in (None, "XAUUSD+")
    ):
        return None
    session = latest_mt5_session()
    if session and (
        session["status"] == session["venue_status"] == "available"
        and session["right_venue_code"] == session["venue"] == "mt5"
        and session["right_symbol"] == session["symbol"] == "XAUUSD+"
        and session["zone"] == "Bybit/MT5"
        and session["market"] == "closed"
        and session["block"] == session["exit_block"] == _CLOSED
        and session["can_open"] == session["can_close"] == session["can_exit"] == "false"
        and _stamp(session["observed_at"]) == _stamp(session["snapshot_time"])
        and all(_fresh(session[k], now, 120) for k in ("observed_at", "created_at", "venue_time"))
    ):
        return dict(
            marketStatus="closed",
            marketObservedAt=session["observed_at"],
            marketSymbol=session["symbol"],
            tradingTimezone=session["zone"],
            nativeQuoteLabel=session["native_time"],
            utcReferenceAt=bybit["lastReceivedAt"],
            calibrationCheckedAt=clock["lastReceivedAt"],
        )
    return None


def classify_mt5_session(checks, capture, now):
    """Only update the exact waiting triplet. Other failed sources stay actionable."""
    current = {row["key"]: row for row in checks}
    try:
        waiting = [current["source." + key] for key in _WAITING]
        if any(
            row["status"] != "warning" or row["evidence"]["sourceStatus"] != status
            for row, status in zip(waiting, _WAITING.values(), strict=True)
        ):
            return
        session = _closed_session(capture, now)
    except (*_BAD_EVIDENCE, sqlite3.Error, OSError):
        return  # No independent confirmation. Keep the original warnings.
    if not session:
        return
    for row in waiting:
        row.update(status="info", message="黄金休市，等待开市后用新报价校准 MT5 时钟")
        row["evidence"].update(
            reason=_CLOSED,
            scope="mt5_session",
            **session,
            detail="UTC 参考仍在更新。休市期间缺少连续新报价，原生时钟尚未校准。",
        )
    if _QUERY in current and (item := retained_mt5_query(current[_QUERY], current, now)):
        current[_QUERY].update(item)


def retained_mt5_query(item, current, now):
    """Carry a prior successful query only while fresh closure evidence persists."""
    if item["key"] != _QUERY or item["status"] == "healthy":
        return None
    ev = item["evidence"]
    was_closed = ev.get("reason") == _CLOSED
    try:
        clock = current["source.mt5:clock"]["evidence"]
        recovery = current["source.mt5:recovery"]["evidence"]
        last = _stamp(ev["lastSuccessAt"])
        if (
            ev.get("sourceStatus") == "received"
            and ev.get("reason") in (None, _CLOSED)
            and not ev.get("error")
            and ev["deadlineHours"] == 0.25
            and recovery["sourceStatus"] == "range_scanned"
            and abs((last - _stamp(recovery["through"])).total_seconds()) <= 900
            and last < _stamp(clock["marketObservedAt"])
            and now - last > timedelta(minutes=15)
            and _fresh(ev["lastSuccessAt"], now, 3 * 86400)
            and last.date() == _stamp(clock["nativeQuoteLabel"]).date()
            and clock.get("reason") == _CLOSED
            and clock["marketStatus"] == "closed"
            and _fresh(clock["marketObservedAt"], now, 120)
        ):
            evidence = dict(
                ev,
                reason=_CLOSED,
                scope="mt5_session",
                marketStatus="closed",
                marketObservedAt=clock["marketObservedAt"],
                scannedThrough=recovery["through"],
                ageSeconds=(now - last).total_seconds(),
                detail="保留最近一次成功查询及历史扫描终点。休市期间没有新的时钟查询回执。",
            )
            evidence.pop("reviewPending", None)
            return dict(
                item,
                status="info",
                checkedAt=now.isoformat(),
                evidence=evidence,
                message="黄金休市，开市后复核 MT5 查询时钟",
            )
    except _BAD_EVIDENCE:
        pass
    if was_closed:
        return dict(
            item,
            status="warning",
            checkedAt=now.isoformat(),
            message="本轮缺少有效休市或时钟查询回执，需重新核对",
            evidence=dict(ev, reviewPending=True, reason=None, marketStatus=None),
        )
    return None


def _daily_receipt(ev, now):
    """The native D1 endpoint omits position 0 until the next session starts."""
    expected = date.fromisoformat(ev["expectedDate"])
    day = date.fromisoformat(ev["sourceDate"])
    retrieved = _stamp(ev["retrievedAt"])
    if not (
        ev.get("reason") == "past_due"
        and ev["closedOnly"] is True
        and ev["source"] == _SOURCE
        and ev["frequency"] == "daily_business_day"
        and expected.weekday() == 4
        and expected - day == timedelta(days=1)
        and expected < retrieved.date() <= expected + timedelta(days=2)
        and ev["lastSuccessAt"] == ev["retrievedAt"]
        # Six-hour collector cadence, with one hour for the containing batch.
        and timedelta() <= now - retrieved <= timedelta(hours=7)
    ):
        return None
    report = read_local_json("public/v1/research-refresh.json")
    series = read_local_json("public/v1/commodity/series/xauusd_daily_close.json")
    if not (
        [s["status"] for s in report["sources"] if s["source"] == "xauusd"] == ["ready"]
        and retrieved <= _stamp(report["retrievedAt"]) <= now
        and series["seriesId"] == "xauusd_daily_close"
        and series["status"] == "ready"
        and series["source"] == _SOURCE
        and series["unit"] == "USD/oz"
        and series["frequency"] == ev["frequency"]
        and series["timezone"] == "UTC"
        and series["observationDate"] == ev["sourceDate"]
        and series["retrievedAt"] == ev["retrievedAt"]
        and {"native_mt5_D1_close", "forming_bar_excluded", "bar_open_date_UTC"}
        <= set(series["qualityFlags"])
        and "upstream_refresh_failed" not in series["qualityFlags"]
    ):
        return None
    root = hedge_board_data_root() / "raw/research/xauusd_daily_close"
    metadata = max(root.glob("*.metadata.json"))
    info = json.loads(metadata.read_text(encoding="utf-8"))
    stamp = datetime.strptime(info["retrievedAt"], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
    sha = info["sha256"]
    if not (
        metadata.name == info["retrievedAt"] + ".metadata.json"
        and info["url"] == "http://127.0.0.1:8100/v1/market-data/xauusd-daily?count=10"
        and timedelta() <= retrieved - stamp <= timedelta(minutes=1)
        and info["encoding"] == "gzip"
        and re.fullmatch("[0-9a-f]{64}", sha)
    ):
        return None
    with gzip.open(root / "objects" / sha[:2] / (sha + ".json.gz")) as stream:
        raw = stream.read(65537)
    if len(raw) != info["bytes"] or len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != sha:
        return None
    bars = json.loads(raw)
    if not (
        bars["schemaVersion"] == "mt5-daily-bars.v1"
        and bars["timeframe"] == "D1"
        and bars["symbol"] == "XAUUSD+"
        and bars["server"] == "Bybit-Live-2"
        and bars["closedOnly"] is True
        and bars["startPosition"] == 1
        and len(bars["rows"]) == 10
    ):
        return None
    points = {}
    for row in bars["rows"]:
        key = datetime.fromtimestamp(int(row["time"]), UTC).date().isoformat()
        o, h, low, close = (Decimal(str(row[k])) for k in ("open", "high", "low", "close"))
        if key in points or not all(v.is_finite() for v in (o, h, low, close)):
            return None
        if not 0 < low <= min(o, close) <= max(o, close) <= h:
            return None
        points[key] = close
    tail = [(p["date"], Decimal(str(p["value"]))) for p in series["observations"][-10:]]
    if (
        sorted(points.items()) == tail
        and max(points) == ev["sourceDate"]
        and points[max(points)] == Decimal(str(series["latestValue"]))
    ):
        return {"receiptAt": stamp.isoformat(), "receiptSha256": sha}
    return None


def classify_mt5_daily(checks, now):
    current = {row["key"]: row for row in checks}
    item = current.get("artifact.commodity.xauusd_daily_close")
    if not item or item["status"] != "warning":
        return
    try:
        clock = current["source.mt5:clock"]["evidence"]
        if not (
            clock.get("reason") == _CLOSED
            and clock["marketStatus"] == "closed"
            and clock["marketSymbol"] == "XAUUSD+"
            and _fresh(clock["marketObservedAt"], now, 120)
            and _stamp(clock["nativeQuoteLabel"]).date().isoformat()
            == item["evidence"]["expectedDate"]
        ):
            return
        receipt = _daily_receipt(item["evidence"], now)
    except (*_BAD_EVIDENCE, OSError, EOFError, zlib.error, InvalidOperation, ResearchProviderError):
        return
    if receipt:
        item.update(status="info", message="黄金休市，周五收盘价待下一根原生日线出现后确认")
        item["evidence"].update(
            reason="mt5_closed_bar_pending",
            marketStatus="closed",
            marketObservedAt=clock["marketObservedAt"],
            **receipt,
            scope="mt5_d1",
            detail="原始回执只含已确认收盘的日线。最近十日数据一致，不使用当前柱或最后报价。",
        )
