"""Private, rebuildable account-history inputs and strategy page projections."""

from __future__ import annotations

import json
import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic

from app import database_connection as business

# These are the private inputs used by the read model. Keep reporting TEXT and
# original identities. Only the reporting worker can use this history copy.
HISTORY_TABLES = {
    "account_risk_snapshots": (
        ("account_id", "as_of"),
        ("currency", "equity", "asset_scope", "total_assets", "payload_json"),
    ),
    "account_capital_coverage": (
        ("account_id", "asset_scope", "start_at"), ("end_at",),
    ),
    "account_capital_movements": (
        ("account_id", "external_event_id", "asset_scope"),
        ("occurred_at", "currency", "amount"),
    ),
    "account_valuation_rates": (("account_id", "currency", "as_of"), ("usd_rate",)),
    "market_spread_snapshots": (
        ("id",), ("strategy_key", "strategy_instance_id", "observed_at", "payload_json"),
    ),
}

PROJECTIONS = """
CREATE TABLE strategy_management_projection (
    strategy_instance_id TEXT NOT NULL, account_id TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL, payload_json TEXT, updated_at TEXT, requested_at TEXT NOT NULL,
    attempted_at TEXT, error_code TEXT,
    PRIMARY KEY(strategy_instance_id, account_id, kind)
) WITHOUT ROWID
"""

_reader: ContextVar[sqlite3.Connection | None] = ContextVar("management_history", default=None)


def store_path():
    source = business.database_path().resolve()
    return source.with_name(source.stem + "-management.sqlite3")


def pack_history(value):
    """Compress only the rebuildable private copy. Keep JSON byte-identical."""
    if not isinstance(value, str) or len(value) < 256:
        return value
    raw = value.encode("utf-8")
    packed = zlib.compress(raw, level=1)
    return packed if len(packed) < len(raw) else value


def unpack_history(value):
    return zlib.decompress(value).decode("utf-8") if isinstance(value, bytes) else value


def _history_views(db):
    # Views are connection-local. SQLite can still push key/time filters to the
    # original indexes. Do not decompress a payload unless it is selected.
    db.create_function("history_json", 1, unpack_history, deterministic=True)
    for name, (keys, values) in HISTORY_TABLES.items():
        if "payload_json" in values:
            fields = ",".join(
                "history_json(payload_json) AS payload_json" if c == "payload_json" else c
                for c in keys + values
            )
            db.execute(f"CREATE TEMP VIEW {name} AS SELECT {fields} FROM main.{name}")


