"""Bookkeeping for funding carry: gross -> fee -> net -> all-in, then the trip."""

from __future__ import annotations

import sqlite3
from decimal import Decimal

from app.config import get_settings
from app.database import initialize_database
from app.funding_accounting import batch_book, record_accounting, round_trip

OPEN_BATCH = "batch-book-open"
CLOSE_BATCH = "batch-book-close"
OPEN_RUN = "run-book-open"
CLOSE_RUN = "run-book-close"


def _d(value) -> Decimal:
    """Decimal of a reported value, so trailing zeros never decide a test."""
    return Decimal(str(value))


def _plan(perpetual_quantity: str, spot_quantity: str) -> str:
    return (
        '{"legs":['
        '{"role":"perpetual_leg","external_symbol":"BTCUSDT","side":"sell",'
        '"maximum_quantity":"' + perpetual_quantity + '","quantity_step":"0.001"},'
        '{"role":"spot_leg","external_symbol":"BTCUSDT","side":"buy",'
        '"maximum_quantity":"' + spot_quantity + '","quantity_step":"0.000001"}]}'
    )


def _batch(
    db: sqlite3.Connection,
    *,
    batch_id: str,
    run_id: str,
    action: str,
    requested: str,
    perpetual_quantity: str,
    spot_quantity: str,
    started_at: str,
) -> None:
    db.execute(
        "INSERT INTO strategy_runs (id, idempotency_key, strategy_instance_id, strategy_key,"
        " direction, status, execution_batch_id, created_at, updated_at, action,"
        " requested_parameters_json, execution_plan_json, requested_by)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            run_id,
            f"idem-{run_id}",
            "strategy_funding_arbitrage_instance_default",
            "funding_arbitrage",
            "long",
            "completed",
            batch_id,
            started_at,
            started_at,
            action,
            requested,
            _plan(perpetual_quantity, spot_quantity),
            "demo_ceo",
        ),
    )
    db.execute(
        "INSERT INTO execution_batches (id, idempotency_key, strategy_instance_id, account_id,"
        " strategy_key, direction, status, requires_manual_intervention, created_at, updated_at,"
        " strategy_instruction_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            batch_id,
            f"idem-{run_id}",
            "strategy_funding_arbitrage_instance_default",
            "bybit-live-main",
            "funding_arbitrage",
            "long",
            "completed",
            0,
            started_at,
            started_at,
            run_id,
        ),
    )


def _leg(
    db: sqlite3.Connection,
    *,
    batch_id: str,
    sequence: int,
    role: str,
    side: str,
    quantity: str,
    price: str,
    fee: str,
    fee_currency: str,
    occurred_at: str,
) -> None:
    order_id = f"order-{batch_id}-{sequence}"
    db.execute(
        "INSERT INTO execution_batch_legs (id, batch_id, sequence, role, account_id,"
        " instrument_id, symbol, side, order_type, quantity, price, order_id, status,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            f"leg-{batch_id}-{sequence}",
            batch_id,
            sequence,
            role,
            "bybit-live-main",
            f"instrument-{sequence}",
            "BTCUSDT",
            side,
            "market",
            quantity,
            None,
            order_id,
            "filled",
            occurred_at,
            occurred_at,
        ),
    )
    db.execute(
        "INSERT INTO orders (id, command_id, account_id, instrument_id, symbol, side,"
        " order_type, quantity, price, status, external_order_id, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            order_id,
            f"command-{batch_id}-{sequence}",
            "bybit-live-main",
            f"instrument-{sequence}",
            "BTCUSDT",
            side,
            "market",
            quantity,
            price,
            "filled",
            f"external-{order_id}",
            occurred_at,
            occurred_at,
        ),
    )
    db.execute(
        "INSERT INTO fills (id, order_id, account_id, instrument_id, side, quantity, price,"
        " occurred_at, origin, source, external_fill_id, fee, fee_currency, fee_quality)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            f"fill-{batch_id}-{sequence}",
            order_id,
            "bybit-live-main",
            f"instrument-{sequence}",
            side,
            quantity,
            price,
            occurred_at,
            "venue_execution",
            "runtime",
            f"native-{batch_id}-{sequence}",
            fee,
            fee_currency,
            "exact",
        ),
    )


