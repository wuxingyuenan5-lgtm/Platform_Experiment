from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.database import connection, initialize_database
from app.database_bootstrap import bootstrap_database
from app.research_a_share_repository import (
    repair_premature_choice_closes,
    write_market_archive,
    write_price_archive,
)
from app.research_provider_choice import choice_daily_close
from app.schema_migrations import apply_migrations
from scripts.import_vibe_a_share_history import _market_record, _price_record


def database() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    bootstrap_database(db)
    apply_migrations(db)
    return db


def test_market_archive_preserves_decimal_and_conflicting_evidence() -> None:
    db = database()
    source = (
        "all_a",
        datetime(2026, 10, 9).date(),
        {
            "total_amount_100m": Decimal("1234567890.123456789"),
            "advance": 3000,
            "decline": 2000,
            "flat": 100,
            "limit_up": 80,
            "limit_down": 10,
            "market_breadth": Decimal("19.6078431372549"),
            "raw_fields": {"AMT": "1234567890.123456789"},
            "source_code": "B_001071",
        },
        "choice-cses-market-history",
    )
    row = _market_record(source)
    assert write_market_archive(row, db=db) == "inserted"
    assert write_market_archive(row, db=db) == "skipped"
    stored = db.execute(
        "SELECT amount_yuan,payload_json FROM research_a_share_market_archive"
    ).fetchone()
    assert stored["amount_yuan"] == "123456789012345678.900000000"
    assert "raw_fields" in stored["payload_json"]

    changed = {**row, "amount_yuan": Decimal("1")}
    assert write_market_archive(changed, db=db) == "conflict"
    conflict = db.execute(
        "SELECT existing_payload_json,incoming_payload_json FROM research_a_share_archive_conflicts"
    ).fetchone()
    assert json.loads(conflict["existing_payload_json"])["amount_yuan"] == stored["amount_yuan"]
    assert json.loads(conflict["incoming_payload_json"])["amount_yuan"] == "1"
    current = db.execute("SELECT amount_yuan FROM research_a_share_market_archive").fetchone()[0]
    assert current == stored["amount_yuan"]


def test_price_archive_keeps_source_identity_and_null_conflict_prices() -> None:
    db = database()
    base = {
        "instrument_code": "BK0448",
        "trade_date": "2026-10-09",
        "close": Decimal("25281.0500000000"),
        "source_name": "东方财富行业板块每日15:05后写入",
        "definition_version": "exact-board-price-v1",
        "industry_level": "eastmoney-board",
        "payload": {"board_code": "BK0448", "conflict": False},
    }
    assert write_price_archive(base, db=db) == "inserted"
    assert write_price_archive(base, db=db) == "skipped"
    second_source = {**base, "source_name": "东方财富行业板块每日15:20写入"}
    assert write_price_archive(second_source, db=db) == "inserted"
    assert db.execute("SELECT COUNT(*) FROM research_a_share_price_history").fetchone()[0] == 2
    assert write_price_archive({**base, "close": Decimal("1")}, db=db) == "conflict"
    conflict = db.execute(
        "SELECT existing_payload_json,incoming_payload_json "
        "FROM research_a_share_archive_conflicts WHERE table_name='price'"
    ).fetchone()
    assert json.loads(conflict["existing_payload_json"])["close"] == "25281.0500000000"
    assert json.loads(conflict["incoming_payload_json"])["close"] == "1"

    innovation = _price_record(
        "BK1106",
        (
            datetime(2026, 10, 9).date(),
            "innovation-v1",
            "eastmoney",
            datetime(2026, 10, 9, 7, 10, tzinfo=UTC),
            {"收盘价": "1512.2600000000", "成交额": "60295035333.0000000000"},
        ),
    )
    assert innovation["close"] == "1512.2600000000"


def test_choice_reference_price_has_independent_instrument_identity() -> None:
    row = _price_record(
        "801102.SWI",
        (datetime(2026, 10, 9).date(), "123.4500", "Choice CSD", datetime.now(UTC)),
    )
    assert row["instrument_code"] == "801102.SWI"
    assert row["close"] == "123.4500"
    assert row["definition_version"] == "choice-csd-daily-close-v1"
    assert row["industry_level"] == "swi-l1"


def test_price_archive_treats_equal_decimal_representations_as_idempotent() -> None:
    db = database()
    base = {
        "instrument_code": "801102.SWI",
        "trade_date": "2026-10-09",
        "close": "8570.5100",
        "source_name": "choice-csd-close-801102.SWI",
        "definition_version": "choice-csd-daily-close-v1",
        "industry_level": "swi-l1",
        "payload": {"close": "8570.5100", "imported": True},
    }
    assert write_price_archive(base, db=db) == "inserted"
    assert (
        write_price_archive(
            {**base, "close": Decimal("8570.51"), "payload": {"close": "8570.51"}}, db=db
        )
        == "skipped"
    )
    assert db.execute("SELECT COUNT(*) FROM research_a_share_archive_conflicts").fetchone()[0] == 0


