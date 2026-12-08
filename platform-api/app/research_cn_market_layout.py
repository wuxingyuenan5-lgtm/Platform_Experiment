"""Resolve saved A-share layout instruments for the existing research collector."""

from __future__ import annotations

import json
import re

from app.database_connection import read_only_connection
from app.research_provider_a_share import MARKET_DETAIL_DEFINITIONS

_BUILTIN = {row[0]: row for row in MARKET_DETAIL_DEFINITIONS}
_PREFIX = {"SH": "sh", "SSE": "sh", "SZ": "sz", "SZSE": "sz", "BJ": "bj", "BSE": "bj", "CSI": "csi"}


def _qualified(value: str) -> tuple[str, str] | None:
    value = value.strip().upper()
    prefix = re.fullmatch(r"(SH|SSE|SZ|SZSE|BJ|BSE|CSI):?(\d{6})", value)
    suffix = re.fullmatch(r"(\d{6})\.(SH|SZ|BJ|CSI)", value)
    if prefix:
        return prefix[2], _PREFIX[prefix[1]]
    if suffix:
        return suffix[1], _PREFIX[suffix[2]]
    return None


def resolve_layout_instrument(row: dict) -> tuple[str, str, str] | None:
    value = str(row.get("symbol") or "").strip().upper()
    qualified = _qualified(value)
    if qualified:
        code, exchange = qualified
    elif re.fullmatch(r"\d{6}", value):
        code = value
        hint = _qualified(str(row.get("tvSymbol") or ""))
        exchange = hint[1] if hint and hint[0] == code else ""
    else:
        return None
    builtin = _BUILTIN.get(code)
    if builtin and (
        row.get("id") == f"ashare-{code}"
        or not exchange
        or builtin[2] == exchange + code
        or (exchange == "csi" and builtin[2] == code)
    ):
        return builtin
    if not exchange:
        if code.startswith(("60", "68", "50", "51", "52", "56", "58")):
            exchange = "sh"
        elif code.startswith(("00", "30", "39", "15", "16")):
            exchange = "sz"
        elif code.startswith(("43", "83", "87", "88", "89", "92")):
            exchange = "bj"
        elif code.startswith("93"):
            exchange = "csi"
        else:
            return None
    return f"{code}.{exchange.upper()}", code, exchange + code


def market_detail_definitions() -> tuple[tuple[str, str, str], ...]:
    definitions = dict(_BUILTIN)
    with read_only_connection() as db:
        layouts = db.execute(
            "SELECT DISTINCT groups_json FROM user_research_market_layouts WHERE market_id='aShare'"
        ).fetchall()
    for layout in layouts:
        for group in json.loads(layout["groups_json"] or "null") or []:
            for row in group.get("rows", []):
                if instrument := resolve_layout_instrument(row):
                    definitions.setdefault(instrument[0], instrument)
    return tuple(definitions.values())
