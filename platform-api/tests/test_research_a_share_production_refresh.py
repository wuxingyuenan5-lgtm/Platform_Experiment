import asyncio
from contextlib import nullcontext
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app import research_a_share_refresh
from app.research_a_share_repository import _index_table_snapshot
from app.research_a_share_refresh import _daily_market_archive_row, _scheduled_refresh_due


def test_market_detail_snapshot_uses_only_ordered_real_closes_for_signals() -> None:
    history = [
        {"observedAt": f"2026-10-{day:02d}", "close": str(day)}
        for day in range(12, 0, -1)
    ]
    result = _index_table_snapshot({"code": "000300", "history": history})
    assert result["observationDate"].isoformat() == "2026-10-12"
    assert result["spark90d"] == [Decimal(day) for day in range(1, 13)]
    assert result["signals"]["d10"] == "▲"
    assert result["signals"]["d20"] is None
    assert "history" not in result


def test_daily_archive_keeps_limit_pool_on_matching_all_a_date_only() -> None:
    rows = [
        SimpleNamespace(return_pct=Decimal("1"), turnover_yuan=Decimal("100")),
        SimpleNamespace(return_pct=Decimal("-1"), turnover_yuan=Decimal("50")),
    ]
    emotion = SimpleNamespace(
        trade_date=datetime(2026, 10, 9).date(), limit_up_count=72, limit_down_count=11
    )
    all_a = _daily_market_archive_row("all_a", "2026-10-09", rows, emotion)
    sh_sz = _daily_market_archive_row("sh_sz_a", "2026-10-09", rows, emotion)
    stale = _daily_market_archive_row("all_a", "2026-10-10", rows, emotion)

    assert (all_a["limit_up"], all_a["limit_down"], all_a["quality_status"]) == (
        72,
        11,
        "ready",
    )
    assert (sh_sz["limit_up"], sh_sz["limit_down"], sh_sz["quality_status"]) == (
        None,
        None,
        "ready",
    )
    assert (stale["limit_up"], stale["limit_down"], stale["quality_status"]) == (
        None,
        None,
        "partial",
    )


def test_scheduled_a_share_refresh_requires_completed_china_session(monkeypatch) -> None:
    monkeypatch.setattr(research_a_share_refresh, "read_only_connection", lambda: nullcontext(None))
    monkeypatch.setattr(
        research_a_share_refresh,
        "calendar_snapshot",
        lambda _db, _today: {"days": ["2026-09-07", "2026-09-24"]},
    )
    # 2026-09-06 is Sunday in Asia/Shanghai.
    assert _scheduled_refresh_due(datetime(2026, 9, 6, 8, tzinfo=UTC)) is False
    # Monday 15:04 Shanghai is not a completed daily close.
    assert _scheduled_refresh_due(datetime(2026, 9, 7, 7, 4, tzinfo=UTC)) is False
    # Monday 15:09 Shanghai is not yet eligible; the owned daily trigger is 15:10.
    assert _scheduled_refresh_due(datetime(2026, 9, 7, 7, 9, tzinfo=UTC)) is False
    assert _scheduled_refresh_due(datetime(2026, 9, 7, 7, 10, tzinfo=UTC)) is True
    # Friday 15:10 is not eligible when the exchange calendar marks a holiday.
    assert _scheduled_refresh_due(datetime(2026, 9, 25, 7, 10, tzinfo=UTC)) is False


def test_periodic_worker_retries_after_unexpected_refresh_exception(monkeypatch) -> None:
    calls = 0
    sleeps = 0

    async def refresh() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient database failure")
        raise asyncio.CancelledError

    async def sleep(_: float) -> None:
        nonlocal sleeps
        sleeps += 1

    monkeypatch.setattr(research_a_share_refresh, "refresh_a_share_research", refresh)
    async def backfill() -> None:
        return None

    monkeypatch.setattr(research_a_share_refresh, "refresh_new_market_rows", backfill)
    monkeypatch.setattr(research_a_share_refresh, "_wait_for_layout_or_interval", sleep)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(research_a_share_refresh._run_periodic(900))

    assert calls == 2
    assert sleeps == 1


def test_polling_wakes_at_daily_start_and_close_confirmation_boundary():
    from app.research_a_share_refresh import _next_refresh_delay

    assert _next_refresh_delay("not_due", 900, datetime(2026, 10, 29, 7, 9, 30, tzinfo=UTC)) == 30
    assert _next_refresh_delay("partial", 900, datetime(2026, 10, 29, 8, 14, 45, tzinfo=UTC)) == 15
    assert _next_refresh_delay("partial", 900, datetime(2026, 10, 29, 8, 16, tzinfo=UTC)) == 900
    assert _next_refresh_delay("ready", 900, datetime(2026, 10, 29, 8, 14, 45, tzinfo=UTC)) == 900


