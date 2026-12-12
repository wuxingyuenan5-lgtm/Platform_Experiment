"""Archive one replay day's four daily rankings and four independent rotation windows."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from math import isfinite

import httpx

from app.research_limit_reference import SOURCE
from app.research_local_data import local_json_revision, read_local_json, write_local_json
from app.research_provider_errors import ResearchProviderError

KINDS = ("industry", "concept", "region", "style")
ROOT = "public/v1/a-share/limit-sector-reference"
WINDOW = 10
SCHEMA_VERSION = 2


def _get(client, path, **params):
    response = client.get(SOURCE + path, params=params)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"invalid JSON object from {path}")
    return payload


def _check_sides(board):
    for side in ("top", "bottom"):
        rows = board.get(side)
        if not isinstance(rows, list):
            raise ValueError(f"missing {side} leaderboard")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"invalid {side} row")
            code, name = row.get("code"), row.get("name")
            if not isinstance(code, str) or not code or code in seen or not name:
                raise ValueError(f"invalid or duplicate sector in {side}")
            pct = row.get("pct")
            if pct is not None and (not isinstance(pct, (int, float)) or not isfinite(pct)):
                raise ValueError("invalid sector return")
            seen.add(code)


def _validate(daily, matrix, kind, day, window):
    if daily.get("date") != day or daily.get("kind") != kind:
        raise ValueError(f"daily ranking date or kind mismatch: {kind}")
    _check_sides(daily)
    count = daily.get("count")
    if not isinstance(count, int) or count < max(len(daily["top"]), len(daily["bottom"])):
        raise ValueError("invalid daily market count")
    dates, columns = matrix.get("dates"), matrix.get("columns")
    if (
        matrix.get("end") != day
        or matrix.get("kind") != kind
        or matrix.get("requested") != window
        or not isinstance(dates, list)
        or not isinstance(columns, list)
        or len(dates) != len(columns)
        or matrix.get("days") != len(dates)
        or len(dates) > window
        or dates != sorted(set(dates))
    ):
        raise ValueError(f"invalid rotation window: {kind}")
    for expected, column in zip(dates, columns, strict=True):
        if (
            not isinstance(column, dict)
            or column.get("date") != expected
            or date.fromisoformat(expected) > date.fromisoformat(day)
        ):
            raise ValueError(f"wrong rotation session: {kind}")
        _check_sides(column)


def archive_limit_sector_reference(client, day):
    stamp = date.fromisoformat(day)
    compact = stamp.strftime("%Y%m%d")
    kinds, matrices, legacy = {}, {}, set()
    for kind in KINDS:
        daily = _get(client, "/api/sectors", date=compact, kind=kind)
        matrix = _get(client, "/api/sectors/matrix", date=compact, kind=kind, days=WINDOW)
        _validate(daily, matrix, kind, compact, WINDOW)
        kinds[kind], matrices[kind] = daily, matrix
        for board in (daily, *matrix["columns"]):
            for row in board["top"] + board["bottom"]:
                if row["code"].upper().startswith("BK") and not row.get("codes"):
                    legacy.add(row["code"])
    members = {}
    for code in sorted(legacy):
        data = _get(client, "/api/sectors/members", code=code)
        codes = data.get("codes")
        if not isinstance(codes, list) or any(not isinstance(item, str) for item in codes):
            raise ValueError(f"invalid members for {code}")
        members[code] = list(dict.fromkeys(codes))
    artifact = {
        "schemaVersion": SCHEMA_VERSION,
        "source": SOURCE,
        "date": stamp.isoformat(),
        "requestDate": compact,
        "kinds": kinds,
        "matrices": matrices,
        "members": members,
    }
    write_local_json(f"{ROOT}/{stamp.isoformat()}.json", artifact)
    return artifact


def refresh_limit_sector_reference(day):
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        if _get(client, "/api/config").get("auth_required") is not False:
            raise ResearchProviderError("limit_sector_public_feed_unavailable")
        return archive_limit_sector_reference(client, day)


@lru_cache(maxsize=16)
def _read(path, revision):
    payload = read_local_json(path)
    if payload.get("schemaVersion") != SCHEMA_VERSION:
        return {}
    try:
        for kind in KINDS:
            _validate(
                payload["kinds"][kind],
                payload["matrices"][kind],
                kind,
                payload["requestDate"],
                WINDOW,
            )
    except (KeyError, TypeError, ValueError) as exc:
        raise ResearchProviderError("invalid_limit_sector_archive") from exc
    return payload


def read_reference(day):
    selected = date.fromisoformat(day).isoformat()
    relative = f"{ROOT}/{selected}.json"
    revision = local_json_revision(relative)
    if not revision:
        return {}
    payload = _read(relative, revision)
    if (
        payload.get("schemaVersion") != SCHEMA_VERSION
        or payload.get("date") != selected
        or payload.get("requestDate") != selected.replace("-", "")
    ):
        return {}
    return payload


def ready_limit_sector_reference(day):
    try:
        return bool(read_reference(day))
    except ResearchProviderError:
        return False
