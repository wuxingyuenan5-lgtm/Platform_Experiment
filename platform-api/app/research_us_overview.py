"""US close dashboard. Align equities to SPY and retain each macro release date."""

from collections import defaultdict, deque
from datetime import date, timedelta
from decimal import Decimal

from app.research_equity_catalog import US_THEMES
from app.research_equity_metrics import number
from app.research_equity_observatory import market_breadth
from app.research_equity_sources import read_artifact
from app.research_equity_themes import price_map, window_metrics
from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError

SAMPLE = frozenset(code for _, parts in US_THEMES for _, group in parts for code in group.split())
_HUNDRED = Decimal(100)


def _str(value):
    return str(value.quantize(Decimal("0.0001"))) if value is not None else None


def _history(series, end):
    return {
        p["date"]: value
        for p in series
        if p.get("date")
        and p["date"] <= end
        and (value := number(p.get("value"))) is not None
        and value.is_finite()
    }


def _series(key, label, unit, points, *, end, status, source, url, change_unit="%", full_history=False):
    cutoff = (date.fromisoformat(end) - timedelta(days=5 * 366 + 35)).isoformat()
    dates = sorted(day for day in points if full_history or day >= cutoff)
    if not dates and points:
        dates = [max(points)]
    day = dates[-1] if dates else None
    value = points[day] if day else None
    delta = None
    if value is not None and len(dates) >= 2:
        prev = points[dates[-2]]
        if change_unit == "bp":
            delta = (value - prev) * 100
        elif change_unit != "%":
            delta = value - prev
        elif prev:
            delta = (value / prev - 1) * 100
    if day is None:
        status = "no_data"
    elif (date.fromisoformat(end) - date.fromisoformat(day)).days > (
        14 if key == "forward-pe" else 7
    ):
        status = "stale"
    return {
        "key": key,
        "label": label,
        "unit": unit,
        "source": source,
        "sourceUrl": url,
        "status": status,
        "date": day,
        "value": _str(value),
        "change": _str(delta),
        "changeUnit": change_unit,
        "history": [{"date": d, "value": str(points[d])} for d in dates],
    }


def _macro_document(key):
    try:
        return read_local_json(f"public/v1/macro/series/{key}.json")
    except ResearchProviderError:
        return {}


def _macro(key, label, unit, end):
    doc = _macro_document(key)
    return _series(
        key,
        label,
        unit,
        _history(doc.get("observations", []), end),
        end=end,
        status="stale" if doc.get("isStale") else doc.get("status", "no_data"),
        source=doc.get("upstreamSource") or doc.get("source"),
        url=doc.get("sourceUrl"),
        change_unit="bp" if unit == "%" else "%",
    )


def _vixeq_vix(sessions):
    end = sessions[-1]
    equity = _macro_document("cboe_vixeq_close")
    index = _macro_document("cboe_vix_close")
    numerator = _history(equity.get("observations", []), end)
    denominator = _history(index.get("observations", []), end)
    points = {
        day: value / denominator[day]
        for day, value in numerator.items()
        if value > 0 and denominator.get(day, 0) > 0
    }
    ready = end in points and all(
        doc.get("status") == "ready" and not doc.get("isStale")
        for doc in (equity, index)
    )
    return _series(
        "VIXEQ/VIX",
        "VIXEQ / VIX",
        "比值",
        points,
        end=end,
        status="ready" if ready else "stale",
        source=equity.get("upstreamSource") or equity.get("source"),
        url=equity.get("sourceUrl"),
        full_history=True,
    )