def test_limit_artifact_periodic_skips_complete_local_day(monkeypatch):
    calls = []
    monkeypatch.setattr("app.research_limit_board.limit_board_ready", lambda _: True)
    monkeypatch.setattr("app.research_limit_board.archived_limit_dates", lambda: ["2026-12-08"])
    monkeypatch.setattr("app.research_limit_sector_reference.ready_limit_sector_reference", lambda _: True)
    monkeypatch.setattr(
        "app.research_limit_board.refresh_limit_board", lambda **_: calls.append("board")
    )
    monkeypatch.setattr(
        "app.research_limit_sector_reference.refresh_limit_sector_reference", calls.append
    )

    research_a_share_refresh._refresh_limit_artifacts_once("2026-12-08")

    assert calls == []


def test_limit_artifact_periodic_repairs_missing_rankings_and_skips_future_dates(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "app.research_limit_board.archived_limit_dates",
        lambda: ["2026-12-09", "2026-12-08", "2026-12-07", "2026-12-04"],
    )
    monkeypatch.setattr(
        "app.research_limit_board.refresh_limit_board",
        lambda **kwargs: calls.append(kwargs),
    )

    monkeypatch.setattr("app.research_limit_board.limit_board_ready", lambda _: False)
    monkeypatch.setattr(
        "app.research_limit_sector_reference.ready_limit_sector_reference",
        lambda day: day == "2026-12-08",
    )
    monkeypatch.setattr(
        "app.research_limit_sector_reference.refresh_limit_sector_reference", calls.append
    )

    research_a_share_refresh._refresh_limit_artifacts_once("2026-12-08")
    assert calls == [{"through": "2026-12-08"}, "2026-12-07", "2026-12-04"]


def test_limit_artifact_periodic_waits_for_current_board_archive(monkeypatch):
    calls = []
    monkeypatch.setattr("app.research_limit_board.limit_board_ready", lambda _: True)
    # The board provider has not published the close yet, so this day is not
    # available through archived_limit_dates and must not be snapshotted as an
    # empty sector ranking.
    monkeypatch.setattr("app.research_limit_board.archived_limit_dates", lambda: [])
    monkeypatch.setattr(
        "app.research_limit_sector_reference.ready_limit_sector_reference", lambda _: False
    )
    monkeypatch.setattr(
        "app.research_limit_sector_reference.refresh_limit_sector_reference", calls.append
    )

    research_a_share_refresh._refresh_limit_artifacts_once("2026-12-08")

    assert calls == []


def test_limit_artifact_latest_day_waits_for_close_and_uses_calendar(monkeypatch):
    class _Db:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(research_a_share_refresh, "read_only_connection", lambda: _Db())
    monkeypatch.setattr(
        research_a_share_refresh,
        "calendar_snapshot",
        lambda *_: {"days": ["2026-12-07", "2026-12-08"]},
    )
    before_close = datetime(2026, 12, 8, 7, 34, tzinfo=UTC)
    after_close = datetime(2026, 12, 8, 7, 35, tzinfo=UTC)

    assert research_a_share_refresh._latest_closed_limit_day(before_close) == "2026-12-07"
    assert research_a_share_refresh._latest_closed_limit_day(after_close) == "2026-12-08"


def test_incomplete_refresh_keeps_previous_closed_modules_and_pool(tmp_path, monkeypatch):
    from app import research_a_share_repository as repo
    from app.config import get_settings
    from app.database import initialize_database
    from app.research_data_schemas import AShareDashboardResponse, ResearchModuleResult, ResearchSourceMeta

    monkeypatch.setattr(get_settings(), "database_path", str(tmp_path / "retained-close.db"))
    initialize_database()
    close = datetime(2026, 12, 3, 7, tzinfo=UTC)
    premature = datetime(2026, 12, 4, 2, tzinfo=UTC)
    repo.start_refresh("closed-test", "2026-12-03")
    for key in ("stocks", "stock_pool", "breadth", "emotion", "shenwan", "crowding"):
        repo.write_dataset(key, {"closed": True}, source="verified close", run_id="closed-test",
                           observed_at=close.isoformat())
    repo.start_refresh("premature-test", None)
    partial = ResearchModuleResult(
        meta=ResearchSourceMeta(source="incomplete", source_timestamp=premature, fetched_at=premature, status="partial"),
        data={"closed": False},
    )
    failed = ResearchModuleResult(meta=partial.meta.model_copy(update={"status": "error"}), data=None)
    dashboard = AShareDashboardResponse(
        generated_at=premature, market_detail=ResearchModuleResult(meta=partial.meta, data=[]),
        breadth=failed, emotion=partial, shenwan=partial, crowding=partial,
    )
    repo.publish_refresh("premature-test", dashboard, pool={"stocks": [], "meta": {"status": "partial"}},
                         datasets=[("stocks", {"closed": False}, "unconfirmed")], histories=[],
                         trade_date=None, status="partial", retain_closed_snapshots=True)
    for key in ("stocks", "stock_pool", "breadth", "emotion", "shenwan", "crowding"):
        assert repo.read_dataset(key) == {"closed": True}
        assert repo.read_dataset_metadata(key)["status"] == "ready"
    assert repo.read_dataset_metadata("market_detail")["status"] == "partial"
