"""Log slow interactive paths with the database and worker context of that request."""

import logging
import sqlite3
from contextvars import ContextVar
from dataclasses import dataclass
from time import perf_counter

from prometheus_client import Histogram
from starlette.middleware.base import BaseHTTPMiddleware

from app import monitor_health

LOG = logging.getLogger(__name__)
REQUEST_SECONDS = Histogram(
    "vg_platform_interactive_request_seconds",
    "Server time of selected interactive API requests",
    ("route",),
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)


@dataclass
class DatabaseTiming:
    sql_ms: float = 0
    commit_ms: float = 0
    max_sql_ms: float = 0
    busy_errors: int = 0


active_timing: ContextVar[DatabaseTiming | None] = ContextVar(
    "request_database_timing", default=None
)


def _timed(operation, *args, commit=False):
    timing = active_timing.get()
    started = perf_counter()
    try:
        return operation(*args)
    except sqlite3.OperationalError as exc:
        if timing is not None and (getattr(exc, "sqlite_errorcode", 0) & 255) in (
            sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED
        ):
            timing.busy_errors += 1
        raise
    finally:
        if timing is not None:
            elapsed = (perf_counter() - started) * 1000
            if commit:
                timing.commit_ms += elapsed
            else:
                timing.sql_ms += elapsed
                timing.max_sql_ms = max(timing.max_sql_ms, elapsed)


class TimedCursor(sqlite3.Cursor):
    def execute(self, sql, parameters=()):
        return _timed(super().execute, sql, parameters)

    def fetchone(self):
        return _timed(super().fetchone)

    def fetchall(self):
        return _timed(super().fetchall)


class TimedConnection(sqlite3.Connection):
    def execute(self, sql, parameters=()):
        return self.cursor(factory=TimedCursor).execute(sql, parameters)

    def commit(self):
        return _timed(super().commit, commit=True)


class RequestTimingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if not (
            path.endswith(("/auth/login", "/auth/me", "/account-snapshot"))
            or "/research/market-detail/" in path
            or ("/strategies/instances/" in path and path.endswith("/pnl"))
        ):
            return await call_next(request)
        timing = DatabaseTiming()
        token = active_timing.set(timing)
        started = perf_counter()
        try:
            return await call_next(request)
        finally:
            active_timing.reset(token)
            elapsed = (perf_counter() - started) * 1000
            route = getattr(request.scope.get("route"), "path", "unmatched")
            REQUEST_SECONDS.labels(route).observe(elapsed / 1000)
            if elapsed >= 500:
                workers = {
                    name: monitor_health.snapshot(name, enabled=True, deadline=600)
                    for name in (
                        "management_projection", "account_sync", "account_history", "data_audit"
                    )
                }
                LOG.warning(
                    "Slow request route=%s elapsedMs=%.0f sqliteMs=%.0f sqliteMaxMs=%.0f "
                    "commitMs=%.0f sqliteBusyErrors=%d runningWorkers=%s historyPhase=%s",
                    route,
                    elapsed, timing.sql_ms, timing.max_sql_ms, timing.commit_ms,
                    timing.busy_errors,
                    ",".join(name for name, info in workers.items() if info.get("running")),
                    workers["management_projection"].get("historyPhase", "starting"),
                )
