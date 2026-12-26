"""Read published U.S. equity positioning series."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError
from app.research_us_overview import _history


def read_us_positioning(source="cftc"):
    resolve = source == "resolve"
    series_id = "resolve_us_equity_notional" if resolve else "cftc_es_leveraged_net"
    window_size = 252 if resolve else 260
    max_age = 7 if resolve else 10
    convert = float if resolve else int
    try:
        doc = read_local_json(f"public/v1/macro/series/{series_id}.json")
    except ResearchProviderError:
        return {"status": "no_data", "sourceUrl": None, "rows": []}
    today = datetime.now(ZoneInfo("America/New_York")).date()
    points = sorted(_history(doc.get("observations", []), today.isoformat()).items())
    rows = []
    for index, (day, net) in enumerate(points):
        window = points[max(0, index - window_size + 1):index + 1]
        rank = (
            sum(value <= net for _, value in window) / window_size * 100
            if len(window) == window_size else None
        )
        previous = points[index - 1] if index else None
        change = (
            convert(net - previous[1])
            if previous and (date.fromisoformat(day) - date.fromisoformat(previous[0])).days <= max_age
            else None
        )
        rows.append({"date": day, "net": convert(net), "change": change, "percentile": rank})
    status = doc.get("status", "no_data")
    if not rows:
        status = "no_data"
    elif doc.get("isStale") or (today - date.fromisoformat(rows[-1]["date"])).days > max_age:
        status = "stale"
    return {"status": status, "sourceUrl": doc.get("sourceUrl"), "rows": rows}
