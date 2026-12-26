from datetime import date

import pytest

from app import research_limit_board as board
from app.research_provider_a_share import AShareResearchProvider
from app.research_provider_errors import ResearchProviderError

DAY = "2026-12-21"
PRIOR = "2026-12-18"


@pytest.fixture(autouse=True)
def isolated_archive(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))


def pools():
    return dict(
        date=DAY,
        previousDate=PRIOR,
        zt=[
            dict(
                c="600001",
                n="*ST甲",
                lbc=2,
                p=5580,
                zdp=10.06,
                amount=2500000,
                fund=750000,
                fbt=92500,
                lbt=100001,
                zbc=1,
                hybk="行业",
                zttj={"days": 3, "ct": 2},
            ),
            dict(c="000006", n="首板", lbc=1),
        ],
        zb=[dict(c="000002", n="ST乙")],
        dt=[dict(c="000003", n="*ST丙")],
        previous=[
            dict(c="600001", n="*ST甲", ylbc=1, zdp=10.06),
            dict(c="600004", n="ST丁", ylbc=1, zdp=-1.02),
        ],
    )


def test_all_four_eastmoney_pools_are_used_verbatim():
    raw = pools()
    board.save_closes({DAY: raw})
    page = board.get_limit_board()
    assert "东方财富" in page["source"]
    assert page["dates"] == [DAY]
    assert page["previousDate"] == PRIOR
    assert page["metrics"]["upLimit"] == {"current": 2, "previous": None}
    assert page["metrics"]["broken"]["current"] == page["metrics"]["downLimit"]["current"] == 1
    assert page["metrics"]["promotionRate"]["current"] == 50
    assert page["history"][0]["priorReturn"] == 4.52
    up = page["pools"]["up"][0]
    assert (up["code"], up["name"], up["price"], up["firstTime"], up["lastTime"]) == (
        "600001",
        "*ST甲",
        5.58,
        "09:25:00",
        "10:00:01",
    )
    assert (up["sealRatio"], up["days"], up["boards"]) == (30, 3, 2)
    assert page["groups"][0]["promoted"] == 1
    assert page["groups"][0]["stocks"][1]["name"] == "ST丁"
    assert page["groups"][-1]["rate"] == 50
    assert board.has_limit_stock(DAY, "600004") and not board.has_limit_stock(DAY, "600005")
    assert not board.has_limit_stock(PRIOR, "600001")
    snapshot = AShareResearchProvider.emotion_from_pools(
        date.fromisoformat(DAY), board.archived_pools(DAY)
    )
    assert snapshot.limit_up_count == 2 and snapshot.limit_down_count == 1
    assert float(snapshot.seal_rate_pct) == page["metrics"]["sealRate"]["current"]
    assert float(snapshot.promotion_rate_pct) == page["metrics"]["promotionRate"]["current"]
    assert snapshot.leaders[0].security_name == "*ST甲"


def test_revision_and_previous_trading_day_are_exact():
    board.save_closes({DAY: pools()})
    assert board.get_limit_board()["metrics"]["upLimit"]["previous"] is None
    before = dict(pools(), date=PRIOR, previousDate="2026-12-17", zt=[], zb=[], previous=[])
    board.save_closes({PRIOR: before})
    assert board.get_limit_board()["metrics"]["upLimit"]["previous"] == 0
    old = board.get_limit_board(PRIOR)
    assert old["metrics"]["sealRate"]["current"] is None
    assert old["metrics"]["promotionRate"]["current"] is None
    assert [row["date"] for row in old["history"]] == [PRIOR]
    with pytest.raises(ResearchProviderError):
        board.get_limit_board("2026-12-17")


@pytest.mark.parametrize(
    "fault", ["date", "duplicate", "missing", "conflict", "empty", "invalid_level"]
)
def test_bad_batch_never_overwrites_good_snapshot(fault):
    board.save_closes({DAY: pools()})
    bad = pools()
    if fault == "date":
        bad["date"] = PRIOR
    elif fault == "duplicate":
        bad["zt"] *= 2
    elif fault == "missing":
        del bad["previous"]
    elif fault == "conflict":
        bad["dt"] = bad["zt"]
    elif fault == "empty":
        bad.update(zt=[], dt=[], zb=[])
    else:
        bad["zt"][0]["lbc"] = 0
    with pytest.raises(ResearchProviderError):
        board.save_closes({PRIOR: dict(pools(), date=PRIOR), DAY: bad})
    assert board.archived_limit_dates() == [DAY]
    assert board.archived_pools(DAY) == pools()


def test_refresh_rejects_another_day(monkeypatch):
    from app import data_audit_calendar, research_providers

    monkeypatch.setattr(data_audit_calendar, "cached_sessions", lambda _: [PRIOR, DAY])

    async def fetch(self, day):
        return date.fromisoformat(PRIOR), pools()

    monkeypatch.setattr(research_providers.FreeResearchProvider, "limit_pools", fetch)
    with pytest.raises(ResearchProviderError, match="not_ready"):
        board.refresh_limit_board(through=DAY)
    assert not board.limit_board_ready(DAY)
