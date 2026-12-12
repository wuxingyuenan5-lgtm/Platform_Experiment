import hashlib
import json
import sqlite3
from pathlib import Path

from app import database, database_seeds
from app.config import get_settings

SEED_TABLES = (
    "legal_entities",
    "funds",
    "portfolios",
    "books",
    "strategy_definitions",
    "strategy_versions",
    "strategy_instances",
    "venues",
    "credential_references",
    "accounts",
    "balance_snapshots",
    "strategy_account_bindings",
    "instruments",
    "contract_specifications",
    "instrument_mappings",
)
EXPECTED_SEED_SHA256 = "65f9fda6af22bcc0d12f34ca7237e3713dd3cd0223c651f65d7a91fbc1bc51db"


def canonical_seed_snapshot(database_file: Path) -> tuple[str, dict[str, list[dict[str, object]]]]:
    with sqlite3.connect(database_file) as db:
        db.row_factory = sqlite3.Row
        snapshot = {
            table: [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY id")]
            for table in SEED_TABLES
        }
    payload = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest(), snapshot


def test_database_facade_preserves_seed_compatibility_identity() -> None:
    assert database.seed_reference_data is database_seeds.seed_reference_data


def test_fixed_seed_snapshot_and_safety_defaults(tmp_path: Path) -> None:
    database_file = tmp_path / "seed-snapshot.db"
    get_settings().database_path = str(database_file)

    database.initialize_database()
    digest, snapshot = canonical_seed_snapshot(database_file)

    assert digest == EXPECTED_SEED_SHA256
    instances = {row["id"]: row for row in snapshot["strategy_instances"]}
    accounts = {row["id"]: row for row in snapshot["accounts"]}
    contracts = {row["instrument_id"]: row for row in snapshot["contract_specifications"]}

    assert instances["strategy_funding_arbitrage_instance_default"]["trading_mode"] == (
        "simulation"
    )
    assert instances["strategy_funding_arbitrage_instance_default"]["status"] == "active"
    assert instances["strategy_home_abroad_spread_instance_default"]["status"] == "paused"
    assert accounts["account_sim_usdt"]["status"] == "active"
    assert accounts["account_crypto_test"]["status"] == "inactive"
    assert accounts["account_mt5_demo"]["status"] == "inactive"
    assert contracts["instrument_xau_usd"]["min_order_quantity"] == "0.01"
    assert contracts["instrument_xau_usd"]["quantity_step"] == "0.01"
    assert contracts["instrument_xau_usd"]["contract_multiplier"] == "100"


def test_repeated_initialization_preserves_exact_seed_snapshot(tmp_path: Path) -> None:
    database_file = tmp_path / "seed-repeated.db"
    get_settings().database_path = str(database_file)

    database.initialize_database()
    first_digest, first_snapshot = canonical_seed_snapshot(database_file)
    database.initialize_database()
    second_digest, second_snapshot = canonical_seed_snapshot(database_file)

    assert second_digest == first_digest
    assert second_snapshot == first_snapshot


def test_reinitialization_preserves_existing_reference_mutations(tmp_path: Path) -> None:
    database_file = tmp_path / "seed-existing-mutations.db"
    get_settings().database_path = str(database_file)

    database.initialize_database()
    with sqlite3.connect(database_file) as db:
        db.execute(
            "UPDATE accounts SET name = ?, status = ? WHERE id = ?",
            ("Owner-renamed account", "paused", "account_sim_usdt"),
        )
        db.execute(
            "UPDATE strategy_account_bindings SET status = ?, role = ? WHERE id = ?",
            ("inactive", "manual", "binding_funding_simulation"),
        )
        db.execute(
            "UPDATE contract_specifications SET contract_multiplier = ? WHERE id = ?",
            ("7", "contract_instrument_xau_usd_v1"),
        )
        db.execute(
            "UPDATE instrument_mappings SET external_symbol = ? WHERE id = ?",
            ("XAUUSD.owner", "mapping_xau_mt5"),
        )
        db.commit()

    database.initialize_database()

    with sqlite3.connect(database_file) as db:
        assert db.execute(
            "SELECT name, status FROM accounts WHERE id = ?", ("account_sim_usdt",)
        ).fetchone() == ("Owner-renamed account", "paused")
        assert db.execute(
            "SELECT status, role FROM strategy_account_bindings WHERE id = ?",
            ("binding_funding_simulation",),
        ).fetchone() == ("inactive", "manual")
        assert db.execute(
            "SELECT contract_multiplier FROM contract_specifications WHERE id = ?",
            ("contract_instrument_xau_usd_v1",),
        ).fetchone() == ("7",)
        assert db.execute(
            "SELECT external_symbol FROM instrument_mappings WHERE id = ?",
            ("mapping_xau_mt5",),
        ).fetchone() == ("XAUUSD.owner",)
