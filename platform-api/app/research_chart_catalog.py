"""Allowlisted shared research series for the personal chart editor. No SQL input."""

import hashlib
import json
from datetime import date
from functools import lru_cache

from fastapi import HTTPException

from app import research_local_data
from app.research_local_data import hedge_board_data_root
from app.research_provider_errors import ResearchProviderError

EQUITY = {
    "ndx": ("^NDX", "纳斯达克100指数"),
    "spy": ("SPY", "标普500 ETF · SPY"),
    "dow": ("^DJI", "道琼斯工业指数"),
    "soxx": ("SOXX", "半导体 ETF · SOXX"),
    "xlk": ("XLK", "信息技术 ETF · XLK"),
}


def _id(path, key=""):
    # Keep the VIX dashboard card ID stable across its change of provider.
    if path == "public/v1/macro/dashboard.json" and key == "cboe_vix_close":
        key = "vix"
    return hashlib.sha256((path + "#" + key).encode()).hexdigest()[:24]


def dashboard_chart_id(domain: str, key: str) -> str:
    if domain == "macro" or domain == "crypto" and key == "usdcnh":
        return _id("public/v1/macro/dashboard.json", key)
    if (
        domain == "commodity"
        and not (hedge_board_data_root() / "public/v1/commodity/series" / f"{key}.json").is_file()
    ):
        return _id("public/v1/commodity/dashboard.json", key)
    return _id(f"public/v1/{domain}/series/{key}.json", key)


def dashboard_series(groups):
    """A series may be referenced by several panels, with different history windows."""
    selected = {}
    dates = {}
    for group, rows in groups.items():
        for item in rows:
            key = item.get("seriesId", "unknown")
            dates.setdefault(key, {})[group] = item.get("observationDate")
            existing = selected.get(key)
            if existing is None or _series_rank(item) > _series_rank(existing):
                selected[key] = item
    return selected, {
        key: by_group for key, by_group in dates.items() if len(set(by_group.values())) > 1
    }


_MATCHED_WINDOWS = {"usHousingSales", "europeInflation", "japanInflation", "tokyoInflation"}


def dashboard_comparisons(groups, selected):
    """Check repeated series at the same observation, including intentional shared windows."""
    from decimal import Decimal, InvalidOperation

    result = {}
    for group, members in groups.items():
        for row in members:
            sid = row.get("seriesId")
            latest = selected.get(sid)
            if latest is None or row is latest:
                continue
            day = row.get("observationDate")
            if not day:
                continue
            other = next(
                (
                    point.get("value")
                    for point in reversed(latest.get("observations") or [])
                    if point.get("date") == day
                ),
                None,
            )
            value = row.get("latestValue")
            if value is None:
                value = next(
                    (
                        p.get("value")
                        for p in reversed(row.get("observations") or [])
                        if p.get("date") == day
                    ),
                    None,
                )
            if day == latest.get("observationDate") and latest.get("latestValue") is not None:
                other = latest["latestValue"]
            if value is None or other is None:
                continue
            try:
                if row.get("unit") != latest.get("unit") or Decimal(str(value)) != Decimal(
                    str(other)
                ):
                    result.setdefault(sid, {}).setdefault("valueConflict", {})[group] = {
                        "date": day,
                        "value": str(value),
                        "reference": str(other),
                    }
                    continue
            except InvalidOperation:
                continue
            if (
                day == latest.get("observationDate")
                or group not in _MATCHED_WINDOWS
                or len(members) < 2
                or any(m.get("seriesId") not in selected for m in members)
                or not all(m.get("observationDate") == day for m in members)
            ):
                continue
            dates = [
                {
                    p["date"]
                    for p in selected[m["seriesId"]].get("observations", [])
                    if p.get("date") and p.get("value") is not None
                }
                for m in members
            ]
            if max(set.intersection(*dates), default=None) == day:
                result.setdefault(sid, {}).setdefault("comparisonThrough", {})[group] = day
    return result


def _series_rank(item):
    return (item.get("observationDate") or "", len(item.get("observations") or []))


