"""Local research preflight and verified backup. Does not enable connectivity or trading."""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.database_connection import read_only_connection
from app.disaster_recovery import integrity_result, online_backup, sha256_file
from app.schema_migrations import PLATFORM_MIGRATIONS, validate_migrations
from app.storage_inventory import prepare_backup, record_verified
from app.strategy_research_repository import assert_sqlite_safe, backup, verify_backup
from app.user_product_migrations import USER_PRODUCT_MIGRATIONS

parser = argparse.ArgumentParser()
parser.add_argument(
    "action", choices=["check", "backup", "verify-backup", "backup-business", "verify-business"]
)
parser.add_argument("--destination", type=Path)
args = parser.parse_args()


def migration_preflight(db: sqlite3.Connection) -> dict:
    """Report only migrations the current database initializer can apply."""
    migrations = tuple(
        sorted((*PLATFORM_MIGRATIONS, *USER_PRODUCT_MIGRATIONS), key=lambda item: item.version)
    )
    validate_migrations(migrations)
    table = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
    ).fetchone()
    if table is None:
        raise RuntimeError("schema_migrations ledger is missing; refusing startup migration")
    applied = {
        int(row["version"]): (row["name"], row["checksum"])
        for row in db.execute("SELECT version,name,checksum FROM schema_migrations")
    }
    latest = migrations[-1].version
    if max(applied, default=0) > latest:
        raise RuntimeError("Database migration ledger is ahead of code")
    pending = []
    for migration in migrations:
        record = applied.get(migration.version)
        if record is None:
            pending.append(migration.version)
        elif record != (migration.name, migration.checksum):
            raise RuntimeError(f"Schema migration {migration.version} changed after it was applied")
    return {
        "migration": max(applied, default=0),
        "latest": latest,
        "pending": pending,
        "migrationPending": bool(pending),
    }


def backup_business(destination: Path) -> dict:
    settings = get_settings()
    business = Path(settings.database_path).resolve()
    research = (
        Path(settings.strategy_research_database_path).resolve()
        if settings.strategy_research_database_path
        else business
    )
    if business == research:
        return {"status": "not_required", "sameAsResearch": True}
    if not business.exists():
        raise RuntimeError(f"Business database is unavailable: {business}")
    destination.mkdir(parents=True, exist_ok=False)
    target = destination / "business-platform.db"
    prepare_backup(target)
    online_backup(business, target)
    integrity = integrity_result(target)
    if integrity != "ok":
        raise RuntimeError(f"Business backup integrity failed: {integrity}")
    checksum = sha256_file(target)
    target.with_suffix(".db.sha256").write_text(f"{checksum}  {target.name}\n", encoding="ascii")
    record_verified(target, "business")
    return {"status": "verified", "integrity": integrity, "path": str(target), "sha256": checksum}


def verify_business(destination: Path) -> dict:
    """Validate an offline snapshot without creating a database or SQLite sidecars."""
    target = destination / "business-platform.db"
    checksum = target.with_suffix(".db.sha256")
    if not target.is_file() or not checksum.is_file():
        raise ValueError("Business backup or its SHA-256 file is missing")
    if any(Path(str(target) + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("Expected a standalone business backup without a journal")
    if checksum.read_text(encoding="ascii").split() != [sha256_file(target), target.name]:
        raise ValueError("Business backup checksum or filename mismatch")
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Business backup integrity check failed")
        db.row_factory = sqlite3.Row
        migrations = migration_preflight(db)
    return {"status": "verified", "integrity": "ok", "checksum": "ok", **migrations}


if args.action == "check":
    settings = get_settings()
    database = Path(settings.database_path).resolve()
    if not database.is_file():
        raise RuntimeError(f"Business database is unavailable: {database}")
    with read_only_connection() as db:
        assert_sqlite_safe(db)
        migrations = migration_preflight(db)
        print(
            json.dumps(
                {
                    "sqliteVersion": sqlite3.sqlite_version,
                    "journalMode": db.execute("PRAGMA journal_mode").fetchone()[0],
                    "synchronous": db.execute("PRAGMA synchronous").fetchone()[0],
                    "liveWrite": settings.live_trading_enabled,
                    "researchEnabled": settings.strategy_research_enabled,
                    "database": str(database),
                    "archive": str(Path(settings.strategy_research_path).resolve()),
                    **migrations,
                }
            )
        )
        if settings.live_trading_enabled:
            raise SystemExit("Live Write is active; research startup must not change trading mode")
elif args.action == "backup":
    if args.destination is None:
        parser.error("--destination is required")
    print(json.dumps(backup(args.destination.resolve())))
elif args.action == "verify-backup":
    if args.destination is None:
        parser.error("--destination is required")
    print(json.dumps(verify_backup(args.destination)))
else:
    if args.destination is None:
        parser.error("--destination is required")
    operation = verify_business if args.action == "verify-business" else backup_business
    print(json.dumps(operation(args.destination.resolve())))
