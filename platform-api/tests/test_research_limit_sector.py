from __future__ import annotations

import pytest

from app import research_limit_sector as module
from app import research_limit_sector_reference as archive
from app.research_provider_errors import ResearchProviderError


def _row(code: str, name: str, pct: float, *, codes=None, zt=None):
    row = {
        "code": code,
        "name": name,
        "pct": pct,
        "lead": None,
        "lead_pct": None,
        "up": 2,
        "down": 1,
        "zt": zt,
    }
    if codes is not None:
        row["codes"] = codes
    return row


def _reference(day: str = "2026-12-08") -> dict:
    daily = {
        "date": day.replace("-", ""),
        "label": "行业板块",
        "count": 3,
        "top": [_row("BK01", "甲", 3.0), _row("BK02", "乙", 3.0)],
        "bottom": [_row("BK03", "丙", -0.5), _row("BK04", "丁", -2.0)],
    }
    matrix = {
        "columns": [
            {
                "date": "2026-12-04",
                "top": [_row("BK10", "旧涨", 4.0)],
                "bottom": [_row("BK12", "旧跌大", -3.0), _row("BK11", "旧跌小", -1.0)],
            },
            {
                "date": day,
                "top": [_row("BK01", "甲", 3.0)],
                "bottom": [_row("BK22", "矩阵跌小", -1.0), _row("BK21", "矩阵跌大", -3.0)],
            },
        ],
    }
    return {
        "date": day,
        "kinds": {"industry": daily},
        "matrices": {"industry": matrix},
        "members": {"BK01": ["600000", "000001"]},
    }


def test_get_limit_sectors_returns_today_and_independent_matrix_contract(monkeypatch):
    monkeypatch.setattr(module, "read_reference", lambda day: _reference(day))
    result = module.get_limit_sectors("2026-12-08", "industry")
    assert result["today"]["date"] == "2026-12-08"
    assert result["today"]["label"] == "行业板块"
    assert result["today"]["count"] == 3
    assert [row["code"] for row in result["today"]["top"]] == ["BK01", "BK02"]
    assert [row["code"] for row in result["today"]["bottom"]] == ["BK03", "BK04"]
    assert [day["date"] for day in result["days"]] == ["2026-12-04", "2026-12-08"]
    assert result["memberships"] == {"BK01": ["600000", "000001"]}


def test_get_limit_sectors_rejects_invalid_kind_and_wrong_date(monkeypatch):
    monkeypatch.setattr(module, "read_reference", lambda day: _reference("2026-12-08"))
    with pytest.raises(ValueError, match="invalid board classification"):
        module.get_limit_sectors("2026-12-08", "unknown")
    with pytest.raises(ResearchProviderError):
        module.get_limit_sectors("2026-12-09", "industry")


def test_empty_daily_board_keeps_matrix_and_zt_missing_is_none(monkeypatch):
    payload = _reference()
    payload["kinds"]["industry"]["top"] = []
    payload["kinds"]["industry"]["bottom"] = []
    payload["kinds"]["industry"]["count"] = 0
    monkeypatch.setattr(module, "read_reference", lambda day: payload)
    result = module.get_limit_sectors("2026-12-08", "industry")
    assert result["today"]["count"] == 0
    assert result["today"]["top"] == []
    assert result["today"]["bottom"] == []
    assert result["days"] and result["days"][0]["top"]


def test_membership_contract_is_code_keyed(monkeypatch):
    payload = _reference()
    payload["members"] = {"pt02GN0001": ["600001"], "BK01": ["600000"]}
    monkeypatch.setattr(module, "read_reference", lambda day: payload)
    result = module.get_limit_sectors("2026-12-08", "industry")
    assert result["memberships"] == payload["members"]


def test_daily_ties_preserve_source_order_while_matrix_reverses_and_keeps_missing_counts(
    monkeypatch,
):
    record = _reference()
    rows = [
        _row("first", "甲", -3, codes=["600000", "600001"]),
        _row("second", "乙", -3, zt=0),
        _row("third", "丙", -1),
    ]
    record["kinds"]["industry"]["bottom"] = rows
    record["matrices"]["industry"]["columns"][-1]["bottom"] = rows
    monkeypatch.setattr(module, "read_reference", lambda _: record)
    monkeypatch.setattr(
        module, "get_limit_board", lambda _: {"pools": {"up": [{"code": "600001"}]}}
    )
    result = module.get_limit_sectors(record["date"], "industry")
    assert [(r["code"], r["limitUp"]) for r in result["today"]["bottom"]] == [
        ("third", None),
        ("first", 1),
        ("second", 0),
    ]
    assert [r["code"] for r in result["days"][-1]["bottom"]] == ["third", "second", "first"]


def test_bad_last_category_preserves_existing_published_archive(monkeypatch):
    from datetime import datetime

    from app.research_provider_errors import ResearchProviderError

    written = []
    monkeypatch.setattr(archive, "write_local_json", lambda *args: written.append(args))
    monkeypatch.setattr(archive, "get_limit_board", lambda _: {"pools": {"up": []}, "groups": []})

    async def rankings(_client, params, _headers):
        wrong = params["fs"].startswith("m:90+t:1") and params["po"] == "0"
        stamp = datetime(2026, 12, 9 if wrong else 8, 15, tzinfo=archive.CHINA)
        row = dict(
            f124=int(stamp.timestamp()),
            f12="BK001",
            f14="测试",
            f3=2,
            f104=1,
            f105=2,
            f106=1,
            f128="股票",
            f136=2,
        )
        return {"data": {"total": 1, "diff": [row]}}

    monkeypatch.setattr(archive, "_eastmoney_clist", rankings)
    with pytest.raises(ResearchProviderError, match="sector_session_mismatch"):
        archive.refresh_limit_sector_reference("2026-12-08")
    assert written == []