def _seed_round_trip(monkeypatch, *, funding: str | None = None) -> None:
    initialize_database()
    db = sqlite3.connect(get_settings().database_path)
    db.execute("PRAGMA foreign_keys = OFF")
    _batch(
        db,
        batch_id=OPEN_BATCH,
        run_id=OPEN_RUN,
        action="open",
        requested='{"perpetualQuantity":"0.001"}',
        perpetual_quantity="0.001",
        spot_quantity="0.001001",
        started_at="2026-11-10T00:00:00+00:00",
    )
    _leg(
        db,
        batch_id=OPEN_BATCH,
        sequence=1,
        role="spot_leg",
        side="buy",
        quantity="0.001001",
        price="100",
        fee="0.000001001",
        fee_currency="BTC",
        occurred_at="2026-11-10T00:00:01+00:00",
    )
    _leg(
        db,
        batch_id=OPEN_BATCH,
        sequence=2,
        role="perpetual_leg",
        side="sell",
        quantity="0.001",
        price="99.9",
        fee="0.01",
        fee_currency="USDT",
        occurred_at="2026-11-10T00:00:02+00:00",
    )
    _batch(
        db,
        batch_id=CLOSE_BATCH,
        run_id=CLOSE_RUN,
        action="close",
        requested='{"targetOpenInstructionId":"%s","perpetualQuantity":"0.001"}'
        % OPEN_RUN,
        perpetual_quantity="0.001",
        spot_quantity="0.000999",
        started_at="2026-11-11T00:00:00+00:00",
    )
    _leg(
        db,
        batch_id=CLOSE_BATCH,
        sequence=1,
        role="spot_leg",
        side="sell",
        quantity="0.000999",
        price="100.5",
        fee="0.001",
        fee_currency="USDT",
        occurred_at="2026-11-11T00:00:01+00:00",
    )
    _leg(
        db,
        batch_id=CLOSE_BATCH,
        sequence=2,
        role="perpetual_leg",
        side="buy",
        quantity="0.001",
        price="100.45",
        fee="0.01",
        fee_currency="USDT",
        occurred_at="2026-11-11T00:00:02+00:00",
    )
    if funding is not None:
        db.execute(
            "INSERT INTO financial_facts (id, idempotency_key, content_hash, fact_type, source,"
            " external_id, strategy_instance_id, base_currency, amount, currency, occurred_at,"
            " payload_json, data_quality_state, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "fact-funding-1",
                "idem-funding-1",
                "hash-funding-1",
                "funding",
                "venue",
                "external-funding-1",
                "strategy_funding_arbitrage_instance_default",
                "USDT",
                funding,
                "USDT",
                "2026-11-11T00:00:00+00:00",
                '{"batchId":"%s"}' % CLOSE_BATCH,
                "complete",
                "2026-11-11T00:00:00+00:00",
            ),
        )
    db.commit()
    db.close()


