"""Closed-session US equity comparisons from the existing market-detail producer."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.research_a_share_repository import read_dataset
from app.research_equity_metrics import number
from app.research_us_overview import build_overview

BENCHMARK_SYMBOLS = {
    "SPY": "标普500 ETF",
    "^NDX": "纳斯达克100指数",
    "^DJI": "道琼斯工业指数",
    "IWM": "罗素2000 ETF",
    "MDY": "标普中盘400 ETF",
    "QQQ": "纳斯达克100 ETF",
    "DIA": "道琼斯工业 ETF",
}
SECTOR_SYMBOLS = {
    "XLB": "材料",
    "XLC": "通信服务",
    "XLE": "能源",
    "XLF": "金融",
    "XLI": "工业",
    "XLK": "信息技术",
    "XLP": "必选消费",
    "XLRE": "房地产",
    "XLU": "公用事业",
    "XLV": "医疗保健",
    "XLY": "可选消费",
}
STYLE_SYMBOLS = {
    "IWF": "成长",
    "IWD": "价值",
    "MTUM": "动量",
    "QUAL": "质量",
    "USMV": "低波动",
    "RSP": "标普500等权",
}
WINDOWS = {"d1": 1, "d5": 5, "d20": 20, "m1": 21, "m3": 63}
PERIODS = (*WINDOWS, "ytd")
MA_WINDOWS = (20, 50, 200)
ONE_YEAR_SESSIONS = 252


def _prices(row):
    # MarketDetailProvider.history contains completed bars even when row.close
    # is a newer intraday quote. A revised date replaces the earlier observation.
    prices = {}
    for point in row.get("history", []):
        day = point.get("date")
        close = number(point.get("value"))
        if day and close is not None and close.is_finite() and close > 0:
            prices[day] = close
    return prices


def _change(latest, base):
    return ((latest / base - 1) * 100).quantize(Decimal("0.0001"))


def _unique_flags(flags):
    return list(dict.fromkeys(flags))


def _period_returns(prices, sessions):
    end = sessions[-1]
    returns = dict.fromkeys(PERIODS)
    if end not in prices:
        return returns
    for key, count in WINDOWS.items():
        window = sessions[-count - 1 :]
        if len(window) == count + 1 and all(day in prices for day in window):
            returns[key] = _change(prices[end], prices[window[0]])
    previous = next((d for d in reversed(sessions) if d[:4] < end[:4]), None)
    year_start = date(int(end[:4]), 1, 1)
    if previous and previous in prices and (year_start - date.fromisoformat(previous)).days <= 7:
        returns["ytd"] = _change(prices[end], prices[previous])
    return returns


def _price_metrics(prices, sessions):
    """Comparable-session technical readings; return no estimates for short history."""
    empty = {
        "movingAverages": {f"d{window}": None for window in MA_WINDOWS},
        "movingAverageDistancePct": {f"d{window}": None for window in MA_WINDOWS},
        "high52w": None,
        "low52w": None,
        "distanceFrom52wHighPct": None,
        "oneYearReturnPct": None,
        "qualityFlags": [],
    }
    if not sessions or sessions[-1] not in prices:
        empty["qualityFlags"].append("no_current_completed_session")
        return empty
    latest = prices[sessions[-1]]
    result = empty
    for window in MA_WINDOWS:
        window_days = sessions[-window:]
        if len(window_days) == window and all(day in prices for day in window_days):
            average = sum((prices[day] for day in window_days), Decimal(0)) / window
            result["movingAverages"][f"d{window}"] = str(average.quantize(Decimal("0.0001")))
            result["movingAverageDistancePct"][f"d{window}"] = str(_change(latest, average))
        else:
            result["qualityFlags"].append(f"insufficient_d{window}_history")
    trailing_days = sessions[-ONE_YEAR_SESSIONS:]
    if len(trailing_days) == ONE_YEAR_SESSIONS and all(day in prices for day in trailing_days):
        trailing = [prices[day] for day in trailing_days]
        high, low = max(trailing), min(trailing)
        result["high52w"] = str(high)
        result["low52w"] = str(low)
        result["distanceFrom52wHighPct"] = str(_change(latest, high))
    else:
        result["qualityFlags"].append("insufficient_52w_history")
    one_year_start = (
        sessions[-ONE_YEAR_SESSIONS - 1] if len(sessions) >= ONE_YEAR_SESSIONS + 1 else None
    )
    if one_year_start is not None and one_year_start in prices:
        result["oneYearReturnPct"] = str(_change(latest, prices[one_year_start]))
    else:
        result["qualityFlags"].append("insufficient_1y_history")
    return result


def _instrument(symbol, name, row, sessions, spy_returns):
    prices = _prices(row)
    days = [day for day in sessions if day in prices]
    latest = days[-1] if days else None
    status = row.get("status", "no_data")
    if not days:
        status = "no_data"
    elif latest != sessions[-1]:
        status = "stale"
    comparable = latest == sessions[-1]
    metrics = _period_returns(prices, sessions) if comparable else dict.fromkeys(PERIODS)
    price_metrics = (
        _price_metrics(prices, sessions)
        if comparable
        else {
            "movingAverages": {f"d{window}": None for window in MA_WINDOWS},
            "movingAverageDistancePct": {f"d{window}": None for window in MA_WINDOWS},
            "high52w": None,
            "low52w": None,
            "distanceFrom52wHighPct": None,
            "oneYearReturnPct": None,
            "qualityFlags": ["stale_not_comparable_to_spy_session"],
        }
    )
    return {
        "symbol": symbol,
        "name": name,
        "unit": "点" if symbol.startswith("^") else "美元",
        "status": status,
        "observationDate": latest,
        "close": str(prices[latest]) if latest else None,
        "source": row.get("source"),
        "sourceUrl": row.get("sourceUrl"),
        "periodReturns": {
            key: str(val) if val is not None else None for key, val in metrics.items()
        },
        "excessReturns": {
            key: str(val - spy_returns[key])
            if val is not None and spy_returns[key] is not None
            else None
            for key, val in metrics.items()
        },
        **price_metrics,
        "history": [{"date": day, "value": str(prices[day])} for day in days],
        "qualityFlags": _unique_flags(price_metrics["qualityFlags"]),
    }


def build_us_market_read_model():
    snapshot = read_dataset("market_detail_us") or {}
    inputs = {row["symbol"]: row for row in snapshot.get("rows", []) if row.get("symbol")}
    spy = _prices(inputs.get("SPY", {}))
    sessions = sorted(spy)
    result = {
        "market": "us",
        "status": "no_data",
        "asOf": sessions[-1] if sessions else None,
        "retrievedAt": snapshot.get("retrievedAt"),
        "source": "Yahoo Finance",
        "benchmarks": [],
        "sectors": [],
        "styles": [],
        "participation": {},
        "leadership": {},
        "movingAverageParticipation": {},
        "overview": None,
    }
    if not sessions:
        return result
    result["overview"] = build_overview(inputs, sessions)
    spy_returns = _period_returns(spy, sessions)
    for key, symbols in (
        ("benchmarks", BENCHMARK_SYMBOLS),
        ("sectors", SECTOR_SYMBOLS),
        ("styles", STYLE_SYMBOLS),
    ):
        result[key] = [
            _instrument(symbol, name, inputs.get(symbol, {}), sessions, spy_returns)
            for symbol, name in symbols.items()
        ]

    for period in PERIODS:
        ranked = [
            {"symbol": row["symbol"], "name": row["name"], "return": row["periodReturns"][period]}
            for row in result["sectors"]
            if row["status"] == "ready" and row["periodReturns"][period] is not None
        ]
        ranked.sort(key=lambda row: Decimal(row["return"]), reverse=True)
        result["leadership"][period] = ranked
        result["participation"][period] = {
            "positive": sum(Decimal(row["return"]) > 0 for row in ranked),
            "negative": sum(Decimal(row["return"]) < 0 for row in ranked),
            "available": len(ranked),
            "expected": len(SECTOR_SYMBOLS),
        }
    result["movingAverageParticipation"] = {
        f"d{window}": {
            "above": sum(
                row["movingAverageDistancePct"][f"d{window}"] is not None
                and Decimal(row["movingAverageDistancePct"][f"d{window}"]) > 0
                for row in result["sectors"]
                if row["status"] == "ready"
            ),
            "available": sum(
                row["movingAverageDistancePct"][f"d{window}"] is not None
                for row in result["sectors"]
                if row["status"] == "ready"
            ),
            "expected": len(SECTOR_SYMBOLS),
        }
        for window in (50, 200)
    }
    instruments = [*result["benchmarks"], *result["sectors"], *result["styles"]]
    aged = datetime.now(UTC).date() - date.fromisoformat(sessions[-1]) > timedelta(days=7)
    if aged or snapshot.get("status") in {"stale", "error"}:
        result["status"] = "stale"
    elif any(
        row["status"] != "ready" or None in row["periodReturns"].values() for row in instruments
    ):
        result["status"] = "partial"
    else:
        result["status"] = "ready"
    return result