def _files():
    root = hedge_board_data_root()
    paths = sorted(root.glob("public/v1/*/series/*.json"))
    for relative in (
        "macro/dashboard.json",
        "commodity/dashboard.json",
        "equity/cn.json",
        "equity/us.json",
        "a-share/etf-market-cap-ratios.json",
    ):
        path = root / "public/v1" / relative
        if path.is_file():
            paths.append(path)
    revisions = []
    for path in paths:
        stat = path.stat()
        revisions.append(
            (path.relative_to(root).as_posix(), stat.st_mtime_ns, stat.st_size, stat.st_ino)
        )
    return tuple(revisions)


def _first_date(points):
    """Use native dates, including explicitly empty observations, without assuming row order."""
    first = None
    for point in points:
        day = point.get("date")
        if not isinstance(day, str) or len(day) != 10 or (first is not None and day >= first):
            continue
        try:
            parsed = date.fromisoformat(day)
        except ValueError:
            continue
        if parsed.isoformat() == day:
            first = day
    return first


def _registry(revisions):
    result = {}
    for path, *_ in revisions:
        try:
            data = research_local_data.read_local_json(path)
        except ResearchProviderError:
            continue  # An unrelated unavailable series must not break the catalog.
        if "valuationCharts" in data:
            series = []
            for index in data["valuationCharts"]:
                series.append(
                    {
                        "seriesId": index["id"] + "-close",
                        "label": index["name"] + " · 指数走势",
                        "unit": "点",
                        "frequency": "native_observation",
                        "source": "既有指数行情历史",
                        "observations": index.get("prices", []),
                    }
                )
                for metric in index.get("metrics", []):
                    series.append(
                        {
                            **metric,
                            "seriesId": index["id"] + "-" + metric["id"],
                            "label": index["name"] + " · " + metric["label"],
                            "frequency": "native_observation",
                            "observations": metric.get("history", []),
                        }
                    )
        elif path.endswith("etf-market-cap-ratios.json"):
            series = []
            for group, rows in data.get("groups", {}).items():
                for field, label, unit in (
                    ("ratioPct", "头部ETF / 指数流通市值", "%"),
                    ("etfCapYi", "头部ETF市值", "亿元"),
                    ("indexCapYi", "指数流通市值", "亿元"),
                ):
                    series.append(
                        {
                            "seriesId": group + "-" + field,
                            "label": group + " · " + label,
                            "unit": unit,
                            "source": data.get("source", ""),
                            "sourceUrl": data.get("sourceUrl", ""),
                            "frequency": "daily_business_day",
                            "observations": [
                                {"date": r["date"], "value": r.get(field)} for r in rows
                            ],
                        }
                    )
        else:
            series = dashboard_series(data["groups"])[0].values() if "groups" in data else [data]
        for item in series:
            points = item.get("observations")
            if not isinstance(points, list) or not points:
                continue
            key = item.get("seriesId", "")
            result[_id(path, key)] = {
                "id": _id(path, key),
                "name": item.get("label", key),
                "unit": item.get("unit", ""),
                "frequency": item.get("frequency", ""),
                "source": item.get("source", ""),
                "sourceSeriesId": item.get("sourceSeriesId"),
                "timezone": item.get("timezone"),
                "status": item.get("status"),
                "sourceUrl": item.get("sourceUrl", ""),
                "asOf": item.get("observationDate") or points[-1].get("date"),
                "windowKind": "dashboard" if path.endswith("/dashboard.json") else "series",
                "group": path.split("/")[2],
                "seriesId": key,
                "qualityFlags": item.get("qualityFlags", []),
                "retrievedAt": item.get("retrievedAt"),
                "isStale": item.get("isStale", False),
                "observations": points,
            }
    return result


@lru_cache(maxsize=2048)
def _metadata(root, revision, window=0):
    # Keep only metadata and a signature of the published window, never the history.
    entries = {}
    for key, item in _registry((revision,)).items():
        points = item["observations"]
        meta = {
            **{k: v for k, v in item.items() if k != "observations"},
            "firstDate": _first_date(points),
            "observationCount": len(points),
        }
        signature = None
        size = len(points) if item["windowKind"] == "dashboard" else window
        if size and size <= len(points) and item["source"]:
            same_source = {k: v for k, v in meta.items() if k not in {
                "id", "firstDate", "observationCount", "windowKind"
            }}
            data = json.dumps([same_source, points[-size:]], sort_keys=True, ensure_ascii=False)
            signature = hashlib.sha256(data.encode()).digest()
        entries[key] = (meta, signature)
    return entries


