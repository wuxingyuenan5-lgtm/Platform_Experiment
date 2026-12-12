"""Background serving projection. HTTP reads never reconstruct financial history."""

import asyncio
import json
import logging
import multiprocessing
import sqlite3
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Literal, overload

from fastapi import BackgroundTasks, HTTPException

from app import monitor_health
from app.config import get_settings
from app.database import connection
from app.management_history import (
    HistoryState,
    advance_history,
    history_for_projection,
    prepare_store,
    prune_applied_changes,
    store,
    store_path,
)
from app.schemas import StrategyAccountSnapshotResponse, StrategyPnlResponse

logger = logging.getLogger(__name__)
_prune_due = 0.0
_history_state = HistoryState("starting", False, 0)
_batch_size = 3000


def request_projection(instance_id, account_id, kind):
    with connection() as db:
        if not db.execute("SELECT 1 FROM strategy_instances WHERE id=?", (instance_id,)).fetchone():
            raise HTTPException(404, "Strategy instance not found")
    prepare_store()
    _queue_keys([(instance_id, account_id or "", kind)])


def _queue_keys(keys):
    now = datetime.now(UTC)
    renew_before = (now - timedelta(seconds=30)).isoformat()
    with store() as db:
        db.executemany(
            "INSERT INTO strategy_management_projection "
            "(strategy_instance_id,account_id,kind,requested_at) VALUES (?,?,?,?) "
            "ON CONFLICT(strategy_instance_id,account_id,kind) DO UPDATE "
            "SET requested_at=excluded.requested_at "
            "WHERE requested_at<?",
            ((*key, now.isoformat(), renew_before) for key in keys),
        )


@overload
def read_projection(
    instance_id: str, *, account_id: str | None = None, kind: Literal["pnl"] = "pnl",
    background_tasks: BackgroundTasks | None = None,
) -> StrategyPnlResponse: ...


@overload
def read_projection(
    instance_id: str, *, account_id: str | None = None, kind: Literal["summary", "detail"],
    background_tasks: BackgroundTasks | None = None,
) -> StrategyAccountSnapshotResponse: ...


def read_projection(
    instance_id: str, *, account_id: str | None = None,
    kind: Literal["pnl", "summary", "detail"] = "pnl",
    background_tasks: BackgroundTasks | None = None,
) -> StrategyPnlResponse | StrategyAccountSnapshotResponse:
    prepare_store()
    with store(read_only=True) as db:
        row = db.execute(
            "SELECT * FROM strategy_management_projection "
            "WHERE strategy_instance_id=? AND account_id=? AND kind=?",
            (instance_id, account_id or "", kind),
        ).fetchone()
    if row is None:
        request_projection(instance_id, account_id, kind)
        raise HTTPException(503, "后台正在准备策略数据，请稍后重试", headers={"Retry-After": "2"})
    if not row["payload_json"]:
        request_projection(instance_id, account_id, kind)
        raise HTTPException(503, "后台正在准备策略数据，请稍后重试", headers={"Retry-After": "2"})
    if (
        kind == "detail"
        and background_tasks is not None
        and datetime.now(UTC) - datetime.fromisoformat(row["requested_at"]) > timedelta(seconds=30)
    ):
        # Persist demand after sending the response; ready reads need no writer lock.
        background_tasks.add_task(request_projection, instance_id, account_id, kind)
    payload = json.loads(row["payload_json"])
    stale = (
        bool(row["error_code"])
        or (datetime.now(UTC) - datetime.fromisoformat(row["updated_at"])).total_seconds() > 90
    )
    if stale:
        payload["dataQualityState"] = "stale"
        if kind == "pnl":
            payload["issues"] = list(
                set(payload.get("issues", [])) | {"management_projection_stale"}
            )
        else:
            payload["isStale"] = True
    model = StrategyPnlResponse if kind == "pnl" else StrategyAccountSnapshotResponse
    return model.model_validate(payload)


def prepare_keys():
    prepare_store()
    with connection() as db:
        instances = db.execute("SELECT id FROM strategy_instances").fetchall()
        rows = db.execute(
            "SELECT DISTINCT s.id,b.account_id FROM strategy_instances s "
            "JOIN strategy_account_bindings b ON b.strategy_instance_id=s.id "
            "WHERE b.status='active' AND b.role!='local_test'"
        ).fetchall()
    keys = [(row["id"], "", kind) for row in instances for kind in ("pnl", "summary")]
    keys.extend((row["id"], row["account_id"], "summary") for row in rows)
    _queue_keys(keys)


def _startup_projection_delay():
    """Let persisted, usable reports cover the first browser requests after restart."""
    if not store_path().exists():
        return 0.0
    with store(read_only=True) as db:
        row = db.execute(
            "SELECT min(updated_at) FROM strategy_management_projection "
            "WHERE updated_at IS NOT NULL AND kind IN ('summary','pnl')"
        ).fetchone()
    if row is None or row[0] is None:
        return 0.0
    age = (datetime.now(UTC) - datetime.fromisoformat(row[0])).total_seconds()
    return max(0.0, min(12.0, 90 - age))


def _summary_alias(db, instance_id: str, account_id: str, resolved_account: str | None):
    """Return the other summary key only when both select the same binding."""
    if not resolved_account:
        return account_id
    bindings = db.execute(
        "SELECT account_id,role FROM strategy_account_bindings "
        "WHERE strategy_instance_id=? AND status='active' AND role!='local_test' "
        "AND (role='primary' OR account_id=?)",
        (instance_id, resolved_account),
    ).fetchall()
    if (
        [row["account_id"] for row in bindings if row["role"] == "primary"]
        == [resolved_account]
        and sum(row["account_id"] == resolved_account for row in bindings) == 1
    ):
        return "" if account_id else resolved_account
    return account_id


