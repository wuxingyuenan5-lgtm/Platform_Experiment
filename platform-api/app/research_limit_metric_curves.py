"""Pure projection of the market snapshot's intraday metric curves.

The source site stores the curves under ``market.intraday.series``.  This
module deliberately only projects values that are present in that snapshot;
it never creates a daily sequence or fills missing observations.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, NotRequired, TypedDict

METRIC_KEYS = frozenset({"pace", "temp", "zt", "dt", "zb", "lb", "fb", "lj", "dm", "up", "down"})


class MetricCurvePoint(TypedDict):
    time: str
    value: float


class MetricCurves(TypedDict):
    metricKey: str
    today: list[MetricCurvePoint]
    yesterday: list[MetricCurvePoint]
    index: list[MetricCurvePoint]
    amounts: NotRequired[dict[str, list[float | None]]]
    indexPrices: NotRequired[dict[str, float | None]]


def _points(value: Any) -> list[MetricCurvePoint]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    result: list[MetricCurvePoint] = []
    for item in value:
        time: Any = None
        raw: Any = None
        if isinstance(item, Mapping):
            time = item.get("time", item.get("t"))
            raw = item.get("value", item.get("v"))
        elif isinstance(item, Sequence) and not isinstance(item, (str, bytes)) and len(item) >= 2:
            time, raw = item[0], item[1]
        if time is None or raw is None:
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            continue
        if number != number or number in (float("inf"), float("-inf")):
            continue
        result.append({"time": str(time), "value": number})
    return result


def _pace_points(value: Any, value_index: int) -> list[MetricCurvePoint]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return _points(
        [
            [item[0], item[value_index]]
            for item in value
            if isinstance(item, Sequence) and len(item) > value_index
        ]
    )


def extract_metric_curves(
    market_snapshot: Mapping[str, Any], metric_key: str
) -> MetricCurves | None:
    """Return one metric's existing today/yesterday curves from a market snapshot.

    ``None`` means the metric is not a supported clickable metric or has no
    usable current-day observations.  A missing yesterday series is retained as
    an empty list so the UI can show today's line without implying a comparison.
    """

    key = str(metric_key).strip()
    if key not in METRIC_KEYS or not isinstance(market_snapshot, Mapping):
        return None
    if key == "pace":
        turnover = market_snapshot.get("turnover")
        pace = turnover.get("pace") if isinstance(turnover, Mapping) else None
        curve = pace.get("curve") if isinstance(pace, Mapping) else None
        today = _pace_points(curve, 1)
        if not today:
            return None
        return {
            "metricKey": key,
            "today": today,
            "yesterday": [],
            "index": _pace_points(pace.get("index_curve"), 1) if isinstance(pace, Mapping) else [],
            "amounts": {
                row[0]: list(row[2:4]) for row in curve if isinstance(row, list) and len(row) >= 4
            },
            "indexPrices": {
                row[0]: row[2]
                for row in (pace.get("index_curve") or [])
                if isinstance(row, list) and len(row) >= 3
            },
        }
    intraday = market_snapshot.get("intraday")
    series = intraday.get("series") if isinstance(intraday, Mapping) else None
    source = series.get(key) if isinstance(series, Mapping) else None
    if not isinstance(source, Mapping):
        return None
    today = _points(source.get("today"))
    if len(today) < 2:
        return None
    return {
        "metricKey": key,
        "today": today,
        "yesterday": _points(source.get("yesterday")),
        "index": [],
    }
