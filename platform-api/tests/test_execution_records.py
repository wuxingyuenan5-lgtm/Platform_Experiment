"""Durable execution records: projection, idempotency and detail aggregation."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.config import get_settings
from app.database import initialize_database
from app.execution_records import (
    capture_account_state,
    get_execution_record_detail,
    list_execution_records,
    sync_execution_record,
)

BATCH_ID = "batch-records-1"
INSTRUCTION_ID = "run-records-1"


def _seed(monkeypatch) -> None:
    initialize_database()
    path = get_settings().database_path
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(
        "INSERT INTO strategy_runs (id, idempotency_key, strategy_instance_id, strategy_key,"
        " direction, status, execution_batch_id, created_at, updated_at, action,"
        " requested_parameters_json, execution_plan_json, requested_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            INSTRUCTION_ID,
            "idem-records-1",
            "strategy_funding_arbitrage_instance_default",
            "funding_arbitrage",
            "long",
            "completed",
            BATCH_ID,
            "2026-11-01T10:00:00+00:00",
            "2026-11-01T10:00:20+00:00",
            "open",
            '{"perpetualQuantity":"0.001"}',
            "{}",
            "demo_ceo",
        ),
    )
    db.execute(
        "INSERT INTO execution_batches (id, idempotency_key, strategy_instance_id, account_id,"
        " strategy_key, direction, status, requires_manual_intervention, created_at, updated_at,"
        " strategy_instruction_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            BATCH_ID,
            "idem-records-1",
            "strategy_funding_arbitrage_instance_default",
            "bybit-live-main",
            "funding_arbitrage",
            "long",
            "completed",
            0,
            "2026-11-01T10:00:00+00:00",
            "2026-11-01T10:00:20+00:00",
            INSTRUCTION_ID,
        ),
    )
    legs = (
        (1, "spot_leg", "BTCUSDT", "buy", "0.001001", "order-spot"),
        (2, "perpetual_leg", "BTCUSDT", "sell", "0.001", "order-perp"),
    )
    for sequence, role, symbol, side, quantity, order_id in legs:
        db.execute(
            "INSERT INTO execution_batch_legs (id, batch_id, sequence, role, account_id,"
            " instrument_id, symbol, side, order_type, quantity, price, order_id, status,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                f"leg-{sequence}",
                BATCH_ID,
                sequence,
                role,
                "bybit-live-main",
                f"instrument-{sequence}",
                symbol,
                side,
                "market",
                quantity,
                None,
                order_id,
                "filled",
                "2026-11-01T10:00:00+00:00",
                "2026-11-01T10:00:10+00:00",
            ),
        )
        db.execute(
            "INSERT INTO orders (id, command_id, account_id, instrument_id, symbol, side,"
            " order_type, quantity, price, status, external_order_id, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                order_id,
                f"command-{sequence}",
                "bybit-live-main",
                f"instrument-{sequence}",
                symbol,
                side,
                "market",
                quantity,
                None,
                "filled",
                f"external-{order_id}",
                "2026-11-01T10:00:01+00:00",
                "2026-11-01T10:00:10+00:00",
            ),
        )
        fee = "0.0780" if sequence == 1 else "0.0429"
        price = "77948.75" if sequence == 1 else "77950"
        db.execute(
            "INSERT INTO fills (id, order_id, account_id, instrument_id, side, quantity, price,"
            " occurred_at, origin, source, external_fill_id, fee, fee_currency, fee_quality)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                f"fill-{sequence}",
                order_id,
                "bybit-live-main",
                f"instrument-{sequence}",
                side,
                quantity,
                price,
                "2026-11-01T10:00:05+00:00",
                "venue_execution",
                "runtime",
                f"native-{sequence}",
                fee,
                "USDT",
                "exact",
            ),
        )
    db.commit()
    db.close()


def test_projection_is_idempotent_and_carries_totals(monkeypatch) -> None:
    _seed(monkeypatch)

    first = sync_execution_record(BATCH_ID, trace_id="trace-records")
    second = sync_execution_record(BATCH_ID)

    assert first is not None and second is not None
    assert first["id"] == second["id"]
    assert first["action"] == "open"
    assert first["status"] == "completed"
    assert first["primarySymbol"] == "BTCUSDT"
    assert first["primaryQuantity"] == "0.001"
    assert first["primaryAveragePrice"] == "77950"
    assert first["totalFees"] == "0.1209"
    assert first["feeCurrency"] == "USDT"
    assert first["legCount"] == 2
    assert first["filledLegCount"] == 2
    assert first["durationMs"] == 20000
    # Idempotent replay keeps the trace of the original submission.
    assert second["traceId"] == "trace-records"

    page = list_execution_records(strategy_key="funding_arbitrage")
    assert page["total"] == 1
    assert len(page["items"]) == 1
    assert page["items"][0]["batchId"] == BATCH_ID


def test_list_filters_by_action_and_symbol(monkeypatch) -> None:
    _seed(monkeypatch)
    sync_execution_record(BATCH_ID)

    assert list_execution_records(action="close")["total"] == 0
    assert list_execution_records(action="open")["total"] == 1
    assert list_execution_records(symbol="btc")["total"] == 1
    assert list_execution_records(symbol="ETH")["total"] == 0
    assert list_execution_records(status="failed")["total"] == 0


def test_detail_aggregates_full_chain(monkeypatch) -> None:
    _seed(monkeypatch)
    record = sync_execution_record(BATCH_ID, trace_id="trace-records")
    assert record is not None

    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    assert detail["record"]["batchId"] == BATCH_ID
    assert detail["batch"] is not None and detail["batch"]["status"] == "completed"
    assert detail["instruction"]["requestedBy"] == "demo_ceo"
    assert detail["instruction"]["requestedParameters"]["perpetualQuantity"] == "0.001"
    assert len(detail["legs"]) == 2
    assert len(detail["orders"]) == 2
    assert len(detail["fills"]) == 2
    assert {fill["fee"] for fill in detail["fills"]} == {"0.0780", "0.0429"}
    assert "summary" in detail["timeline"]


def test_detail_accepts_batch_id_as_identifier(monkeypatch) -> None:
    _seed(monkeypatch)
    record = sync_execution_record(BATCH_ID)
    assert record is not None

    detail = get_execution_record_detail(BATCH_ID)
    assert detail is not None
    assert detail["record"]["id"] == record["id"]


def test_account_snapshot_records_each_phase(monkeypatch) -> None:
    _seed(monkeypatch)
    record = sync_execution_record(BATCH_ID)
    assert record is not None

    capture_account_state(
        account_id="bybit-live-main",
        phase="pre_submit",
        batch_id=BATCH_ID,
        trace_id="trace-records",
    )
    capture_account_state(
        account_id="bybit-live-main",
        phase="final",
        batch_id=BATCH_ID,
        trace_id="trace-records",
    )

    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    phases: dict[str, Any] = {
        snapshot["phase"]: snapshot for snapshot in detail["accountSnapshots"]
    }
    assert set(phases) == {"pre_submit", "final"}
    assert phases["final"]["qualityState"] in {"unavailable", "complete", "partial"}
    assert isinstance(phases["pre_submit"]["positions"], list)


def test_fill_fee_backfills_from_venue_receipts(monkeypatch) -> None:
    """Runtime confirmations have no fee; the venue receipt must fill it in."""

    _seed(monkeypatch)
    path = get_settings().database_path
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute("UPDATE fills SET fee = NULL, fee_currency = NULL, fee_quality = NULL")
    for order_id, external_id, occurred_at, fee in (
        ("order-perp", "native-perp-exec", "2026-11-01T10:00:05.100+00:00", "0.0428879"),
        ("order-spot", "native-spot-exec", "2026-11-01T10:00:05.400+00:00", "0.000001001"),
    ):
        db.execute(
            "INSERT INTO venue_account_events (account_id, source, event_type, external_id,"
            " instrument_id, platform_order_id, occurred_at, amount, currency, payload_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                "bybit-live-main",
                "bybit_live",
                "trade_fill",
                external_id,
                "instrument-1",
                order_id,
                occurred_at,
                None,
                "USDT",
                '{"fee":"%s","currency":"USDT"}' % fee,
            ),
        )
    db.commit()
    db.close()

    record = sync_execution_record(BATCH_ID)
    assert record is not None
    # Both receipts are quoted in USDT, so the single total carries both legs.
    assert record["totalFees"] == "0.042888901"
    assert record["feeCurrency"] == "USDT"
    legs = {leg["role"]: leg for leg in record["legDetails"]}
    assert legs["perpetual_leg"]["fees"] == "0.0428879"
    assert legs["spot_leg"]["fees"] == "0.000001001"
    assert legs["spot_leg"]["feeCurrency"] == "USDT"
    # Each receipt must land on its own order, not be duplicated onto both.
    assert legs["perpetual_leg"]["orderId"] == "order-perp"
    assert legs["spot_leg"]["orderId"] == "order-spot"

    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    assert {fill["fee"] for fill in detail["fills"]} == {"0.0428879", "0.000001001"}
    assert {fill["fee_quality"] for fill in detail["fills"]} == {"reported"}


def test_snapshots_fall_back_to_balance_series(monkeypatch) -> None:
    """A batch without hook snapshots still shows the account on both sides."""

    _seed(monkeypatch)
    path = get_settings().database_path
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = OFF")
    for suffix, as_of, available in (
        ("pre", "2026-11-01T09:59:30+00:00", "556.63"),
        ("post", "2026-11-01T10:00:40+00:00", "476.90"),
    ):
        db.execute(
            "INSERT INTO balance_snapshots (id, account_id, currency, equity,"
            " available_balance, source, data_quality_state, as_of, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"balance-{suffix}",
                "bybit-live-main",
                "USDT",
                available,
                available,
                "runtime",
                "complete",
                as_of,
                as_of,
            ),
        )
    db.commit()
    db.close()

    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    snapshots = {item["phase"]: item for item in detail["accountSnapshots"]}
    assert set(snapshots) == {"pre_submit", "final"}
    assert snapshots["pre_submit"]["available"] == "556.63"
    assert snapshots["final"]["available"] == "476.90"
    assert snapshots["final"]["derivedFrom"] == "balance_snapshots"
    assert snapshots["final"]["positionCount"] is None


def test_venue_order_without_batch_is_projected_with_full_chain(monkeypatch) -> None:
    """MT5 deals opened outside the platform still reach the execution-record page."""

    _seed(monkeypatch)
    path = get_settings().database_path
    order_id = "venue-order:mt5-open-1"
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(
        "INSERT INTO orders (id, command_id, account_id, instrument_id, symbol, side,"
        " order_type, quantity, price, status, external_order_id, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            order_id,
            order_id,
            "mt5-live-main",
            "instrument_xau_usd",
            "XAUUSD.S",
            "buy",
            "market",
            "0.01",
            "0",
            "filled",
            "10021546431",
            "2026-11-04T16:46:37+00:00",
            "2026-11-04T16:46:38+00:00",
        ),
    )
    db.execute(
        "INSERT INTO fills (id, order_id, account_id, instrument_id, side, quantity, price,"
        " occurred_at, origin, source, external_fill_id, fee, fee_currency, fee_quality)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "fill-mt5-open",
            order_id,
            "mt5-live-main",
            "instrument_xau_usd",
            "buy",
            "0.01",
            "4044.47",
            "2026-11-04T16:46:38+00:00",
            "venue_execution",
            "mt5_live",
            "10021231520",
            "0",
            "UST",
            "reported",
        ),
    )
    db.commit()
    db.close()

    page = list_execution_records(strategy_key="venue_sync")
    assert page["total"] == 1
    record = page["items"][0]
    assert record["action"] == "external"
    assert record["status"] == "completed"
    assert record["primarySymbol"] == "XAUUSD.S"
    assert record["primaryQuantity"] == "0.01"
    assert record["primaryAveragePrice"] == "4044.47"
    assert record["legCount"] == 1
    assert record["filledLegCount"] == 1
    assert record["legDetails"][0]["role"] == "venue_order"
    assert record["legDetails"][0]["externalOrderId"] == "10021546431"

    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    assert detail["batch"] is None
    assert [order["id"] for order in detail["orders"]] == [order_id]
    assert [fill["external_fill_id"] for fill in detail["fills"]] == ["10021231520"]

    # Re-running the list must not duplicate the stand-in record.
    assert list_execution_records(strategy_key="venue_sync")["total"] == 1


def test_fee_total_values_base_asset_fee_in_settlement_currency(monkeypatch) -> None:
    """A spot fee paid in BTC must still land in the record's fee total.

    Summing raw fee numbers mixed BTC and USDT units, so the header total
    silently dropped the spot leg and disagreed with the legs below it.
    """

    _seed(monkeypatch)
    path = get_settings().database_path
    db = sqlite3.connect(path)
    db.execute(
        "UPDATE fills SET fee = '0.000001001', fee_currency = 'BTC' WHERE id = 'fill-1'"
    )
    db.commit()
    db.close()

    record = sync_execution_record(BATCH_ID)
    assert record is not None
    legs = {leg["role"]: leg for leg in record["legDetails"]}
    assert legs["perpetual_leg"]["fees"] == "0.0429"
    assert legs["perpetual_leg"]["feeCurrency"] == "USDT"
    # 0.000001001 BTC valued at the fill price the fee was charged on.
    assert legs["spot_leg"]["feeCurrency"] == "USDT"
    assert legs["spot_leg"]["fees"] == "0.07802669875"
    assert legs["spot_leg"]["feeBreakdown"][0]["currency"] == "BTC"
    assert legs["spot_leg"]["feeBreakdown"][0]["amount"] == "0.000001001"
    assert legs["spot_leg"]["feeBreakdown"][0]["estimated"] is True
    # The header total is exactly the sum of the legs.
    assert record["totalFees"] == "0.12092669875"
    assert record["feeCurrency"] == "USDT"
    assert {entry["currency"] for entry in record["feeBreakdown"]} == {"BTC", "USDT"}

    detail = get_execution_record_detail(record["id"])
    assert detail is not None
    assert detail["record"]["feeBreakdown"] == record["feeBreakdown"]


def _seed_close(monkeypatch, *, close_started_at: str) -> tuple[str, str]:
    """Add a close batch that names the seeded open instruction as its target."""

    close_batch = "batch-records-close"
    close_instruction = "run-records-close"
    db = sqlite3.connect(get_settings().database_path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(
        "INSERT INTO strategy_runs (id, idempotency_key, strategy_instance_id, strategy_key,"
        " direction, status, execution_batch_id, created_at, updated_at, action,"
        " requested_parameters_json, execution_plan_json, requested_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            close_instruction,
            "idem-records-close",
            "strategy_funding_arbitrage_instance_default",
            "funding_arbitrage",
            "long",
            "completed",
            close_batch,
            close_started_at,
            close_started_at,
            "close",
            '{"targetOpenInstructionId":"%s"}' % INSTRUCTION_ID,
            "{}",
            "demo_ceo",
        ),
    )
    db.execute(
        "INSERT INTO execution_batches (id, idempotency_key, strategy_instance_id, account_id,"
        " strategy_key, direction, status, requires_manual_intervention, created_at, updated_at,"
        " strategy_instruction_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            close_batch,
            "idem-records-close",
            "strategy_funding_arbitrage_instance_default",
            "bybit-live-main",
            "funding_arbitrage",
            "long",
            "completed",
            0,
            close_started_at,
            close_started_at,
            close_instruction,
        ),
    )
    db.commit()
    db.close()
    return close_batch, close_instruction


def test_open_links_to_the_close_that_targets_it(monkeypatch) -> None:
    """The open/close relation must follow `targetOpenInstructionId`, not guess.

    An unrelated older record used to be picked whenever any record carried a
    relation, so a fresh open pointed at a close from two weeks earlier.
    """

    _seed(monkeypatch)
    opened = sync_execution_record(BATCH_ID)
    assert opened is not None
    assert opened["relatedRecordId"] is None

    close_batch, _ = _seed_close(monkeypatch, close_started_at="2026-11-14T21:21:14+00:00")
    closed = sync_execution_record(close_batch)
    assert closed is not None
    assert closed["action"] == "close"
    assert closed["relatedRecordId"] == opened["id"]

    # The close back-fills the open side, which was projected before it existed.
    detail = get_execution_record_detail(opened["id"])
    assert detail is not None
    assert detail["record"]["relatedRecordId"] == closed["id"]
    assert detail["relatedRecord"] is not None
    assert detail["relatedRecord"]["action"] == "close"

    # Re-projecting the open resolves the relation from the payload as well.
    reprojected = sync_execution_record(BATCH_ID)
    assert reprojected is not None
    assert reprojected["relatedRecordId"] == closed["id"]


def test_detail_projects_a_batch_that_was_never_recorded(monkeypatch) -> None:
    """A settled funding batch must not answer 404 before the list is visited."""

    _seed(monkeypatch)
    db = sqlite3.connect(get_settings().database_path)
    db.execute("DELETE FROM execution_records")
    db.commit()
    db.close()

    detail = get_execution_record_detail(BATCH_ID)
    assert detail is not None
    assert detail["record"]["batchId"] == BATCH_ID
    assert detail["record"]["action"] == "open"

    # The instruction id resolves to the same record.
    by_instruction = get_execution_record_detail(INSTRUCTION_ID)
    assert by_instruction is not None
    assert by_instruction["record"]["batchId"] == BATCH_ID


FOK_PLAN = (
    '{"legs":['
    '{"role":"perpetual_leg","external_symbol":"BTCUSDT","side":"sell",'
    '"execution_policy":"fok","maximum_quantity":"0.001","limit_price":"79000",'
    '"price_tick":"0.1","quantity_step":"0.001","reduce_only":false},'
    '{"role":"spot_leg","external_symbol":"BTCUSDT","side":"buy",'
    '"maximum_quantity":"0.001001","quantity_step":"0.000001",'
    '"release_ratio":"1.001","release_cap":"0.001001","reduce_only":false}]}'
)


def _seed_fok(monkeypatch, *, fill: str | None, releases: int, quality: str) -> None:
    """One FOK batch, its risk row, and optionally one spot release."""

    _seed(monkeypatch)
    db = sqlite3.connect(get_settings().database_path)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute(
        "UPDATE strategy_runs SET status='manual_intervention', execution_plan_json=?"
        " WHERE id=?",
        (FOK_PLAN, INSTRUCTION_ID),
    )
    db.execute(
        "UPDATE execution_batches SET status='manual_intervention' WHERE id=?", (BATCH_ID,)
    )
    db.execute(
        "INSERT INTO execution_batch_risk (batch_id, strategy_instance_id, max_leg_delay_seconds,"
        " max_residual_notional, failure_action, risk_status, residual_exposure_notional,"
        " residual_currency, data_quality_state, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            BATCH_ID,
            "strategy_funding_arbitrage_instance_default",
            10,
            "100000",
            "hold_and_escalate",
            "breached" if quality != "complete" else "normal",
            "0",
            "USDT",
            quality,
            "2026-11-01T10:00:00+00:00",
            "2026-11-01T10:00:20+00:00",
        ),
    )
    db.execute(
        "INSERT INTO funding_perpetual_attempts (id, batch_id, attempt_number, idempotency_key,"
        " limit_price, order_id, status, created_at, updated_at, requested_quantity,"
        " quote_bid, quote_ask, quote_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            "attempt-1",
            BATCH_ID,
            1,
            "idem-attempt-1",
            "79000",
            "order-perp",
            "filled" if fill else "canceled",
            "2026-11-01T10:00:01+00:00",
            "2026-11-01T10:00:02+00:00",
            "0.001",
            "79010",
            "79011",
            "2026-11-01T10:00:01+00:00",
        ),
    )
    if fill:
        db.execute("UPDATE fills SET quantity=? WHERE order_id='order-perp'", (fill,))
    else:
        # A rejected FOK produces no fill at all.
        db.execute("DELETE FROM fills WHERE order_id='order-perp'")
    for index in range(releases):
        db.execute(
            "INSERT INTO funding_spot_release_commands (child_id, batch_id,"
            " cumulative_perpetual_fill, release_quantity, cumulative_spot_quantity,"
            " order_id, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"{BATCH_ID}:spot:{index}",
                BATCH_ID,
                "0.001",
                "0.001001",
                "0.001001",
                "order-spot",
                "filled",
                # The Spot release must follow the perpetual fill it hedges.
                "2026-11-01T10:00:06+00:00",
                "2026-11-01T10:00:07+00:00",
            ),
        )
    db.commit()
    db.close()


def _checks(detail: dict[str, Any]) -> dict[str, Any]:
    compliance = detail["compliance"]
    return {item["key"]: item for item in compliance["checks"]}, compliance["summary"]


def test_fok_zero_fill_is_compliant_when_no_spot_is_sent(monkeypatch) -> None:
    """The venue declining a whole FOK is a legal outcome, not a violation.

    It used to be reported as `fok_full_fill=fail`, which made a correct stop
    look like a broken strategy.
    """

    _seed_fok(monkeypatch, fill=None, releases=0, quality="complete")
    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None

    checks, summary = _checks(detail)
    assert checks["fok_full_fill"]["status"] == "pass"
    assert "未成交" in checks["fok_full_fill"]["detail"]
    assert summary["failed"] == 0


def test_partial_fok_fill_still_fails(monkeypatch) -> None:
    _seed_fok(monkeypatch, fill="0.0005", releases=1, quality="complete")
    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None

    checks, _ = _checks(detail)
    assert checks["fok_full_fill"]["status"] == "fail"


def test_incomplete_market_data_is_unverified_not_a_breach(monkeypatch) -> None:
    """A missing quote is not an execution fault; the policy already escalated."""

    _seed_fok(monkeypatch, fill="0.001", releases=1, quality="incomplete")
    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None

    checks, summary = _checks(detail)
    assert checks["residual"]["status"] == "unverified"
    assert checks["data_quality"]["status"] == "unverified"
    assert summary["failed"] == 0
    assert summary["verdict"] == "unverified"


def test_confirmed_fill_without_a_spot_release_is_a_breach(monkeypatch) -> None:
    """The naked-short case must be provable from the record alone."""

    _seed_fok(monkeypatch, fill="0.001", releases=0, quality="complete")
    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None

    checks, _ = _checks(detail)
    assert checks["release_covers_fill"]["status"] == "fail"
    assert "未被对冲" in checks["release_covers_fill"]["detail"]


def test_spot_release_covering_the_fill_passes(monkeypatch) -> None:
    _seed_fok(monkeypatch, fill="0.001", releases=1, quality="complete")
    record = sync_execution_record(BATCH_ID)
    assert record is not None
    detail = get_execution_record_detail(record["id"])
    assert detail is not None

    checks, _ = _checks(detail)
    assert checks["release_covers_fill"]["status"] == "pass"
    assert checks["release_covers_fill"]["actual"] == "0.001001"
