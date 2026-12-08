"""Isolated research storage. Explicit offline cutover preserves the legacy source."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app import database_connection as business
from app.config import get_settings
from app.strategy_research_series import (
    FUNDING_BASIS_METHOD,
    FUNDING_PAIR,
    funding_basis_view,
    negate_decimal_text,
    normalize_funding_archive_row,
)


def database_path():
    value = get_settings().strategy_research_database_path
    return Path(value).resolve() if value else business.database_path()


@contextmanager
def connection():
    path = database_path().resolve()
    # Never silently create an empty research history on a misspelled cutover path.
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def read_only_connection():
    db = sqlite3.connect(database_path().resolve().as_uri() + "?mode=ro", uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    try:
        yield db
    finally:
        db.close()


def stamp_basis_parameters(params):
    if params["pairId"] == FUNDING_PAIR:
        params["basisDefinition"] = FUNDING_BASIS_METHOD
    return params


def _upgrade_parameters(params):
    if params.get("pairId") != FUNDING_PAIR or params.get("basisDefinition"):
        return False
    for key in ("entryThreshold", "exitTarget"):
        params[key] = negate_decimal_text(params[key])
    if "costProfile" in params:
        for key in ("entrySpread", "exitSpread"):
            params["costProfile"][key] = negate_decimal_text(params["costProfile"][key])
        for key in ("entryThresholds", "exitTargets"):
            if key in params:
                params[key] = [negate_decimal_text(value) for value in params[key]]
    stamp_basis_parameters(params)
    return True


def upgrade_funding_basis():
    """Atomically migrate the serving DB and the projection's restart state."""
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS research_strategy_storage_migrations "
            "(name TEXT PRIMARY KEY)"
        )
        if db.execute(
            "SELECT 1 FROM research_strategy_storage_migrations WHERE name=?",
            (FUNDING_BASIS_METHOD,),
        ).fetchone():
            return {}
        counts = {}
        for kind, aggregate in (
            ("funding_basis", "ohlc"),
            ("spread_valid", "ohlc"),
            ("spread_all", "ohlc"),
            ("spread_minute", "values"),
            ("spread_latest", None),
        ):
            filters = "kind=?" if kind == "funding_basis" else "kind=? AND entity=?"
            args = (kind,) if kind == "funding_basis" else (kind, FUNDING_PAIR)
            rows = db.execute(
                "SELECT entity,at_ms,payload_json FROM research_strategy_projection "
                f"WHERE {filters}",
                args,
            )
            counts[kind] = 0
            while batch := rows.fetchmany(2000):
                updates = []
                for entity, stamp, payload_json in batch:
                    payload = json.loads(payload_json)
                    updated = funding_basis_view(payload, aggregate=aggregate)
                    if updated is not payload:
                        updates.append(
                            (json.dumps(updated, separators=(",", ":")), kind, entity, stamp)
                        )
                db.executemany(
                    "UPDATE research_strategy_projection SET payload_json=? "
                    "WHERE kind=? AND entity=? AND at_ms=?",
                    updates,
                )
                counts[kind] += len(updates)

        row = db.execute(
            "SELECT state_json FROM research_strategy_projection_cursor WHERE id=1"
        ).fetchone()
        if row:
            state = json.loads(row[0])
            if FUNDING_PAIR in state:
                tail = state[FUNDING_PAIR]
                tail["events"] = [normalize_funding_archive_row(event) for event in tail["events"]]
                db.execute(
                    "UPDATE research_strategy_projection_cursor SET state_json=? WHERE id=1",
                    (json.dumps(state),),
                )

        for table, key, column in (
            ("research_strategy_experiments", "run_id", "parameters_json"),
            ("research_strategy_drafts", "id", "payload_json"),
        ):
            for row_id, payload_json in db.execute(f"SELECT {key},{column} FROM {table}"):
                params = json.loads(payload_json)
                if _upgrade_parameters(params):
                    db.execute(
                        f"UPDATE {table} SET {column}=? WHERE {key}=?", (json.dumps(params), row_id)
                    )
        db.execute(
            "INSERT INTO research_strategy_storage_migrations(name) VALUES(?)",
            (FUNDING_BASIS_METHOD,),
        )
    return counts


def migrate(source, destination):
    """Run while API writers are stopped; atomic destination publication, no source deletion."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    pending = destination.with_suffix(".pending")
    if pending.exists():
        raise FileExistsError(pending)
    db = sqlite3.connect(pending.as_uri(), uri=True)
    try:
        db.execute("ATTACH DATABASE ? AS legacy", (source.as_uri() + "?mode=ro",))
        objects = db.execute(
            "SELECT type,name,tbl_name,sql FROM legacy.sqlite_master "
            "WHERE (tbl_name LIKE 'research_strategy_%' "
            "OR tbl_name='funding_basis_projection_cursor') "
            "AND sql IS NOT NULL ORDER BY type DESC"
        ).fetchall()
        counts = {}
        for kind, name, _table, sql in objects:
            if kind != "table":
                continue
            db.execute(sql)
            columns = "rowid,*" if name == "research_strategy_parts" else "*"
            db.execute(
                f'INSERT INTO main."{name}" SELECT {columns} FROM legacy."{name}"'
                if columns == "*"
                else f'INSERT INTO main."{name}"(rowid,'
                + ",".join(
                    '"' + row[1] + '"' for row in db.execute(f'PRAGMA legacy.table_info("{name}")')
                )
                + f') SELECT rowid,* FROM legacy."{name}"'
            )
            count = db.execute(f'SELECT COUNT(*) FROM main."{name}"').fetchone()[0]
            assert count == db.execute(f'SELECT COUNT(*) FROM legacy."{name}"').fetchone()[0]
            counts[name] = count
        for kind, _name, _table, sql in objects:
            if kind == "index":
                db.execute(sql)
        db.commit()
        if db.execute("PRAGMA main.quick_check").fetchone()[0] != "ok":
            raise ValueError("research copy integrity failed")
    finally:
        db.close()
    pending.replace(destination)
    return counts