@pytest.fixture
def choice_conflict(monkeypatch):
    initialize_database()
    day = "2026-12-07"
    with connection() as db:
        for hour, value in (("07", "5393.986"), ("09", "5393.98")):
            prefix = f"{day}T{hour}:10:"
            db.execute(
                "INSERT INTO research_a_share_refresh_runs VALUES(?,?,?,?,'partial',NULL,NULL)",
                (f"a-share-{hour}", day, prefix + "00+00:00", prefix + "30+00:00"),
            )
            monkeypatch.setattr(
                "app.research_a_share_repository._now", lambda at=prefix: at + "10+00:00"
            )
            write_price_archive(
                {
                    "instrument_code": "801102.SWI",
                    "trade_date": day,
                    "close": value,
                    "source_name": "choice-css-close-801102.SWI",
                    "definition_version": "choice-css-daily-close-v1",
                    "industry_level": "swi-l1",
                    "payload": {"instrumentCode": "801102.SWI", "tradeDate": day, "close": value},
                },
                db=db,
            )
        return dict(db.execute("SELECT * FROM research_a_share_archive_conflicts").fetchone())


def test_choice_correction_preserves_times_and_both_responses(choice_conflict):
    key = choice_conflict["id"]
    preview = repair_premature_choice_closes((key,))
    assert preview == {key: ("2026-12-07", "5393.986", "5393.98")}
    with connection() as db:
        assert db.execute("SELECT close FROM research_a_share_price_history").fetchone()[0] == (
            "5393.986"
        )
    assert repair_premature_choice_closes((key,), dry_run=False) == preview
    with connection() as db:
        price = db.execute("SELECT * FROM research_a_share_price_history").fetchone()
        assert price["close"] == json.loads(price["payload_json"])["close"] == "5393.98"
        assert price["imported_at"] == "2026-12-07T07:10:10+00:00"
        evidence = db.execute("SELECT * FROM research_a_share_archive_conflicts").fetchone()
        assert dict(evidence) == {**choice_conflict, "reason": "premature_close_corrected"}
    with pytest.raises(ValueError):
        repair_premature_choice_closes((key,), dry_run=False)


@pytest.mark.parametrize(
    "invalid",
    [
        "DELETE FROM research_a_share_refresh_runs WHERE run_id='a-share-09'",
        "UPDATE research_a_share_refresh_runs SET started_at='2026-12-07T08:14:59+00:00' "
        "WHERE run_id='a-share-09'",
        "UPDATE research_a_share_price_history SET close='5393.987'",
        "UPDATE research_a_share_archive_conflicts SET incoming_payload_json="
        "json_set(incoming_payload_json,'$.source_name','other')",
        "UPDATE research_a_share_archive_conflicts SET incoming_payload_json="
        "json_set(incoming_payload_json,'$.payload.tradeDate','2026-12-06')",
        "INSERT INTO research_a_share_archive_conflicts SELECT NULL,table_name,natural_key,"
        "existing_payload_json,'{}',source_name,reason,observed_at "
        "FROM research_a_share_archive_conflicts",
    ],
)
def test_choice_correction_rejects_uncertain_inputs(choice_conflict, invalid):
    with connection() as db:
        db.execute(invalid)
    with pytest.raises(ValueError):
        repair_premature_choice_closes((choice_conflict["id"],), dry_run=False)
    with connection() as db:
        reason = db.execute("SELECT reason FROM research_a_share_archive_conflicts").fetchone()[0]
        assert reason == "natural_key_conflict"


def test_choice_provider_is_timeout_safe_and_does_not_forward_child_output(
    monkeypatch, tmp_path
) -> None:
    (tmp_path / "EmQuantAPI.py").write_text("# fixture", encoding="utf-8")

    def timeout(*args, **kwargs):
        raise __import__("subprocess").TimeoutExpired(args[0], 1)

    monkeypatch.setattr("app.research_provider_choice.subprocess.run", timeout)
    assert choice_daily_close("2026-10-09", sdk_root=tmp_path, timeout_seconds=1) is None


