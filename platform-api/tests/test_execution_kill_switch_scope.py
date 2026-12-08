"""Kill switches pause new exposure; they must never trap an existing position."""

import sqlite3
from types import SimpleNamespace

import pytest

from app import cross_spread_live_read_client as live
from app.execution_batches import _cross_batch_has_no_venue_exposure
from app.execution_risk import direction_opens_exposure

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "direction", ["open", "OPEN", "OPEN_LONG", "open_spread", "collect", "buy", None]
)
def test_kill_switch_scopes_exposure_increasing_directions(direction):
    assert direction_opens_exposure(direction) is True


@pytest.mark.parametrize("direction", ["close", "CLOSE_SHORT", "close_position"])
def test_kill_switch_never_scopes_closing_directions(direction):
    assert direction_opens_exposure(direction) is False


class _LiveReadError(Exception):
    pass


def _failed_batch(
    *,
    bybit_leg: str = "rejected",
    mt5_leg: str = "rejected",
    manual: int = 0,
    strategy_key: str = "cross_venue_spread",
) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE execution_batches "
        "(id TEXT, strategy_key TEXT, status TEXT, requires_manual_intervention INTEGER)"
    )
    db.execute(
        "CREATE TABLE execution_batch_legs "
        "(batch_id TEXT, role TEXT, account_id TEXT, instrument_id TEXT, status TEXT)"
    )
    db.execute(
        "INSERT INTO execution_batches VALUES (?, ?, ?, ?)",
        ("batch-1", strategy_key, "failed", manual),
    )
    for role, account_id, status in (
        ("bybit_leg", "acc-bybit", bybit_leg),
        ("mt5_leg", "acc-mt5", mt5_leg),
    ):
        db.execute(
            "INSERT INTO execution_batch_legs VALUES (?, ?, ?, ?, ?)",
            ("batch-1", role, account_id, "inst-xau", status),
        )
    return db


def _positions(rows):
    def reader(account_id):
        return [
            SimpleNamespace(account_id=account, instrument_id=instrument, net_quantity=quantity)
            for account, instrument, quantity in rows
            if account == account_id
        ]

    return reader


@pytest.fixture(autouse=True)
def _live_read_error(monkeypatch):
    monkeypatch.setattr(live, "CrossSpreadLiveReadError", _LiveReadError)


def test_releases_when_both_venues_report_no_position(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([]))
    assert _cross_batch_has_no_venue_exposure(_failed_batch(), "batch-1") is True


def test_keeps_the_claim_while_a_leg_still_holds_a_position(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([("acc-mt5", "inst-xau", 1)]))
    assert _cross_batch_has_no_venue_exposure(_failed_batch(), "batch-1") is False


def test_ignores_a_position_of_a_different_instrument(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([("acc-mt5", "inst-other", 5)]))
    assert _cross_batch_has_no_venue_exposure(_failed_batch(), "batch-1") is True


def test_keeps_the_claim_when_a_leg_state_is_unknown(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([]))
    batch = _failed_batch(mt5_leg="result_unknown")
    assert _cross_batch_has_no_venue_exposure(batch, "batch-1") is False


def test_never_auto_releases_a_manual_intervention_batch(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([]))
    assert _cross_batch_has_no_venue_exposure(_failed_batch(manual=1), "batch-1") is False


def test_scope_stays_limited_to_cross_venue_spread(monkeypatch):
    monkeypatch.setattr(live, "list_positions", _positions([]))
    batch = _failed_batch(strategy_key="funding_carry")
    assert _cross_batch_has_no_venue_exposure(batch, "batch-1") is False


def test_fails_closed_when_the_venue_cannot_be_read(monkeypatch):
    def unavailable(account_id):
        raise _LiveReadError("runtime unavailable")

    monkeypatch.setattr(live, "list_positions", unavailable)
    assert _cross_batch_has_no_venue_exposure(_failed_batch(), "batch-1") is False