def refresh_one(*, force=False):
    from app.catalog import get_strategy_account_snapshot, get_strategy_pnl

    global _history_state
    prepare_store()
    _history_state = advance_history(batch_size=_batch_size)
    if _history_state.phase != "ready":
        return True
    now = datetime.now(UTC)
    with store() as db:
        row = db.execute(
            "SELECT * FROM strategy_management_projection "
            "WHERE (updated_at IS NULL OR updated_at<?) "
            "AND (attempted_at IS NULL OR attempted_at<?) "
            "AND (kind!='detail' OR requested_at>?) "
            "ORDER BY payload_json IS NOT NULL,updated_at LIMIT 1",
            (
                (now if force else now - timedelta(seconds=30)).isoformat(),
                (now - timedelta(seconds=5)).isoformat(),
                (now - timedelta(minutes=10)).isoformat(),
            ),
        ).fetchone()
        if not row:
            return False
        key = (row["strategy_instance_id"], row["account_id"], row["kind"])
        db.execute(
            "UPDATE strategy_management_projection SET attempted_at=? "
            "WHERE strategy_instance_id=? AND account_id=? AND kind=?",
            (now.isoformat(), *key),
        )
    started = perf_counter()
    try:
        with history_for_projection():
            model = (
                get_strategy_pnl(key[0])
                if key[2] == "pnl"
                else get_strategy_account_snapshot(
                    key[0], account_id=key[1] or None, include_details=key[2] == "detail"
                )
            )
        payload = model.model_dump_json(by_alias=True)
        computed = perf_counter()
        account_key = key[1]
        alias_key = account_key
        if key[2] == "summary" and isinstance(model, StrategyAccountSnapshotResponse):
            # Prove the alias using current bindings before publishing the pair.
            with connection() as catalog_db:
                alias_key = _summary_alias(catalog_db, key[0], account_key, model.account_id)
        with store() as db:
            db.execute(
                "UPDATE strategy_management_projection "
                "SET payload_json=?,updated_at=?,error_code=NULL "
                "WHERE strategy_instance_id=? AND account_id IN (?,?) AND kind=?",
                (payload, datetime.now(UTC).isoformat(), key[0], account_key, alias_key, key[2]),
            )
    except Exception as exc:
        with store() as db:
            db.execute(
                "UPDATE strategy_management_projection SET error_code=? "
                "WHERE strategy_instance_id=? AND account_id=? AND kind=?",
                (type(exc).__name__, *key),
            )
        logger.warning("Management projection failed for %s: %s", key, type(exc).__name__)
    else:
        finished = perf_counter()
        if finished - started >= 1:
            logger.warning(
                "Slow management projection kind=%s compute_seconds=%.2f write_seconds=%.2f",
                key[2], computed - started, finished - computed,
            )
    return True


def refresh_and_check():
    global _prune_due, _batch_size
    started = perf_counter()
    try:
        worked = refresh_one()
    except sqlite3.OperationalError as exc:
        if getattr(exc, "sqlite_errorcode", None) not in (
            sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_INTERRUPT
        ):
            raise
        _batch_size = max(128, _batch_size // 2)
        logger.info("Management history read deferred after %.0fms (%s)",
                    (perf_counter() - started) * 1000, exc.sqlite_errorname)
        return False, False, {
            "historyPhase": "waiting_for_source", "historyPending": _history_state.pending
        }
    _batch_size = min(3000, _batch_size + 128)
    if _prune_due <= perf_counter():
        try:
            prune_applied_changes()
        except sqlite3.OperationalError:
            logger.info("Management change cleanup deferred while database is busy")
        _prune_due = perf_counter() + 60
    with store(read_only=True) as db:
        failed = db.execute(
            "SELECT 1 FROM strategy_management_projection WHERE error_code IS NOT NULL LIMIT 1"
        ).fetchone()
    return worked, bool(failed), {
        "historyPhase": _history_state.phase, "historyPending": _history_state.pending,
    }


def initialize_projection_worker(database_path):
    get_settings().database_path = database_path


async def run_management_projection_monitor():
    prepared = False
    while True:
        # History reconstruction is CPU-heavy even in a thread: it competes
        # with authenticated HTTP reads for the API interpreter's GIL. Keep
        # one serial worker and the same persisted projection/refresh rules.
        pool = ProcessPoolExecutor(
            max_workers=1,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=initialize_projection_worker,
            initargs=(str(Path(get_settings().database_path).resolve()),),
        )
        try:
            while True:
                monitor_health.begin("management_projection")
                try:
                    if not prepared:
                        await asyncio.to_thread(prepare_keys)
                        prepared = True
                        await asyncio.sleep(await asyncio.to_thread(_startup_projection_delay))
                    worked, failed, history = await asyncio.get_running_loop().run_in_executor(
                        pool, refresh_and_check
                    )
                    monitor_health.finish(
                        "management_projection",
                        "projection_failed" if failed else None,
                        details=history,
                    )
                except BrokenProcessPool:
                    monitor_health.finish("management_projection", "worker_exited")
                    break
                except Exception as exc:
                    worked = False
                    monitor_health.finish("management_projection", type(exc).__name__)
                await asyncio.sleep(0.04 if worked else 1)
        finally:
            # A cancelled await does not stop an in-flight child. Join it before
            # replacing the worker so two projection writers cannot overlap.
            await asyncio.to_thread(pool.shutdown, wait=True, cancel_futures=True)
        await asyncio.sleep(1)