def _catalog_windows(root, revisions):
    # A saved card, audit result or deep link can still request the exact shorter
    # window. Only new picker choices prefer a proven identical native history.
    boards = {}
    entries = {}
    for rev in revisions:
        if rev[0].endswith("/dashboard.json"):
            for key, (item, signature) in _metadata(root, rev).items():
                boards[(item["group"], item["seriesId"])] = (item, signature)
                entries[key] = item
    for rev in revisions:
        path = rev[0]
        if path.endswith("/dashboard.json"):
            continue
        board = None
        if "/series/" in path:
            board = boards.get((path.split("/")[2], path.rsplit("/", 1)[1][:-5]))
        size = board[0]["observationCount"] if board else 0
        for key, (item, signature) in _metadata(root, rev, size).items():
            entries[key] = item
            if board and signature and signature == board[1]:
                duplicate = board[0]
                entries[duplicate["id"]] = {**duplicate, "preferredId": key}
    return list(entries.values())


def series_catalog(domain=None):
    root = hedge_board_data_root()
    if domain:
        if domain not in {"macro", "commodity", "crypto"}:
            raise HTTPException(422, "Unknown research domain")
        path = f"public/v1/{domain}/dashboard.json"
        revision = research_local_data.local_json_revision(path)
        if not revision:
            return []
        items = _metadata(root, (path, *revision[1:])).values()
        result = []
        for item, _ in items:
            resolved = dashboard_chart_id(domain, item["seriesId"])
            # Scoped widgets sometimes open a separately published series. Its
            # history window cannot be inferred from the dashboard excerpt.
            entry = {**item, "id": resolved}
            if resolved != item["id"]:
                for key in ("firstDate", "observationCount", "windowKind"):
                    entry.pop(key)
            result.append(entry)
        return result

    out = _catalog_windows(root, _files())
    out += [
        {
            "id": "equity-" + key,
            "name": name,
            "unit": "点" if symbol.startswith("^") else "USD",
            "frequency": "daily_business_day",
            "group": "equity",
            "source": "Yahoo Finance",
            "sourceUrl": f"https://finance.yahoo.com/quote/{symbol}/history/",
            "asOf": None,
        }
        for key, (symbol, name) in EQUITY.items()
    ]
    return out


def series_data(series_id):
    from app.research_history_coverage import CALENDAR_DAY_SERIES, series_coverage

    item = _series_data(series_id)
    calendar_days = item.get("seriesId") in CALENDAR_DAY_SERIES or (
        item.get("group") == "crypto" and item.get("frequency") == "daily_last_collected_snapshot"
    )
    return {**item, "coverage": series_coverage(item, calendar_days=calendar_days)}


def _series_data(series_id):
    if series_id.startswith("equity-") and series_id[7:] in EQUITY:
        from app.database_connection import read_only_connection

        symbol, _ = EQUITY[series_id[7:]]
        with read_only_connection() as db:
            records = db.execute(
                "SELECT observed_at,payload_json FROM research_a_share_history "
                "WHERE dataset='market_price' AND entity_code=? ORDER BY observed_at LIMIT 40000",
                ("Yahoo Finance:" + symbol,),
            ).fetchall()
        if len(records) == 40000:
            raise HTTPException(422, "Series history limit reached")
        meta = next(s for s in series_catalog() if s["id"] == series_id)
        return {
            **meta,
            "asOf": records[-1]["observed_at"] if records else None,
            "observations": [
                {"date": r["observed_at"], "value": json.loads(r["payload_json"]).get("close")}
                for r in records
            ],
        }
    # Resolve opaque ids against local artifacts only. Never turn user input into a path.
    root = hedge_board_data_root()
    revisions = _files()
    candidates = [
        rev
        for rev in revisions
        if "/series/" in rev[0] and _id(rev[0], rev[0].rsplit("/", 1)[1][:-5]) == series_id
    ]
    if not candidates:
        for rev in sorted(revisions, key=lambda r: "/series/" in r[0]):
            if series_id in _metadata(root, rev):
                candidates.append(rev)
                break
    item = _registry(candidates).get(series_id)
    if item is None:
        raise HTTPException(404, "Unknown shared research series")
    return item