@contextmanager
def store(*, read_only=False) -> Iterator[sqlite3.Connection]:
    uri = store_path().as_uri() + ("?mode=ro" if read_only else "?mode=rwc")
    db = sqlite3.connect(uri, uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        if read_only:
            _history_views(db)
            db.execute("PRAGMA query_only=ON")
        with db:
            yield db
    finally:
        db.close()


@contextmanager
def _source() -> Iterator[sqlite3.Connection]:
    # A batch with a congested source yields to the API and retries later.
    with business.read_only_connection(timeout=0.075) as db:
        deadline = monotonic() + 0.25
        db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
        yield db


@contextmanager
def history_for_projection() -> Iterator[None]:
    with store(read_only=True) as db:
        token = _reader.set(db)
        try:
            yield
        finally:
            _reader.reset(token)


@contextmanager
def history_connection() -> Iterator[sqlite3.Connection]:
    db = _reader.get()
    if db is not None:
        yield db
    else:
        with business.read_only_connection() as source:
            yield source


def history_revisions() -> tuple[str, dict]:
    db = _reader.get()
    if db is None:
        return str(business.database_path()), {}
    return str(store_path()), {
        (row["instance_id"], row["day"]): row["revision"]
        for row in db.execute("SELECT * FROM management_cross_days")
    }


def _tip(db):
    row = db.execute(
        "SELECT seq FROM sqlite_sequence WHERE name='management_history_changes'"
    ).fetchone()
    return row[0] if row else 0


def prepare_store():
    if store_path().is_file():
        with store(read_only=True) as existing:
            if existing.execute(
                "SELECT 1 FROM sqlite_master WHERE name='management_history_state'"
            ).fetchone():
                return
    with business.read_only_connection() as source:
        source.execute("BEGIN")
        generation = source.execute(
            "SELECT generation FROM management_history_source"
        ).fetchone()[0]
        base = _tip(source)
        bounds = {
            name: source.execute(f"SELECT coalesce(max(rowid),0) FROM {name}").fetchone()[0]
            for name in HISTORY_TABLES
        }
        published = source.execute("SELECT * FROM strategy_management_projection").fetchall()
    with store() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='management_history_state'"
        ).fetchone():
            return
        db.execute(PROJECTIONS)
        db.execute(
            "CREATE TABLE management_history_state "
            "(id INTEGER PRIMARY KEY CHECK (id=1), generation TEXT NOT NULL, "
            "cursor INTEGER NOT NULL)"
        )
        db.execute("INSERT INTO management_history_state VALUES (1,?,?)", (generation, base))
        db.execute(
            "CREATE TABLE management_history_seed "
            "(table_name TEXT PRIMARY KEY, through_rowid INTEGER NOT NULL, "
            "next_after INTEGER NOT NULL)"
        )
        db.executemany(
            "INSERT INTO management_history_seed VALUES (?,?,0)", bounds.items()
        )
        for name, (keys, values) in HISTORY_TABLES.items():
            columns = ", ".join(f"{c} TEXT" for c in keys + values)
            db.execute(f"CREATE TABLE {name} ({columns}, PRIMARY KEY({','.join(keys)}))")
        db.execute(
            "CREATE INDEX idx_account_risk_observed_time "
            "ON account_risk_snapshots(account_id,julianday(as_of) DESC,asset_scope)"
        )
        db.execute(
            "CREATE INDEX idx_account_capital_coverage_end "
            "ON account_capital_coverage(account_id,asset_scope,julianday(end_at) DESC)"
        )
        db.execute(
            "CREATE INDEX idx_account_capital_movement_observed "
            "ON account_capital_movements(account_id,asset_scope,occurred_at)"
        )
        db.execute(
            "CREATE INDEX idx_management_cross_observed ON market_spread_snapshots "
            "(strategy_key,strategy_instance_id,observed_at)"
        )
        db.execute(
            "CREATE TABLE management_cross_days (instance_id TEXT, day TEXT, "
            "revision INTEGER NOT NULL, PRIMARY KEY(instance_id,day))"
        )
        db.executemany(
            "INSERT INTO strategy_management_projection VALUES (?,?,?,?,?,?,?,?)",
            published,
        )


def _write_rows(db, name, rows):
    keys, values = HISTORY_TABLES[name]
    columns = keys + values
    if "payload_json" in columns:
        pos = columns.index("payload_json")
        rows = (
            (*tuple(row)[:pos], pack_history(row[pos]), *tuple(row)[pos+1:])
            for row in rows
        )
    db.executemany(
        f"INSERT INTO {name} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) "
        f"ON CONFLICT({','.join(keys)}) DO UPDATE SET "
        + ",".join(f"{c}=excluded.{c}" for c in values),
        rows,
    )


@dataclass(frozen=True)
class HistoryState:
    phase: str
    advanced: bool
    pending: int