def test_choice_provider_accepts_choice_slash_date_index(tmp_path, monkeypatch) -> None:
    # The fake SDK must neither consult nor record requests in the user's ledger.
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "EmQuantAPI.py").write_text(
        """import pandas as pd
class Result:
    ErrorCode = 0
class c:
    @staticmethod
    def start(): return Result()
    @staticmethod
    def stop(): return Result()
    @staticmethod
    def css(*args, **kwargs):
        return pd.DataFrame({'DATES':['2026/10/09'],'CLOSE':['8570.51']}, index=['801102.SWI'])
""",
        encoding="utf-8",
    )
    assert choice_daily_close("2026-10-09", sdk_root=tmp_path, timeout_seconds=10) == Decimal(
        "8570.51"
    )


def test_amount_twenty_day_average_before_pagination_and_nulls(monkeypatch):
    from contextlib import contextmanager
    from datetime import date, timedelta

    from app import research_a_share_repository as repo

    db = database()
    for i in range(25):
        write_market_archive(
            {
                "universe_key": "all_a",
                "trade_date": (date(2026, 9, 1) + timedelta(days=i)).isoformat(),
                "amount_yuan": Decimal(i + 1),
                "source_name": "test",
                "definition_version": "test",
                "payload": {},
            },
            db=db,
        )

    @contextmanager
    def connection():
        yield db

    monkeypatch.setattr(repo, "connection", connection)
    page = repo.read_market_amount_page(2, 5)
    assert page["rows"][0]["amount20dAverageYuan"] == Decimal("10.5")
    assert page["rows"][1]["amount20dAverageYuan"] is None
    assert repo.read_market_amount_page(1, 5)["rows"][0]["amount20dAverageYuan"] == Decimal("15.5")
    db.execute(
        "UPDATE research_a_share_market_archive SET amount_yuan=NULL WHERE trade_date='2026-09-10'"
    )
    assert repo.read_market_amount_page(1, 5)["rows"][0]["amount20dAverageYuan"] is None


def test_limit_down_confirmation_requires_all_receipts_and_retains_both_observations(monkeypatch):
    from hashlib import sha256

    from app import database_connection, research_local_data
    from app import research_a_share_repository as repo

    db = database()
    day = "2026-11-19"
    row = dict(
        universe_key="all_a",
        trade_date=day,
        up=617,
        down=4720,
        flat=43,
        source_name="东方财富全市场延迟行情 / 涨跌停池",
        definition_version="platform-daily-v1",
        amount_yuan="1307699711133.24",
        limit_up=23,
        limit_down=68,
        payload=dict(date=day, universe="all_a", limit_up=23, limit_down=68),
    )
    monkeypatch.setattr(repo, "_now", lambda: "2026-11-19T08:16:14+00:00")
    assert write_market_archive(row, db=db) == "inserted"
    monkeypatch.setattr(repo, "_now", lambda: "2026-11-19T10:10:30+00:00")
    assert (
        write_market_archive(
            {**row, "limit_down": 0, "payload": {**row["payload"], "limit_down": 0}}, db=db
        )
        == "conflict"
    )
    db.commit()
    before = dict(db.execute("SELECT * FROM research_a_share_archive_conflicts").fetchone())
    monkeypatch.setattr(repo, "connection", lambda: db)
    monkeypatch.setattr(database_connection, "read_only_connection", lambda: db)
    pages = {
        "https://www.ppfoo.com/shortline/20261119.html": (
            "短线博弈 · 2026-11-19 东方财富涨停 / 跌停 / 炸板池 11-19（23涨停/68跌停/3板）"
        ),
        "https://fearandgreed.cn/d/2026-11-19": (
            "2026 年 11 月 19 日 A股情绪日报 涨跌家数 617 /"
            " 4720 上涨 / 下跌 涨停 / 跌停 23 / 68 含 ST"
        ),
        "https://quantagent.chat/market/limit-board/2026-11-19": (
            "2026-11-19 A股涨停 23 家、跌停 68 家、炸板 24 家"
        ),
    }

    def proof(_path):
        return {k: dict(body=v, sha256=sha256(v.encode()).hexdigest()) for k, v in pages.items()}

    monkeypatch.setattr(research_local_data, "read_local_json", proof)
    key = before["id"]
    assert repo.confirm_archived_limit_down(key) == (day, 68)
    url = next(iter(pages))
    original = pages[url]
    pages[url] = original.replace("68跌停", "72跌停")
    with pytest.raises(ValueError, match="disagree"):
        repo.confirm_archived_limit_down(key, dry_run=False)
    assert dict(db.execute("SELECT * FROM research_a_share_archive_conflicts").fetchone()) == before
    pages[url] = original
    assert repo.confirm_archived_limit_down(key, dry_run=False) == (day, 68)
    assert dict(db.execute("SELECT * FROM research_a_share_archive_conflicts").fetchone()) == {
        **before,
        "reason": "market_pool_verified",
    }
    with pytest.raises(ValueError, match="unresolved"):
        repo.confirm_archived_limit_down(key, dry_run=False)
