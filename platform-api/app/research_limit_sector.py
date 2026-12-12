"""Present the daily leaderboard and the dated rotation published for a replay day."""

from datetime import date as Date

from app.research_limit_board import get_limit_board
from app.research_limit_sector_reference import KINDS, read_reference
from app.research_provider_errors import ResearchProviderError


def _row(source, sealed):
    up, down = source.get("up"), source.get("down")
    members = source.get("codes") or []
    limit_up = source.get("zt")
    if limit_up is None and members and sealed is not None:
        limit_up = sum(code in sealed for code in members)
    return {
        "code": source["code"],
        "name": source["name"],
        "pct": source.get("pct"),
        "rank": source.get("rank"),
        "hot": source.get("hot"),
        "leader": source.get("lead"),
        "leaderPct": source.get("lead_pct"),
        "upCount": up,
        "total": up + down if up is not None and down is not None else None,
        "limitUp": limit_up,
        "codes": members,
    }


def get_limit_sectors(date: str, kind: str) -> dict:
    if kind not in KINDS:
        raise ValueError("invalid board classification")
    selected = Date.fromisoformat(date).isoformat()
    archive = read_reference(selected)
    if not archive or archive.get("date") != selected:
        raise ResearchProviderError("limit_sector_archive_unavailable")
    daily = archive["kinds"][kind]
    matrix = archive["matrices"][kind]
    rows = daily["top"] + daily["bottom"]
    sealed = None
    if any(row.get("zt") is None and row.get("codes") for row in rows):
        sealed = {s["code"] for s in get_limit_board(selected)["pools"]["up"]}
    # The daily board uses a stable percentage sort. The matrix reverses the ten
    # ranked cells, including ties. These are different source display rules.
    bottom = sorted(
        daily["bottom"],
        key=lambda row: row["pct"] if row.get("pct") is not None else -999,
        reverse=True,
    )
    return {
        "today": {
            "date": selected,
            "label": daily.get("label"),
            "count": daily["count"],
            "top": [_row(row, sealed) for row in daily["top"]],
            "bottom": [_row(row, sealed) for row in bottom],
        },
        "days": [
            {
                "date": Date.fromisoformat(column["date"]).isoformat(),
                "top": [_row(row, None) for row in column["top"][:10]],
                "bottom": [_row(row, None) for row in reversed(column["bottom"][:10])],
            }
            for column in matrix["columns"]
        ],
        "memberships": archive["members"],
    }
