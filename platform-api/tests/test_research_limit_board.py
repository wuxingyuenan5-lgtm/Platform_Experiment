from __future__ import annotations

from copy import deepcopy
from typing import Any

import httpx
import pytest

from app import research_limit_board as board
from app.research_limit_reference import read_reference_close
from app.research_provider_errors import ResearchProviderError


def _review(*, date: str = "20261208") -> dict[str, Any]:
    return {
        "sentiment": {"date": date, "zt_count": 2, "dt_count": 0, "zb_count": 1},
        "limit_up": [
            {"code": "600001", "name": "甲公司", "pct": 10, "streak": 1, "first_seal": "09:30:00"},
            {"code": "600002", "name": "乙公司", "pct": 10, "streak": 2, "first_seal": "09:25:00"},
        ],
        "limit_down": [],
        "broken": [
            {
                "code": "603608",
                "name": "天创股份",
                "pct": 6.74,
                "streak": 4,
                "days": 8,
                "boards": 4,
                "last_break": "13:06",
            }
        ],
        "kpl": {
            "stocks": {
                "600001": {"sector": "当日KPL"},
                "603608": {"sector": "天创当日标签", "theme": "天创主题"},
            }
        },
    }


def _geese(*, date: str = "20261208") -> dict[str, Any]:
    return {
        "date": date,
        "prev_date": "20261207",
        "groups": [
            {
                "key": "4进5",
                "label": "4进5",
                "total": 1,
                "promoted": 0,
                "rate": 0,
                "stocks": [{"code": "603608", "name": "天创股份", "status": "broken", "streak": 4}],
            },
            {
                "key": "1进2",
                "label": "1进2",
                "total": 1,
                "promoted": 1,
                "rate": 1,
                "stocks": [{"code": "600001", "name": "甲公司", "status": "promoted", "streak": 1}],
            },
            {
                "key": "首板",
                "label": "首板",
                "total": 1,
                "promoted": 1,
                "rate": 1,
                "stocks": [{"code": "600001", "name": "甲公司", "status": "promoted", "streak": 1}],
            },
        ],
    }


def _market(*, date: str = "20261208") -> dict[str, Any]:
    return {
        "date": date,
        "dashboard": {"short": {"temp": 0, "dm": None}},
        "breadth": {"up": 0, "down": 0},
        "turnover": {"value": 0},
    }


def _client(payloads: dict[str, dict[str, Any]]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        key = request.url.path.rsplit("/", 1)[-1]
        return (
            httpx.Response(200, json=payloads[key], request=request)
            if key in payloads
            else httpx.Response(404, request=request)
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_read_reference_close_uses_current_kpl_sector_priority_and_preserves_zero() -> None:
    with _client({"review": _review(), "geese": _geese(), "market": _market()}) as client:
        snapshot = read_reference_close(client, "20261208")
    assert snapshot["pools"]["up"][0]["sector"] == "当日KPL"
    assert snapshot["pools"]["broken"][0]["sector"] == "天创当日标签"
    assert snapshot["metricsRaw"]["temperature"] == 0
    assert snapshot["metricsRaw"]["turnover"] == 0
    assert snapshot["metricsRaw"]["bigLoss"] is None


def test_read_reference_close_rejects_wrong_source_date_and_incomplete_pool() -> None:
    with (
        _client(
            {"review": _review(date="20261207"), "geese": _geese(), "market": _market()}
        ) as client,
        pytest.raises(ValueError, match="date mismatch"),
    ):
        read_reference_close(client, "20261208")
    incomplete = _review()
    incomplete["sentiment"]["zb_count"] = 2
    with (
        _client({"review": incomplete, "geese": _geese(), "market": _market()}) as client,
        pytest.raises(ValueError, match="broken total/list mismatch"),
    ):
        read_reference_close(client, "20261208")


def test_ladder_preserves_published_denominator_when_the_named_list_differs() -> None:
    geese = _geese()
    geese["groups"][1].update(total=3, rate=0.3333)
    with _client({"review": _review(), "geese": geese, "market": _market()}) as client:
        group = read_reference_close(client, "20261208")["groups"][1]
    assert (group["promoted"], group["total"], group["rate"]) == (1, 3, 33.33)
    assert len(group["stocks"]) == 1


def test_get_limit_board_uses_snapshot_metric_pairs_and_excludes_nonconsecutive_tianchuang(
    monkeypatch,
) -> None:
    with _client({"review": _review(), "geese": _geese(), "market": _market()}) as client:
        snapshot = read_reference_close(client, "20261208")
    snapshot["metricPairs"] = {"promotionRate": {"current": 0, "previous": 12.34}}
    previous = deepcopy(snapshot)
    previous["date"], previous["previousDate"] = "20261207", None
    snapshot["previousDate"] = "20261207"
    monkeypatch.setattr(
        board, "read_local_json", lambda _: {"days": {"20261208": snapshot, "20261207": previous}}
    )
    board._read_archive.cache_clear()
    result = board.get_limit_board("20261208")
    assert result["metrics"]["promotionRate"] == {"current": 0, "previous": 12.34}
    first = next(group for group in result["groups"] if group["level"] == 0)
    assert "603608" not in {row["code"] for row in first["stocks"]}


def test_get_limit_board_rejects_unvalidated_date(monkeypatch) -> None:
    monkeypatch.setattr(board, "read_local_json", lambda _: {"days": {}})
    board._read_archive.cache_clear()
    with pytest.raises(ResearchProviderError, match="archive_unavailable"):
        board.get_limit_board("2099-01-01")


def test_legacy_promotion_comparison_uses_the_selected_days_prior_pool(monkeypatch) -> None:
    with _client({"review": _review(), "geese": _geese(), "market": _market()}) as client:
        current = read_reference_close(client, "20261208")
    current.pop("metricPairs")
    prior = deepcopy(current)
    prior["previousDate"] = "2026-12-04"
    earlier = deepcopy(prior)
    earlier["pools"]["up"] = earlier["pools"]["up"][:1]
    earlier["totals"]["up"] = 1
    days = {"2026-12-08": current, "2026-12-07": prior, "2026-12-04": earlier}
    monkeypatch.setattr(board, "read_local_json", lambda _: {"days": days})
    board._read_archive.cache_clear()
    assert board.get_limit_board("2026-12-08")["metrics"]["promotionRate"] == {
        "current": 50,
        "previous": 50,
    }
    assert board.get_limit_board("2026-12-07")["metrics"]["promotionRate"]["current"] == 100