def _indicators(inputs, sessions):
    end = sessions[-1]
    session_set = set(sessions)

    def close_points(symbol):
        return {
            d: v
            for d, v in price_map(inputs.get(symbol, {}).get("history", []), end).items()
            if d in session_set
        }

    def market_series(symbol, denom, label):
        row = inputs.get(symbol, {})
        points = close_points(symbol)
        status = row.get("status", "no_data")
        if denom:
            benchmark = close_points(denom)
            points = {d: v / benchmark[d] for d, v in points.items() if d in benchmark}
            if inputs.get(denom, {}).get("status") != "ready":
                status = "stale"
        return _series(
            symbol if not denom else f"{symbol}/{denom}",
            label,
            "比值" if denom else "点",
            points,
            end=end,
            status=status if end in points else "stale",
            source=row.get("source"),
            url=row.get("sourceUrl"),
        )

    credit = read_artifact("sources/us_credit")
    weekly = read_artifact("sources/us_earnings")
    reports = [r for r in weekly.get("reports", []) if r["reportDate"] <= end]
    pe = {
        r["reportDate"]: v
        for r in reports
        if (v := number(r.get("valuation", {}).get("forward12mPe"))) is not None
    }
    return [
        market_series("^VIX", None, "VIX 恐慌指数"),
        _vixeq_vix(sessions),
        market_series("^VIX", "^VIX3M", "VIX / 三个月 VIX"),
        _macro("us_treasury_2y", "美国 2 年国债", "%", end),
        _macro("us_treasury_10y", "美国 10 年国债", "%", end),
        _macro("us_10y_real_yield", "10 年实际利率", "%", end),
        _series(
            "high-yield",
            "高收益债信用利差",
            "%",
            _history(credit.get("rows", []), end),
            end=end,
            status=credit.get("status"),
            source=credit.get("name"),
            url=credit.get("url"),
            change_unit="bp",
        ),
        market_series("RSP", "SPY", "等权 / 市值加权"),
        market_series("IWM", "SPY", "小盘 / 大盘"),
        _macro("dxy", "美元指数 DXY", "点", end),
        market_series("^MOVE", None, "MOVE 美债波动率"),
        _series(
            "forward-pe",
            "标普 500 远期市盈率",
            "倍",
            pe,
            end=end,
            status=weekly.get("status"),
            source="FactSet Earnings Insight",
            url=next((r["sourceUrl"] for r in reports if r["reportDate"] == max(pe)), None)
            if pe
            else None,
            change_unit="倍",
        ),
    ]


def _breadth_history(prices_by_symbol, sessions):
    totals = defaultdict(lambda: [0, 0, 0, 0, 0])
    for prices in prices_by_symbol.values():
        window = deque()
        total = Decimal(0)
        prior = None
        for day in sessions:
            v = prices.get(day)
            if v is None:
                window.clear()
                total = Decimal(0)
            else:
                counts = totals[day]
                if prior is not None:
                    counts[0] += v > prior
                    counts[1] += v < prior
                    counts[2] += 1
                window.append(v)
                total += v
                if len(window) > 20:
                    total -= window.popleft()
                if len(window) == 20:
                    counts[3] += v * 20 > total
                    counts[4] += 1
            prior = v
    history = []
    for day in sessions:
        up, down, valid, above, ma_valid = totals[day]
        history.append(
            {
                "date": day,
                "valid": valid,
                "maValid": ma_valid,
                "netPct": _str(_HUNDRED * (up - down) / (up + down)) if up + down else None,
                "above20Pct": _str(_HUNDRED * above / ma_valid) if ma_valid else None,
            }
        )
    return history


def build_overview(inputs, sessions):
    end = sessions[-1]
    stocks = {}
    prices = {}
    observations = {}
    for symbol in sorted(SAMPLE):
        row = inputs.get(symbol, {})
        history = row.get("history", [])
        points = price_map(history, end)
        prices[symbol] = points
        observations[symbol] = {"history": history, "date": end if end in points else None}
        if row.get("status") != "ready" or end not in points:
            continue
        metrics = window_metrics(history, sessions, end)
        daily = metrics.get("return1")
        if daily is None:
            continue
        volume = number(row.get("closedVolume")) if row.get("closedVolumeDate") == end else None
        average = number(row.get("volumeAverage20"))
        stocks[symbol] = {
            "symbol": symbol,
            "value": points[end],
            "change": daily,
            "return5": _str(metrics.get("return5")),
            "return20": _str(metrics.get("return20")),
            "volume": str(volume) if volume is not None else None,
            "volumeMultiple": volume / average
            if volume is not None and average and average > 0
            else None,
        }

    def publish_stock(s):
        code = s["symbol"]
        row = inputs[code]
        return {
            **_series(
                code,
                row.get("name") or code,
                "美元",
                prices[code],
                end=end,
                status=row["status"],
                source=row.get("source"),
                url=row.get("sourceUrl"),
            ),
            **s,
            "value": _str(s["value"]),
            "change": _str(s["change"]),
            "volumeMultiple": _str(s["volumeMultiple"]),
        }

    ranked = sorted(stocks.values(), key=lambda s: s["change"], reverse=True)
    active = sorted(
        (s for s in ranked if s["volumeMultiple"] is not None),
        key=lambda s: s["volumeMultiple"],
        reverse=True,
    )
    breadth = market_breadth(observations, sessions, end, SAMPLE)
    for p in breadth["participation"]:
        p["abovePct"] = _str(number(p["abovePct"]))
    return {
        "breadth": breadth,
        "breadthHistory": _breadth_history(prices, sessions),
        "indicators": _indicators(inputs, sessions),
        "stocks": {
            "gainers": [publish_stock(s) for s in [r for r in ranked if r["change"] > 0][:10]],
            "decliners": [
                publish_stock(s) for s in [r for r in reversed(ranked) if r["change"] < 0][:10]
            ],
            "active": [publish_stock(s) for s in active[:10]],
            "volumeCoverage": len(active),
        },
    }
