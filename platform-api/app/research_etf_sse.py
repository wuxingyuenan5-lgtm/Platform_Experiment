"""Corroborate disputed Shanghai ETF turnover with the exchange's regular session."""

import hashlib
import json
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from app.research_etf_cumulative import MINUTES
from app.research_local_data import read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

_PREFIX = "https://yunhq.sse.com.cn:32042/v1/sh1/"
_QUERIES = {
    "dayk": dict(select="date,open,high,low,close,volume,amount", begin=-6, end=-1),
    "snap": dict(select="code,name,date,time,prev_close,open,high,low,last,volume,amount"),
    "line": dict(select="time,price,volume,amount"),
}
_TIMES = [93000, *(int(slot.replace(":", "")) * 100 for slot in MINUTES)]
_ROOT = "raw/research/etf-observation/sse"
_INVALID = (
    AttributeError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    InvalidOperation,
    OverflowError,
)
_LOG = logging.getLogger(__name__)


def _url(kind, symbol):
    if not re.fullmatch(r"sh5\d{5}", symbol):
        raise ValueError("Expected a Shanghai fund")
    params = urlencode(_QUERIES[kind], safe=",")
    return f"{_PREFIX}{kind}/{symbol[2:]}?{params}"


def _parse(symbol, day, receipts, now):
    trade_date = date.fromisoformat(day)
    key = int(trade_date.strftime("%Y%m%d"))
    docs = {}
    for kind in _QUERIES:
        receipt = receipts[kind]
        stamp = datetime.fromisoformat(receipt["retrievedAt"])
        raw = receipt["body"].encode("utf-8")
        if (
            receipt["url"] != _url(kind, symbol)
            or stamp.tzinfo is None
            or stamp > now
            or stamp.astimezone(ZoneInfo("Asia/Shanghai"))
            < datetime.combine(
                trade_date, datetime.min.time().replace(hour=15), ZoneInfo("Asia/Shanghai")
            )
            or hashlib.sha256(raw).hexdigest() != receipt["sha256"]
        ):
            raise ValueError("Invalid SSE receipt")
        docs[kind] = json.loads(raw, parse_float=Decimal)
        if docs[kind]["code"] != symbol[2:]:
            raise ValueError("Wrong SSE instrument")
    daily, snap, intraday = docs["dayk"], docs["snap"], docs["line"]
    last = daily["kline"][-1]
    quote = snap["snap"]
    when, opening, high, low, close, volume, amount = last
    if (
        when != key
        or snap["date"] != key
        or intraday["date"] != key
        or quote[0] != symbol[2:]
        or quote[2] != key
        or not 150000 <= quote[3] <= 235959
        or not 150000 <= snap["time"] <= 235959
        or snap["time"] < quote[3]
        or quote[5:] != last[1:]
        or not 0 < low <= min(opening, close) <= max(opening, close) <= high
        or not 150000 <= intraday["time"] <= 235959
        or intraday["highest"] != high
        or intraday["lowest"] != low
        or type(volume) is not int
        or type(amount) is not int
        or min(volume, amount) <= 0
    ):
        raise ValueError("Daily and final SSE quotes disagree")
    # The exchange also publishes a separate post-close period through 15:30.
    regular = [bar for bar in intraday["line"] if bar[0] <= 150000]
    if (
        [bar[0] for bar in regular] != _TIMES
        or regular[-1][1] != close
        or any(
            len(b) != 4
            or not low <= b[1] <= high
            or type(b[2]) is not int
            or type(b[3]) is not int
            or min(b[2], b[3]) < 0
            for b in regular
        )
        or sum(b[2] for b in regular) != volume
        or sum(b[3] for b in regular) != amount
    ):
        raise ValueError("SSE regular-session minutes do not reconcile")
    # The platform's first interval ends 09:31 and includes the opening auction.
    rows = [
        {
            "day": f"{day} {slot}:00",
            "close": str(bar[1]),
            "amount": str(bar[3] + (regular[0][3] if slot == "09:31" else 0)),
        }
        for slot, bar in zip(MINUTES, regular[1:], strict=True)
    ]
    return {
        "rows": rows,
        "amount": Decimal(amount),
        "close": Decimal(close),
        "volume": volume,
        "url": receipts["line"]["url"],
        "retrievedAt": max(r["retrievedAt"] for r in receipts.values()),
        "hashes": {k: receipts[k]["sha256"] for k in _QUERIES},
    }


def _load(day):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return {}
    try:
        return read_local_json(f"{_ROOT}/{day}.json")
    except ResearchProviderError as exc:
        if not str(exc).startswith("local_data_not_found:"):
            raise
        return {}