def advance_history(*, batch_size=3000) -> HistoryState:
    """Commit each bounded batch with its cursor. Only publish a reconciled view."""
    with store(read_only=True) as view:
        state = view.execute("SELECT * FROM management_history_state").fetchone()
        seeds = view.execute(
            "SELECT * FROM management_history_seed WHERE next_after<through_rowid "
            "ORDER BY table_name"
        ).fetchall()
    for seed in seeds:
        name, upper, after = seed
        keys, columns = HISTORY_TABLES[name]
        with _source() as source:
            source.execute("BEGIN")
            _check_source(source, state)
            rows = source.execute(
                f"SELECT rowid,{','.join(keys + columns)} FROM {name} "
                "WHERE rowid>? AND rowid<=? ORDER BY rowid LIMIT ?",
                (after, upper, batch_size),
            ).fetchall()
        with store() as db:
            _write_rows(db, name, (tuple(row)[1:] for row in rows))
            db.execute(
                "UPDATE management_history_seed SET next_after=? WHERE table_name=?",
                (rows[-1][0] if len(rows) == batch_size else upper, name),
            )
            pending = db.execute(
                "SELECT coalesce(sum(through_rowid-next_after),0) FROM management_history_seed"
            ).fetchone()[0]
        if len(rows) == batch_size and rows[-1][0] != upper:
            return HistoryState("backfill", True, pending)

    with _source() as source:
        source.execute("BEGIN")
        tip = _check_source(source, state)
        cursor = state["cursor"]
        changes = source.execute(
            "SELECT seq,source_table,key_json FROM management_history_changes WHERE seq>? "
            "ORDER BY seq LIMIT ?", (cursor, min(batch_size, 500))
        ).fetchall()
        selected = {}
        for name, key_json in dict.fromkeys((r[1], r[2]) for r in changes):
            keys, columns = HISTORY_TABLES[name]
            key = tuple(json.loads(key_json))
            row = source.execute(
                f"SELECT {','.join(keys + columns)} FROM {name} WHERE "
                + " AND ".join(f"{c}=?" for c in keys), key,
            ).fetchone()
            selected[name, key] = row
    if changes:
        cursor = changes[-1][0]
        with store() as db:
            touched_days = set()
            for (name, key), row in selected.items():
                if name == "market_spread_snapshots":
                    old_day = db.execute(
                        "SELECT strategy_instance_id,date(observed_at,'+8 hours') "
                        "FROM market_spread_snapshots WHERE id=?", key
                    ).fetchone()
                    if old_day is not None:
                        touched_days.add(tuple(old_day))
                if row is None:
                    keys, _ = HISTORY_TABLES[name]
                    db.execute(
                        f"DELETE FROM {name} WHERE " + " AND ".join(f"{key}=?" for key in keys), key
                    )
                else:
                    _write_rows(db, name, [row])
                    if name == "market_spread_snapshots":
                        touched_days.add(tuple(db.execute(
                            "SELECT strategy_instance_id,date(observed_at,'+8 hours') "
                            "FROM market_spread_snapshots WHERE id=?", key
                        ).fetchone()))
            db.executemany(
                "INSERT INTO management_cross_days VALUES (?,?,?) "
                "ON CONFLICT(instance_id,day) DO UPDATE SET revision=excluded.revision",
                ((instance, day, cursor) for instance, day in touched_days if instance and day),
            )
            db.execute("UPDATE management_history_state SET cursor=? WHERE id=1", (cursor,))
    return HistoryState("ready" if cursor == tip else "catchup", bool(changes), tip - cursor)


def _check_source(source, state):
    generation = source.execute("SELECT generation FROM management_history_source").fetchone()[0]
    tip = _tip(source)
    if generation != state["generation"] or tip < state["cursor"]:
        raise RuntimeError("Management history source restored or replaced; rebuild required")
    return tip


def prune_applied_changes():
    """Bound the change queue using only committed isolated-store progress."""
    with store(read_only=True) as view:
        state = view.execute("SELECT * FROM management_history_state").fetchone()
    with business.connection(timeout=0.075) as source:
        _check_source(source, state)
        source.execute(
            "DELETE FROM management_history_changes WHERE seq IN ("
            "SELECT seq FROM management_history_changes WHERE seq<=? ORDER BY seq LIMIT 2000)",
            (max(0, state["cursor"] - 2000),),
        )
