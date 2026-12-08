"""Releasing a manual-intervention batch: evidence first, then the lease."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest
from fastapi import HTTPException

from app import execution_manual_release
from app.config import get_settings
from app.database import initialize_database

BATCH = "batch-manual-release"
RUN = "run-manual-release"


def _flat_evidence(**overrides: Any) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "residualExposure": "0",
        "residualCurrency": "USDT",
        "exposureQuality": "complete",
        "stepRemainderTolerance": "0.065",
        "withinStepRemainder": True,
        "workingOrders": [],
        "pendingReleases": [],
        "venueChecked": True,
        "venuePerpetualFlat": True,
        "venueError": None,
        "perpetualInstrumentIds": ["instrument_btc_usdt_perp"],
        "orders": [],
    }
    evidence.update(overrides)
    return evidence


def _seed(*, status: str = "manual_intervention") -> None:
    initialize_database()
    db = sqlite3.connect(get_settings().database_path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(
        "INSERT INTO strategy_runs (id, idempotency_key, strategy_instance_id, strategy_key,"
        " direction, status, execution_batch_id, created_at, updated_at, action, requested_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            RUN,
            f"idem-{RUN}",
            "strategy_funding_arbitrage_instance_default",
            "funding_arbitrage",
            "long",
            status,
            BATCH,
            "2026-11-16T15:30:00+00:00",
            "2026-11-16T15:30:00+00:00",
            "open",
            "demo_ceo",
        ),
    )
    db.execute(
        "INSERT INTO execution_batches (id, idempotency_key, strategy_instance_id, account_id,"
        " strategy_key, direction, status, requires_manual_intervention, failure_reason,"
        " created_at, updated_at, strategy_instruction_id)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            BATCH,
            f"idem-{BATCH}",
            "strategy_funding_arbitrage_instance_default",
            "bybit-live-main",
            "funding_arbitrage",
            "long",
            status,
            1,
            "Funding perpetual chase TTL expired after terminal cancel",
            "2026-11-16T15:30:00+00:00",
            "2026-11-16T15:30:00+00:00",
            RUN,
        ),
    )
    db.execute(
        "INSERT INTO execution_resource_claims (id, resource_key, owner_type, owner_id,"
        " account_id, venue_id, resource_category, symbol, status, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            "claim-1",
            "bybit-live-main|venue_bybit|crypto_perp|BTCUSDT",
            "batch",
            BATCH,
            "bybit-live-main",
            "venue_bybit",
            "crypto_perp",
            "BTCUSDT",
            "active",
            "2026-11-16T15:30:00+00:00",
            "2026-11-16T15:30:00+00:00",
        ),
    )
    db.execute(
        "INSERT INTO execution_balance_reservations (id, owner_type, owner_id, account_id,"
        " strategy_instance_id, instruction_id, currency, reserved_amount, status,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            "reservation-1",
            "batch",
            BATCH,
            "bybit-live-main",
            "strategy_funding_arbitrage_instance_default",
            RUN,
            "USDT",
            "66.02",
            "active",
            "2026-11-16T15:30:00+00:00",
            "2026-11-16T15:30:00+00:00",
        ),
    )
    db.commit()
    db.close()


def _row(sql: str, params: tuple = ()):  # noqa: ANN001
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, params).fetchone()
    finally:
        db.close()


def test_flat_batch_is_released_and_audited(monkeypatch):
    _seed()
    monkeypatch.setattr(
        execution_manual_release, "_build_evidence", lambda *a, **k: _flat_evidence()
    )

    result = execution_manual_release.release_manual_batch(
        batch_id=BATCH,
        reason="追价三次全部撤销，0 成交、0 现货释放，场馆无持仓无挂单",
        actor="demo_ceo",
    )

    assert result["released"] is True
    assert result["status"] == "canceled"
    assert result["previousStatus"] == "manual_intervention"
    assert result["releasedClaims"] == 1
    assert result["releasedReservations"] == 1
    assert _row("SELECT status FROM execution_batches WHERE id=?", (BATCH,))["status"] == "canceled"
    assert _row("SELECT status FROM strategy_runs WHERE id=?", (RUN,))["status"] == "failed"
    assert (
        _row("SELECT COUNT(*) AS total FROM execution_resource_claims WHERE status='active'")[
            "total"
        ]
        == 0
    )
    assert (
        _row("SELECT COUNT(*) AS total FROM execution_balance_reservations WHERE status='active'")[
            "total"
        ]
        == 0
    )
    audit = _row(
        "SELECT details_json FROM audit_events WHERE event_type='execution_batch_manual_released'"
    )
    details = json.loads(audit["details_json"])
    assert details["actor"] == "demo_ceo"
    assert details["releasedClaims"] == 1
    assert details["evidence"]["venuePerpetualFlat"] is True


def test_repeat_release_is_idempotent(monkeypatch):
    _seed()
    monkeypatch.setattr(
        execution_manual_release, "_build_evidence", lambda *a, **k: _flat_evidence()
    )
    execution_manual_release.release_manual_batch(batch_id=BATCH, reason="第一次解除")

    second = execution_manual_release.release_manual_batch(batch_id=BATCH, reason="第二次调用")

    assert second["released"] is False
    assert second["alreadyReleased"] is True


def test_batch_outside_manual_intervention_is_rejected(monkeypatch):
    _seed(status="completed")
    monkeypatch.setattr(
        execution_manual_release, "_build_evidence", lambda *a, **k: _flat_evidence()
    )

    with pytest.raises(HTTPException) as caught:
        execution_manual_release.release_manual_batch(batch_id=BATCH, reason="不该被解除")

    assert caught.value.status_code == 409
    assert caught.value.detail["code"] == "status_not_releasable"
    assert (
        _row("SELECT status FROM execution_batches WHERE id=?", (BATCH,))["status"] == "completed"
    )


@pytest.mark.parametrize(
    ("overrides", "problem"),
    [
        ({"withinStepRemainder": False, "residualExposure": "12.5"}, "exposure_not_flat"),
        (
            {"workingOrders": [{"orderId": "o-1", "orderStatus": "partially_filled"}]},
            "orders_still_working",
        ),
        (
            {"pendingReleases": [{"releaseId": "r-1", "status": "pending"}]},
            "spot_release_pending",
        ),
        ({"venuePerpetualFlat": False}, "venue_position_open"),
        ({"venuePerpetualFlat": None, "venueError": "connection refused"}, "venue_unverified"),
        ({"exposureQuality": "incomplete"}, "exposure_unverified"),
    ],
)
def test_open_or_unproven_batches_are_never_released(monkeypatch, overrides, problem):
    _seed()
    monkeypatch.setattr(
        execution_manual_release,
        "_build_evidence",
        lambda *a, **k: _flat_evidence(**overrides),
    )

    with pytest.raises(HTTPException) as caught:
        execution_manual_release.release_manual_batch(batch_id=BATCH, reason="证据不足也解除")

    assert caught.value.status_code == 409
    assert problem in caught.value.detail["problems"]
    # The lease must survive a refused release, otherwise a typo frees the desk.
    assert (
        _row("SELECT status FROM execution_batches WHERE id=?", (BATCH,))["status"]
        == "manual_intervention"
    )
    assert (
        _row("SELECT COUNT(*) AS total FROM execution_resource_claims WHERE status='active'")[
            "total"
        ]
        == 1
    )


def test_venue_unavailable_can_be_acknowledged_explicitly(monkeypatch):
    _seed()
    monkeypatch.setattr(
        execution_manual_release,
        "_build_evidence",
        lambda *a, **k: _flat_evidence(venuePerpetualFlat=None, venueError="connection refused"),
    )

    result = execution_manual_release.release_manual_batch(
        batch_id=BATCH,
        reason="场馆维护期不可达，本地证据 0 成交 0 释放",
        acknowledge_venue_unavailable=True,
    )

    assert result["released"] is True
    assert result["evidence"]["venuePerpetualFlat"] is None


def test_short_reason_is_rejected(monkeypatch):
    _seed()
    monkeypatch.setattr(
        execution_manual_release, "_build_evidence", lambda *a, **k: _flat_evidence()
    )

    with pytest.raises(HTTPException) as caught:
        execution_manual_release.release_manual_batch(batch_id=BATCH, reason="ok")

    assert caught.value.status_code == 422
    assert (
        _row("SELECT status FROM execution_batches WHERE id=?", (BATCH,))["status"]
        == "manual_intervention"
    )


def test_unknown_batch_is_a_not_found(monkeypatch):
    _seed()
    monkeypatch.setattr(
        execution_manual_release, "_build_evidence", lambda *a, **k: _flat_evidence()
    )

    with pytest.raises(HTTPException) as caught:
        execution_manual_release.release_manual_batch(batch_id="batch-missing", reason="批次不存在")

    assert caught.value.status_code == 404