def test_open_book_separates_gross_fee_and_net_inventory(monkeypatch) -> None:
    """The Spot buy pays in BTC, so the coin received is not the coin bought."""

    _seed_round_trip(monkeypatch)
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        book = batch_book(db, OPEN_BATCH)
        assert book is not None
        spot = book["spot"]
        assert _d(spot["grossQuantity"]) == Decimal("0.001001")
        assert _d(spot["averagePrice"]) == Decimal("100")
        assert _d(spot["baseFee"]) == Decimal("0.000001001")
        assert spot["baseFee"] is not None
        # Net inventory is what actually landed, not the ordered quantity.
        assert _d(spot["netQuantity"]) == Decimal("0.000999999")
        assert _d(spot["cashFlow"]) == Decimal("-0.100100")
        # All-in cost per received coin = cash paid / coins received.
        paid = _d(spot["cashFlow"]).copy_abs()
        assert _d(spot["allInUnitPrice"]).quantize(Decimal("0.0001")) == (
            paid / _d(spot["netQuantity"])
        ).quantize(Decimal("0.0001"))

        perpetual = book["perpetual"]
        assert _d(perpetual["quoteFee"]) == Decimal("0.01")
        assert _d(perpetual["netQuantity"]) == Decimal("0.001")
        assert _d(perpetual["cashFlow"]) == Decimal("0.0899")
        # No funding receipt was seeded, so the gap is named rather than zeroed.
        assert book["funding"]["amount"] is None
        assert book["funding"]["source"] == "unsettled"
        assert book["complete"] is False
    finally:
        db.close()


def test_round_trip_reports_basis_convergence_and_realized(monkeypatch) -> None:
    """Basis must converge, and the result must equal the four cash movements."""

    _seed_round_trip(monkeypatch)
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        trip = round_trip(batch_book(db, OPEN_BATCH), batch_book(db, CLOSE_BATCH))
    finally:
        db.close()

    assert _d(trip["basis"]["open"]) == Decimal("0.1")
    assert _d(trip["basis"]["close"]) == Decimal("0.05")
    assert _d(trip["basis"]["convergence"]) == Decimal("0.05")
    assert _d(trip["basis"]["convergenceNotional"]) == Decimal("0.00005")

    result = trip["result"]
    assert _d(result["spotLeg"]) == Decimal("-0.0007005")
    assert _d(result["perpetualLeg"]) == Decimal("-0.02055")
    assert _d(result["tradingFees"]) == Decimal("0.021")
    assert _d(result["dustQuantity"]) == Decimal("9.99E-7")
    assert _d(result["dustValue"]) == Decimal("0.000100399500")
    # -0.0007005 - 0.02055 + 0.0001003995
    assert _d(result["realized"]) == Decimal("-0.0211501005")
    assert result["pnlBasis"] == "excludes_funding"
    assert trip["missing"] == ["fundingSettlement"]

    # A base-asset fee is already visible as fewer coins; only quote fees are
    # cash. Listing it separately keeps `realized` reconcilable.
    assert _d(result["feesInBaseAsset"]["quantity"]) == Decimal("0.000001001")
    assert _d(result["feesInBaseAsset"]["estimatedValue"]) == Decimal("0.000100100")

    assert [row["phase"] for row in trip["ledger"]] == ["open", "open", "close", "close"]
    assert [row["leg"] for row in trip["ledger"]] == [
        "spot",
        "perpetual",
        "spot",
        "perpetual",
    ]


def test_funding_settlement_completes_the_result(monkeypatch) -> None:
    _seed_round_trip(monkeypatch, funding="0.000123")
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        trip = round_trip(batch_book(db, OPEN_BATCH), batch_book(db, CLOSE_BATCH))
    finally:
        db.close()

    assert _d(trip["result"]["funding"]) == Decimal("0.000123")
    assert _d(trip["result"]["realized"]) == Decimal("-0.0210271005")
    assert trip["result"]["pnlBasis"] == "complete"
    assert trip["complete"] is True
    assert trip["missing"] == []


def test_record_accounting_without_a_counterpart_has_no_round_trip(monkeypatch) -> None:
    _seed_round_trip(monkeypatch)
    db = sqlite3.connect(get_settings().database_path)
    db.row_factory = sqlite3.Row
    try:
        block = record_accounting(db, OPEN_BATCH, None)
    finally:
        db.close()

    assert block is not None
    assert block["action"] == "open"
    assert block["roundTrip"] is None
    # The batch still gets its own two-row book.
    assert len(block["ledger"]) == 2
    assert _d(block["cashFlow"]) == Decimal("-0.0102")