def verified_sessions(day, now):
    """Local-only replay. A damaged or unrelated receipt cannot verify a close."""
    try:
        saved = _load(day)
    except ResearchProviderError as exc:
        _LOG.warning("SSE archive unavailable for %s: %s", day, exc)
        return {}
    result = {}
    for symbol, evidence in saved.items():
        try:
            result[symbol] = _parse(symbol, day, evidence, now)
        except _INVALID as exc:
            _LOG.warning("Invalid SSE evidence for %s %s: %s", day, symbol, exc)
    return result


def matches(session, quote):
    # Tencent reports whole lots, the exchange reports individual fund units.
    try:
        return bool(
            session
            and quote
            and session["amount"] == Decimal(str(quote["amount"]))
            and session["close"] == Decimal(str(quote["close"]))
            and abs(session["volume"] - Decimal(str(quote["volume"]))) <= 50
        )
    except (InvalidOperation, TypeError, KeyError):
        return False


def collect_disputed(client, document, quote_text):
    """Only recheck complete, disputed Shanghai funds after the close."""
    from app.research_etf_native import _QUOTE_LINES, _tencent_close

    day = document["observationDate"]
    if document.get("observationTime") != day + " 15:00:00":
        return []
    saved = _load(day)
    added = []
    for symbol, raw in _QUOTE_LINES.findall(quote_text):
        if not re.fullmatch(r"sh5\d{5}", symbol):
            continue
        quote = _tencent_close(symbol, raw, day)
        coverage = document["minuteCoverage"].get(symbol)
        if not quote or not coverage or coverage.get("missingTimes") or coverage.get("date") != day:
            continue
        rows = document["data"]["klines"][symbol]
        amount = Decimal(quote["amount"])
        total = sum(Decimal(row["amount"]) for row in rows)
        if (
            amount <= 0
            or abs(total - amount) <= amount * Decimal("0.001")
            or Decimal(rows[-1]["close"]) != Decimal(quote["close"])
        ):
            continue
        if symbol in saved:
            try:
                _parse(symbol, day, saved[symbol], datetime.now(UTC))
            except _INVALID as exc:
                _LOG.warning("SSE recheck needed for %s: %s", symbol, exc)
            else:
                continue
        try:
            receipts = {}
            for kind in _QUERIES:
                url = _url(kind, symbol)
                response = client.get(
                    url,
                    timeout=6,
                    headers={"Referer": "https://www.sse.com.cn/"},
                    follow_redirects=False,
                )
                response.raise_for_status()
                if response.status_code != 200 or str(response.url) != url:
                    raise ValueError("Unexpected SSE response")
                receipts[kind] = dict(
                    url=url,
                    retrievedAt=datetime.now(UTC).isoformat(),
                    body=response.content.decode("utf-8"),
                    sha256=hashlib.sha256(response.content).hexdigest(),
                )
            if not matches(_parse(symbol, day, receipts, datetime.now(UTC)), quote):
                raise ValueError("SSE and Tencent close disagree")
            saved[symbol] = receipts
            added.append(symbol)
        except (httpx.HTTPError, *_INVALID) as exc:
            _LOG.warning("Unresolved ETF turnover %s %s: %s", day, symbol, exc)
    if added:
        write_local_json(f"{_ROOT}/{day}.json", saved)
    return added


def project_session(live):
    """Select whole verified sessions for display, keeping provider archives intact."""
    from app.research_etf_native import read

    day = live.get("observationDate")
    if not day or live.get("observationTime") != day + " 15:00:00":
        return live
    klines = live.get("data", {}).get("klines", {})
    selected = {}
    urls = {}
    for symbol, session in verified_sessions(day, datetime.now(UTC)).items():
        if symbol not in klines:
            continue
        quotes = read("market/" + symbol).get("rows") or []
        if quotes and quotes[-1].get("date") == day and matches(session, quotes[-1]):
            rows = session["rows"]
            if live.get("minuteCoverage", {}).get(symbol, {}).get("intervalMinutes") == 5:
                from app.research_etf_observation import five_minute_bars

                rows = five_minute_bars(rows)
            selected[symbol] = rows
            urls[symbol] = session["url"]
    if not selected:
        return live
    return {
        **live,
        "data": {**live["data"], "klines": {**klines, **selected}},
        "minuteSourceUrls": {**live.get("minuteSourceUrls", {}), **urls},
        "sourceLabel": "上交所核验行情 / 新浪、东方财富与腾讯分时行情 / 腾讯行情快照",
    }
