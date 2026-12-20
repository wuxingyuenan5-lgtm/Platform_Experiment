"""Private, rebuildable account-history inputs and strategy page projections."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from app import database_connection as business
from app import management_history_repository as repository
from app.management_history_repository import store as store
from app.management_history_repository import store_path as store_path

_reader: ContextVar[sqlite3.Connection | None] = ContextVar("management_history", default=None)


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
    return str(store_path()), repository.read_revisions(db)


def prepare_store():
    if not repository.store_is_ready():
        snapshot = repository.read_initial_snapshot()
        repository.initialize_store(*snapshot)


@dataclass(frozen=True)
class HistoryState:
    phase: str
    advanced: bool
    pending: int


def advance_history(*, batch_size=3000) -> HistoryState:
    """Commit each bounded batch with its cursor. Only publish a reconciled view."""
    state, seeds = repository.read_progress()
    for name, upper, after in seeds:
        rows = repository.read_seed_batch(state, name, after, upper, batch_size)
        next_after = rows[-1][0] if len(rows) == batch_size else upper
        pending = repository.commit_seed_batch(name, rows, next_after)
        if next_after != upper:
            return HistoryState("backfill", True, pending)

    tip, cursor, selected = repository.read_change_batch(state, min(batch_size, 500))
    if selected:
        repository.commit_changes(selected, cursor)
    return HistoryState("ready" if cursor == tip else "catchup", bool(selected), tip - cursor)


def prune_applied_changes():
    """Bound the change queue using only committed isolated-store progress."""
    repository.prune_changes(keep=2000, limit=2000)
