from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from app.journal import connection
from app.models import SubmitOrderCommand

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bybit_beta_monitors (
    account_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS live_order_routes (
    platform_order_id TEXT PRIMARY KEY,
    external_order_id TEXT,
    external_client_id TEXT NOT NULL UNIQUE,
    command_id TEXT NOT NULL UNIQUE,
    strategy_instance_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    instrument_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    adapter TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_live_order_routes_external
ON live_order_routes(external_order_id)
WHERE external_order_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS live_write_claims (
    command_id TEXT PRIMARY KEY,
    platform_order_id TEXT NOT NULL UNIQUE,
    payload_hash TEXT NOT NULL,
    adapter TEXT NOT NULL,
    strategy_instance_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    notional TEXT NOT NULL,
    business_date TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_live_write_claims_daily
ON live_write_claims(business_date, account_id, adapter);

CREATE TABLE IF NOT EXISTS live_strategy_routes (
    platform_order_id TEXT PRIMARY KEY,
    strategy_id TEXT NOT NULL UNIQUE,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    adapter TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS live_strategy_order_routes (
    strategy_id TEXT NOT NULL,
    order_id TEXT NOT NULL UNIQUE,
    platform_order_id TEXT NOT NULL,
    account_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (strategy_id, order_id)
);
"""


@dataclass(frozen=True)
class LiveOrderRoute:
    platform_order_id: str
    external_order_id: str | None
    external_client_id: str
    command_id: str
    strategy_instance_id: str
    account_id: str
    instrument_id: str
    symbol: str
    adapter: str


@dataclass(frozen=True)
class LiveWriteClaim:
    command_id: str
    notional: Decimal
    already_claimed: bool


@dataclass(frozen=True)
class LiveStrategyRoute:
    platform_order_id: str
    strategy_id: str
    account_id: str
    symbol: str
    adapter: str


def ensure_live_store() -> None:
    with connection() as db:
        db.executescript(SCHEMA_SQL)


def beta_monitor_ids() -> frozenset[str]:
    with connection() as db:
        return frozenset(row[0] for row in db.execute("SELECT account_id FROM bybit_beta_monitors"))


def register_beta_monitor(account_id: str) -> None:
    with connection() as db:
        db.execute(
            "INSERT INTO bybit_beta_monitors (account_id, created_at) VALUES (?,?)",
            (account_id, datetime.now(UTC).isoformat()),
        )


def stable_external_client_id(prefix: str, platform_order_id: str, length: int = 30) -> str:
    digest = hashlib.sha256(platform_order_id.encode("utf-8")).hexdigest()
    return f"{prefix}{digest}"[:length]


def record_order_route(
    command: SubmitOrderCommand,
    adapter: str,
    external_client_id: str,
    external_order_id: str | None = None,
) -> None:
    ensure_live_store()
    if command.strategy_instance_id is None:
        raise ValueError("Live order route requires strategy_instance_id")
    at = datetime.now(UTC).isoformat()
    with connection() as db:
        db.execute(
            """
            INSERT INTO live_order_routes (
                platform_order_id, external_order_id, external_client_id, command_id,
                strategy_instance_id, account_id, instrument_id, symbol, adapter,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(platform_order_id) DO UPDATE SET
                external_order_id = COALESCE(excluded.external_order_id, external_order_id),
                updated_at = excluded.updated_at
            """,
            (
                command.platform_order_id,
                external_order_id,
                external_client_id,
                command.command_id,
                command.strategy_instance_id,
                command.account_id,
                command.instrument_id,
                command.symbol.upper(),
                adapter,
                at,
                at,
            ),
        )


def update_external_order_id(platform_order_id: str, external_order_id: str) -> None:
    ensure_live_store()
    with connection() as db:
        db.execute(
            """
            UPDATE live_order_routes
            SET external_order_id = ?, updated_at = ?
            WHERE platform_order_id = ?
            """,
            (external_order_id, datetime.now(UTC).isoformat(), platform_order_id),
        )


def record_strategy_route(command: SubmitOrderCommand, adapter: str, strategy_id: str) -> None:
    ensure_live_store()
    at = datetime.now(UTC).isoformat()
    with connection() as db:
        existing = db.execute(
            "SELECT * FROM live_strategy_routes WHERE platform_order_id=? OR strategy_id=?",
            (command.platform_order_id, strategy_id),
        ).fetchall()
        for row in existing:
            if (
                row["platform_order_id"],
                row["strategy_id"],
                row["account_id"],
                row["symbol"],
                row["adapter"],
            ) != (
                command.platform_order_id,
                strategy_id,
                command.account_id,
                command.symbol.upper(),
                adapter,
            ):
                raise ValueError("Native strategy identity is already assigned to another route")
        if existing:
            return
        db.execute(
            """INSERT INTO live_strategy_routes
               (platform_order_id,strategy_id,account_id,symbol,adapter,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?)
               """,
            (
                command.platform_order_id,
                strategy_id,
                command.account_id,
                command.symbol.upper(),
                adapter,
                at,
                at,
            ),
        )


def get_strategy_route(
    *, platform_order_id: str | None = None, strategy_id: str | None = None
) -> LiveStrategyRoute | None:
    ensure_live_store()
    selected = [("platform_order_id", platform_order_id), ("strategy_id", strategy_id)]
    selected = [(field, value) for field, value in selected if value is not None]
    if len(selected) != 1:
        raise ValueError("Exactly one native strategy identity is required")
    with connection() as db:
        row = db.execute(
            f"SELECT * FROM live_strategy_routes WHERE {selected[0][0]} = ?", (selected[0][1],)
        ).fetchone()
    if row is None:
        return None
    return LiveStrategyRoute(
        row["platform_order_id"],
        row["strategy_id"],
        row["account_id"],
        row["symbol"],
        row["adapter"],
    )


def record_strategy_order_route(
    *, strategy_id: str, order_id: str, command: SubmitOrderCommand
) -> None:
    ensure_live_store()
    with connection() as db:
        owner = db.execute(
            "SELECT * FROM live_strategy_routes WHERE strategy_id=?", (strategy_id,)
        ).fetchone()
        if owner is None:
            raise ValueError("Native strategy route must exist before child order mapping")
        if (
            owner["platform_order_id"] != command.platform_order_id
            or owner["account_id"] != command.account_id
            or owner["symbol"] != command.symbol.upper()
        ):
            raise ValueError("Native child order identity is already assigned to another route")
        existing = db.execute(
            "SELECT * FROM live_strategy_order_routes WHERE order_id=? OR (strategy_id=? AND order_id=?)",
            (order_id, strategy_id, order_id),
        ).fetchall()
        for row in existing:
            if (
                row["strategy_id"] != strategy_id
                or row["platform_order_id"] != command.platform_order_id
            ):
                raise ValueError("Native child order identity is already assigned to another route")
        if existing:
            return
        db.execute(
            """INSERT INTO live_strategy_order_routes
               (strategy_id,order_id,platform_order_id,account_id,symbol,created_at)
               VALUES (?,?,?,?,?,?)""",
            (
                strategy_id,
                order_id,
                command.platform_order_id,
                command.account_id,
                command.symbol.upper(),
                datetime.now(UTC).isoformat(),
            ),
        )


def get_strategy_route_for_order(order_id: str) -> LiveStrategyRoute | None:
    ensure_live_store()
    with connection() as db:
        row = db.execute(
            """SELECT s.* FROM live_strategy_routes s
               JOIN live_strategy_order_routes c ON c.strategy_id=s.strategy_id
               WHERE c.order_id=?""",
            (order_id,),
        ).fetchone()
    if row is None:
        return None
    return LiveStrategyRoute(
        row["platform_order_id"],
        row["strategy_id"],
        row["account_id"],
        row["symbol"],
        row["adapter"],
    )


def get_order_route(
    *,
    platform_order_id: str | None = None,
    external_order_id: str | None = None,
    external_client_id: str | None = None,
    account_id: str | None = None,
) -> LiveOrderRoute | None:
    ensure_live_store()
    filters = {
        "platform_order_id": platform_order_id,
        "external_order_id": external_order_id,
        "external_client_id": external_client_id,
    }
    selected = [(field, value) for field, value in filters.items() if value is not None]
    if len(selected) != 1:
        raise ValueError("Exactly one live order identity is required")
    field, value = selected[0]
    account_filter = " AND account_id = ?" if account_id is not None else ""
    params = (value, account_id) if account_id is not None else (value,)
    with connection() as db:
        row = db.execute(
            f"SELECT * FROM live_order_routes WHERE {field} = ?" + account_filter,
            params,
        ).fetchone()
        if row is None and field == "external_order_id":
            child = db.execute(
                """SELECT r.*, c.order_id AS child_order_id FROM live_strategy_routes s
                   JOIN live_order_routes r ON r.platform_order_id=s.platform_order_id
                   JOIN live_strategy_order_routes c ON c.strategy_id=s.strategy_id
                   WHERE c.order_id=?"""
                + (" AND s.account_id=?" if account_id is not None else ""),
                (value, account_id) if account_id is not None else (value,),
            ).fetchone()
            if child is not None:
                parent = route_from_row(child)
                return LiveOrderRoute(
                    platform_order_id=parent.platform_order_id,
                    external_order_id=child["child_order_id"],
                    external_client_id=parent.external_client_id,
                    command_id=parent.command_id,
                    strategy_instance_id=parent.strategy_instance_id,
                    account_id=parent.account_id,
                    instrument_id=parent.instrument_id,
                    symbol=parent.symbol,
                    adapter=parent.adapter,
                )
    return route_from_row(row) if row is not None else None


def list_instrument_routes(*, account_id: str, symbol: str, adapter: str) -> list[LiveOrderRoute]:
    """Resolve an account's native instrument identity from persisted order routes."""
    ensure_live_store()
    with connection() as db:
        rows = db.execute(
            "SELECT * FROM live_order_routes WHERE account_id=? AND symbol=? AND adapter=?",
            (account_id, symbol.upper(), adapter),
        ).fetchall()
    return [route_from_row(row) for row in rows]


def claim_live_write(
    command: SubmitOrderCommand,
    adapter: str,
    notional: Decimal,
    max_daily_notional: Decimal | None = None,
) -> LiveWriteClaim:
    ensure_live_store()
    if command.strategy_instance_id is None:
        raise ValueError("Live write requires strategy_instance_id")
    normalized = {
        "commandId": command.command_id,
        "platformOrderId": command.platform_order_id,
        "strategyInstanceId": command.strategy_instance_id,
        "accountId": command.account_id,
        "instrumentId": command.instrument_id,
        "symbol": command.symbol.upper(),
        "side": command.side,
        "orderType": command.order_type,
        "quantity": format(command.quantity, "f"),
        "price": format(command.price, "f") if command.price is not None else None,
        "reduceOnly": command.reduce_only,
        "adapter": adapter,
        "notional": format(notional, "f"),
    }
    payload_hash = hashlib.sha256(
        json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    now = datetime.now(UTC)
    business_date = now.date().isoformat()
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT * FROM live_write_claims WHERE command_id = ?",
            (command.command_id,),
        ).fetchone()
        if existing is not None:
            if existing["payload_hash"] != payload_hash:
                raise ValueError("Live command identity was reused with a different payload")
            return LiveWriteClaim(
                command_id=command.command_id,
                notional=Decimal(existing["notional"]),
                already_claimed=True,
            )
        daily = db.execute(
            """
            SELECT COALESCE(SUM(CAST(notional AS REAL)), 0) AS total
            FROM live_write_claims
            WHERE business_date = ? AND account_id = ? AND adapter = ?
            """,
            (business_date, command.account_id, adapter),
        ).fetchone()
        daily_total = Decimal(str(daily["total"]))
        if (
            max_daily_notional is not None
            and max_daily_notional > 0
            and daily_total + notional > max_daily_notional
        ):
            raise ValueError("Live daily notional limit would be exceeded")
        db.execute(
            """
            INSERT INTO live_write_claims (
                command_id, platform_order_id, payload_hash, adapter,
                strategy_instance_id, account_id, symbol, notional,
                business_date, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                command.command_id,
                command.platform_order_id,
                payload_hash,
                adapter,
                command.strategy_instance_id,
                command.account_id,
                command.symbol.upper(),
                format(notional, "f"),
                business_date,
                now.isoformat(),
            ),
        )
    return LiveWriteClaim(
        command_id=command.command_id,
        notional=notional,
        already_claimed=False,
    )


def route_from_row(row) -> LiveOrderRoute:
    return LiveOrderRoute(
        platform_order_id=row["platform_order_id"],
        external_order_id=row["external_order_id"],
        external_client_id=row["external_client_id"],
        command_id=row["command_id"],
        strategy_instance_id=row["strategy_instance_id"],
        account_id=row["account_id"],
        instrument_id=row["instrument_id"],
        symbol=row["symbol"],
        adapter=row["adapter"],
    )
