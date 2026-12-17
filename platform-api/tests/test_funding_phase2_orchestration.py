from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import connection, initialize_database
from app.main import app
from app.schema_migrations import apply_platform_migrations
from app.strategies.adapters.funding_carry import build_funding_carry_plan
from app.strategies.domain import StrategyInstructionAction
from app.strategies.funding_orchestration import _attempt_status_from_order_status
from app.strategies.instruction_service import (
    CreateStrategyInstructionRequest,
    create_instruction,
    execute_instruction,
)

pytestmark = pytest.mark.integration

REPO_ROOT = Path(os.environ.get("VG_REPO_ROOT") or Path(__file__).resolve().parents[2])
RUNTIME_DIR = Path(os.environ.get("VG_RUNTIME_DIR") or REPO_ROOT / "execution-runtime")
RUNTIME_PYTHON = RUNTIME_DIR / ".venv" / "Scripts" / "python.exe"
if not RUNTIME_PYTHON.exists():
    RUNTIME_PYTHON = Path(sys.executable)

FUNDING_ENDPOINT = "/api/v1/trading/funding/market-command"
INSTANCE_ID = "strategy_funding_arbitrage_instance_default"
ACCOUNT_ID = "account_sim_usdt"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _start_runtime(journal_dir: Path) -> tuple[subprocess.Popen, str, Path]:
    port = _free_port()
    env = dict(os.environ)
    env["VG_RUNTIME_GATEWAY_NAME"] = "fake"
    env["VG_RUNTIME_JOURNAL_PATH"] = str(journal_dir / "runtime_journal.db")
    env["VG_RUNTIME_LIVE_WRITE_ENABLED"] = "false"
    log_file = journal_dir / "runtime.log"
    log_out = log_file.open("ab")
    proc = subprocess.Popen(
        [
            str(RUNTIME_PYTHON),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(RUNTIME_DIR),
        env=env,
        stdout=log_out,
        stderr=subprocess.STDOUT,
    )
    return proc, f"http://127.0.0.1:{port}", log_file


def _wait_runtime_ready(proc: subprocess.Popen, base_url: str) -> bool:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return False
        try:
            with httpx.Client(timeout=1.0) as client:
                if client.get(f"{base_url}/status").status_code == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


@pytest.fixture
def runtime(tmp_path: Path):
    journal_dir = tmp_path / "runtime-journal"
    journal_dir.mkdir()
    proc, base_url, log_file = _start_runtime(journal_dir)
    assert _wait_runtime_ready(proc, base_url), f"runtime did not become ready; log={log_file}"
    yield base_url, journal_dir
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _seed_environment(tmp_path: Path, runtime_url: str) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "funding-phase2-orchestration.db")
    settings.default_trading_environment = "simulation"
    settings.runtime_base_url = runtime_url
    settings.live_trading_enabled = True
    settings.environment = "development"
    settings.auth_mode = "development"
    initialize_database()
    apply_platform_migrations()
    with connection() as db:
        db.execute("UPDATE accounts SET status = 'active' WHERE id = ?", (ACCOUNT_ID,))
        db.execute(
            "UPDATE strategy_instances SET status = 'active' WHERE id = ?",
            (INSTANCE_ID,),
        )


def _seed_script(
    journal_dir: Path,
    *,
    symbol: str,
    behavior: str,
    partial_fill_quantity: str | None = None,
    partial_fill_price: str | None = None,
    cancel_terminal_after_queries: int = 0,
) -> None:
    import sqlite3

    with sqlite3.connect(journal_dir / "runtime_journal.db") as db:
        db.execute(
            """
            INSERT INTO fake_venue_order_scripts (
                symbol, behavior, partial_fill_quantity, partial_fill_price,
                cancel_terminal_after_queries, created_at, consumed_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                symbol,
                behavior,
                partial_fill_quantity,
                partial_fill_price,
                cancel_terminal_after_queries,
                datetime.now(UTC).isoformat(),
            ),
        )


def _set_quote(journal_dir: Path, *, symbol: str, bid: str, ask: str, last: str = "100") -> None:
    import sqlite3

    with sqlite3.connect(journal_dir / "runtime_journal.db") as db:
        db.execute(
            """
            INSERT INTO fake_venue_quotes (symbol, bid, ask, last, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                bid = excluded.bid,
                ask = excluded.ask,
                last = excluded.last,
                updated_at = excluded.updated_at
            """,
            (symbol, bid, ask, last, datetime.now(UTC).isoformat()),
        )


def _set_runtime_position(
    journal_dir: Path,
    *,
    account_id: str,
    instrument_id: str,
    symbol: str,
    net_quantity: str,
    currency: str = "USDT",
) -> None:
    import sqlite3

    with sqlite3.connect(journal_dir / "runtime_journal.db") as db:
        db.execute(
            """
            INSERT INTO fake_venue_positions (
                account_id, instrument_id, symbol, net_quantity, average_price, currency, updated_at
            ) VALUES (?, ?, ?, ?, NULL, ?, ?)
            ON CONFLICT(account_id, instrument_id) DO UPDATE SET
                symbol = excluded.symbol,
                net_quantity = excluded.net_quantity,
                updated_at = excluded.updated_at
            """,
            (
                account_id,
                instrument_id,
                symbol,
                net_quantity,
                currency,
                datetime.now(UTC).isoformat(),
            ),
        )


def _instruction_row(instruction_id: str):
    with connection() as db:
        return db.execute("SELECT * FROM strategy_runs WHERE id = ?", (instruction_id,)).fetchone()


def _attempt_rows(batch_id: str) -> list[dict[str, object]]:
    with connection() as db:
        rows = db.execute(
            """
            SELECT attempt_number, idempotency_key, limit_price,
                   requested_quantity, order_id, status,
                   cancel_requested_at, cancel_terminal_at
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
            ORDER BY attempt_number
            """,
            (batch_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def _release_rows(batch_id: str) -> list[dict[str, object]]:
    with connection() as db:
        rows = db.execute(
            """
            SELECT child_id, release_quantity, cumulative_spot_quantity, status, order_id
            FROM funding_spot_release_commands
            WHERE batch_id = ?
            ORDER BY created_at, child_id
            """,
            (batch_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def _age_attempt(batch_id: str, attempt_number: int, *, seconds: int = 5) -> None:
    stale = (datetime.now(UTC) - timedelta(seconds=seconds)).isoformat()
    with connection() as db:
        db.execute(
            """
            UPDATE funding_perpetual_attempts
            SET created_at = ?, updated_at = ?
            WHERE batch_id = ? AND attempt_number = ?
            """,
            (stale, stale, batch_id, attempt_number),
        )


def _assert_tick_aligned(value: str | object, tick: str) -> None:
    price = Decimal(str(value))
    tick_value = Decimal(tick)
    steps = price / tick_value
    assert steps == steps.to_integral_value(), (price, tick_value)


def _make_instruction(
    idempotency_key: str,
    *,
    quantity: str = "1",
    execution_policy: str = "post_only_chase",
    spot_quantity: str | None = None,
) -> str:
    instruction = create_instruction(
        INSTANCE_ID,
        CreateStrategyInstructionRequest(
            idempotencyKey=idempotency_key,
            action="open",
            parameters={
                "perpetualSymbol": "BTCUSDT",
                "perpetualQuantity": quantity,
                "spotSymbol": "BTCUSDT",
                "spotQuantity": spot_quantity or quantity,
                "executionPolicy": execution_policy,
                **({"perpetualLimitPrice": "99"} if execution_policy == "fok" else {}),
            },
            reason="phase2 orchestration test",
        ),
        requested_by="ceo-test",
    )
    return str(instruction["instructionId"])


def _authorize_ceo_client(client: TestClient) -> str:
    from app.user_service import create_initial_ceo, issue_browser_session

    user = create_initial_ceo(
        username="funding-owner", password=secrets.token_urlsafe(24) + "Aa1!"
    )
    issued = issue_browser_session(
        user_id=user.id, ip_address="127.0.0.1", user_agent="pytest", now=datetime.now(UTC)
    )
    settings = get_settings()
    client.cookies.set(settings.session_cookie_name, issued.session_token)
    client.headers.update(
        {"Origin": settings.allowed_cors_origins[0], "X-CSRF-Token": issued.csrf_token}
    )
    return user.id


def _live_ceo_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Request-ID": "phase2-funding"}


def _configure_live_ceo_auth(tmp_path: Path) -> None:
    settings = get_settings()
    settings.environment = "development"
    settings.auth_mode = "development"
    settings.development_user_id = "ceo-principal-1"
    settings.database_path = str(tmp_path / "funding-phase2-auth.db")


def test_first_postonly_no_fill_is_not_treated_as_completed_and_uses_tick_aligned_attempt_price(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.03", ask="100.07")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )

    instruction_id = _make_instruction("phase2-first-no-fill")
    result = execute_instruction(instruction_id)

    assert result.status == "executing"
    attempts = _attempt_rows(result.batch_id)
    assert len(attempts) == 1
    assert attempts[0]["attempt_number"] == 1
    _assert_tick_aligned(attempts[0]["limit_price"], "0.01")
    assert attempts[0]["status"] in {"acknowledged", "accepted"}
    assert _release_rows(result.batch_id) == []
    assert _instruction_row(instruction_id)["status"] == "executing"


def test_cancel_ack_is_not_terminal_and_repost_waits_for_authoritative_cancel_terminal(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.03", ask="100.07")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )

    instruction_id = _make_instruction("phase2-cancel-terminal")
    first = execute_instruction(instruction_id)
    _age_attempt(first.batch_id, 1)

    second = execute_instruction(instruction_id)
    attempts_after_cancel_request = _attempt_rows(second.batch_id)
    assert len(attempts_after_cancel_request) == 1
    assert attempts_after_cancel_request[0]["cancel_requested_at"] is not None

    third = execute_instruction(instruction_id)
    attempts_after_ack = _attempt_rows(third.batch_id)
    assert len(attempts_after_ack) == 1, attempts_after_ack

    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.13", ask="100.17")
    fourth = execute_instruction(instruction_id)
    attempts_after_terminal = _attempt_rows(fourth.batch_id)
    assert len(attempts_after_terminal) == 2, attempts_after_terminal
    assert attempts_after_terminal[0]["status"] == "canceled"
    assert attempts_after_terminal[0]["cancel_terminal_at"] is not None
    assert attempts_after_terminal[1]["attempt_number"] == 2
    assert (
        attempts_after_terminal[1]["idempotency_key"]
        != attempts_after_terminal[0]["idempotency_key"]
    )
    _assert_tick_aligned(attempts_after_terminal[1]["limit_price"], "0.01")


def test_partial_fill_releases_first_spot_delta_and_repeat_resume_does_not_duplicate_release(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.4",
        partial_fill_price="100.1",
    )

    instruction_id = _make_instruction("phase2-partial-release")
    first = execute_instruction(instruction_id)
    second = execute_instruction(instruction_id)

    releases = _release_rows(second.batch_id)
    assert first.status == "partially_executed"
    assert second.status == "partially_executed"
    assert len(releases) == 1, releases
    assert Decimal(str(releases[0]["release_quantity"])) == Decimal("0.4")
    assert Decimal(str(releases[0]["cumulative_spot_quantity"])) == Decimal("0.4")
    assert releases[0]["status"] == "filled"

    with connection() as db:
        spot_commands = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM trade_commands
            WHERE idempotency_key LIKE 'funding-spot:%'
            """
        ).fetchone()
    assert int(spot_commands["count"]) == 1


def test_spot_release_without_fill_never_becomes_closable_inventory(runtime, tmp_path, monkeypatch):
    from app.strategies.funding_workspace import get_funding_instruction_workspace

    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.4",
        partial_fill_price="100.1",
    )
    # Pause delivery after the durable release claim, before any Spot order.
    from app.strategies import funding_orchestration

    submit_spot = funding_orchestration._submit_spot_release
    monkeypatch.setattr(funding_orchestration, "_submit_spot_release", lambda **_: None)
    instruction_id = _make_instruction("phase2-unfilled-spot")
    execute_instruction(instruction_id)
    workspace = get_funding_instruction_workspace(instruction_id)["workspaceState"]
    assert Decimal(workspace["cumulativePerpetualFill"]) == Decimal("0.4")
    assert Decimal(workspace["spotReleases"][0]["cumulativeSpotQuantity"]) == Decimal("0.4")
    assert Decimal(workspace["cumulativeSpotFill"]) == Decimal("0")
    monkeypatch.setattr(funding_orchestration, "_submit_spot_release", submit_spot)
    execute_instruction(instruction_id)
    recovered = get_funding_instruction_workspace(instruction_id)["workspaceState"]
    assert Decimal(recovered["cumulativeSpotFill"]) == Decimal("0.4")
    assert len(recovered["spotReleases"]) == 1


def test_concurrent_close_intents_cannot_reserve_the_same_open_quantity(runtime, tmp_path):
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    instruction_id = _make_instruction("phase2-close-capacity-open")
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)

    def close_intent(key):
        try:
            create_instruction(
                INSTANCE_ID,
                CreateStrategyInstructionRequest(
                    idempotencyKey=key,
                    action="close",
                    parameters={
                        "perpetualSymbol": "BTCUSDT",
                        "spotSymbol": "BTCUSDT",
                        "perpetualQuantity": "0.7",
                        "spotQuantity": "0.7",
                        "targetOpenInstructionId": instruction_id,
                    },
                ),
                requested_by="ceo-test",
            )
            return 200
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(close_intent, ["phase2-close-capacity-a", "phase2-close-capacity-b"])
        )
    assert sorted(results) == [200, 409]


def test_second_cumulative_fill_only_releases_new_decimal_delta(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="1.007",
        partial_fill_price="100.1",
    )
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.002",
        partial_fill_price="100.2",
    )

    instruction_id = _make_instruction("phase2-decimal-delta", quantity="1.009")
    first = execute_instruction(instruction_id)
    _age_attempt(first.batch_id, 1)
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.1", ask="100.2")
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)

    releases = _release_rows(first.batch_id)
    assert [Decimal(str(row["release_quantity"])) for row in releases] == [
        Decimal("1.007"),
        Decimal("0.002"),
    ]
    assert sum(
        (Decimal(str(row["release_quantity"])) for row in releases),
        Decimal("0"),
    ) == Decimal("1.009")


def test_second_attempt_uses_residual_quantity_and_caps_runtime_partial_fill_to_remaining(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.4",
        partial_fill_price="100.1",
        cancel_terminal_after_queries=1,
    )
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="1.0",
        partial_fill_price="100.2",
    )

    instruction_id = _make_instruction("phase2-residual-attempt")
    first = execute_instruction(instruction_id)
    _age_attempt(first.batch_id, 1)
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.1", ask="100.2")
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)

    attempts = _attempt_rows(first.batch_id)
    releases = _release_rows(first.batch_id)
    assert len(attempts) == 2, attempts
    assert Decimal(str(attempts[0]["requested_quantity"])) == Decimal("1")
    assert Decimal(str(attempts[1]["requested_quantity"])) == Decimal("0.6")
    assert [Decimal(str(row["release_quantity"])) for row in releases] == [
        Decimal("0.4"),
        Decimal("0.6"),
    ]


def test_same_instruction_concurrent_resume_claims_one_release_and_one_spot_command(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.5",
        partial_fill_price="100.1",
    )
    instruction_id = _make_instruction("phase2-concurrent-release")

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: execute_instruction(instruction_id), range(2)))

    batch_id = str(_instruction_row(instruction_id)["execution_batch_id"])
    releases = _release_rows(batch_id)
    assert len(releases) == 1, releases
    with connection() as db:
        count = db.execute(
            """
            SELECT COUNT(*) AS count FROM trade_commands
            WHERE idempotency_key LIKE 'funding-spot:%'
            """
        ).fetchone()
    assert int(count["count"]) == 1


def test_same_price_cancel_terminal_does_not_repost_until_quote_moves_one_tick(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.03", ask="100.07")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )

    instruction_id = _make_instruction("phase2-no-same-price-repost")
    first = execute_instruction(instruction_id)
    _age_attempt(first.batch_id, 1)

    execute_instruction(instruction_id)
    execute_instruction(instruction_id)
    still_one = execute_instruction(instruction_id)

    attempts = _attempt_rows(still_one.batch_id)
    assert len(attempts) == 1, attempts
    assert attempts[0]["status"] == "canceled"

    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.04", ask="100.08")
    moved = execute_instruction(instruction_id)
    moved_attempts = _attempt_rows(moved.batch_id)
    assert len(moved_attempts) == 2, moved_attempts
    assert Decimal(str(moved_attempts[1]["limit_price"])) == Decimal("100.08")


def test_two_funding_instructions_cannot_hold_execution_lease_concurrently(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )

    first_id = _make_instruction("phase2-lease-first")
    execute_instruction(first_id)
    second_id = _make_instruction("phase2-lease-second")

    with pytest.raises(HTTPException) as exc:
        execute_instruction(second_id)

    assert exc.value.status_code == 409
    assert "Active execution batch blocks new strategy instruction" in str(exc.value.detail)
    from app.strategies.funding_runner import pending_instruction_ids

    assert second_id not in pending_instruction_ids()


def test_result_unknown_keeps_lease_and_creates_no_new_attempt_or_spot(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(journal_dir, symbol="BTCUSDT", behavior="result_unknown")

    instruction_id = _make_instruction("phase2-result-unknown")
    first = execute_instruction(instruction_id)
    second = execute_instruction(instruction_id)

    attempts = _attempt_rows(first.batch_id)
    assert first.status == "manual_intervention"
    assert second.status == "manual_intervention"
    assert len(attempts) == 1
    assert attempts[0]["status"] == "result_unknown"
    assert _release_rows(first.batch_id) == []


def test_unknown_order_status_is_fail_closed_to_result_unknown() -> None:
    assert _attempt_status_from_order_status("mystery_status") == "result_unknown"


def test_reconciling_instruction_completes_without_creating_new_attempt(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")

    instruction_id = _make_instruction("phase2-reconcile-complete")
    first = execute_instruction(instruction_id)
    with connection() as db:
        claim_count = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM execution_resource_claims
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
        reservation_count = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM execution_balance_reservations
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
    assert int(claim_count["count"]) > 0
    assert int(reservation_count["count"]) > 0
    second = execute_instruction(instruction_id)

    attempts = _attempt_rows(first.batch_id)
    assert first.status == "hedged"
    assert second.status == "completed"
    assert len(attempts) == 1, attempts
    assert _instruction_row(instruction_id)["status"] == "completed"
    with connection() as db:
        released_claims = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM execution_resource_claims
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
        released_reservations = db.execute(
            """
            SELECT COUNT(*) AS count
            FROM execution_balance_reservations
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
    assert int(released_claims["count"]) == 0
    assert int(released_reservations["count"]) == 0


def test_ttl_expiry_stops_new_attempts_directly(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="accepted_no_fill",
        cancel_terminal_after_queries=1,
    )

    instruction_id = _make_instruction("phase2-ttl-stop")
    first = execute_instruction(instruction_id)
    with connection() as db:
        stale = (datetime.now(UTC) - timedelta(seconds=30)).isoformat()
        db.execute(
            """
            UPDATE funding_perpetual_attempts
            SET created_at = ?, updated_at = ?
            WHERE batch_id = ?
            """,
            (stale, stale, first.batch_id),
        )
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.1", ask="100.2")
    final_batch = execute_instruction(instruction_id)

    assert final_batch.status == "manual_intervention"
    assert "TTL expired" in str(final_batch.failure_reason)


def test_max_mutations_exhaustion_stops_reposts_directly(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    for _ in range(8):
        _seed_script(
            journal_dir,
            symbol="BTCUSDT",
            behavior="accepted_no_fill",
            cancel_terminal_after_queries=1,
        )

    instruction_id = _make_instruction("phase2-max-mutations")
    batch_id = None
    result = None
    for index in range(6):
        result = execute_instruction(instruction_id)
        batch_id = result.batch_id
        _age_attempt(result.batch_id, index + 1)
        execute_instruction(instruction_id)
        _set_quote(
            journal_dir,
            symbol="BTCUSDT",
            bid=str(100 + index + 1),
            ask=str(100.1 + index + 1),
        )
        result = execute_instruction(instruction_id)
        if index < 5:
            assert result.status == "executing"
        else:
            assert result.status == "manual_intervention"
    assert result is not None
    assert batch_id is not None
    attempts = _attempt_rows(batch_id)
    assert len(attempts) == 6
    assert "maxMutations exhausted" in str(result.failure_reason)


def test_restart_recovery_resumes_without_duplicate_release(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.5",
        partial_fill_price="100.1",
    )

    instruction_id = _make_instruction("phase2-restart-recovery")
    first = execute_instruction(instruction_id)
    settings = get_settings()
    settings.database_path = str(tmp_path / "funding-phase2-orchestration.db")
    apply_platform_migrations()
    second = execute_instruction(instruction_id)

    assert first.status == "partially_executed"
    assert second.status == "partially_executed"
    assert len(_release_rows(first.batch_id)) == 1


def test_residual_quantity_is_quantized_and_total_requested_never_exceeds_maximum(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="0.9995",
        partial_fill_price="100.1",
        cancel_terminal_after_queries=1,
    )
    _seed_script(
        journal_dir,
        symbol="BTCUSDT",
        behavior="partial_fill",
        partial_fill_quantity="1.0",
        partial_fill_price="100.2",
    )

    instruction_id = _make_instruction("phase2-residual-quantized")
    first = execute_instruction(instruction_id)
    _age_attempt(first.batch_id, 1)
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100.1", ask="100.2")
    execute_instruction(instruction_id)
    execute_instruction(instruction_id)

    attempts = _attempt_rows(first.batch_id)
    assert len(attempts) == 1
    assert Decimal(str(attempts[0]["requested_quantity"])) == Decimal("1")
    with connection() as db:
        total_requested = db.execute(
            """
            SELECT COALESCE(SUM(CAST(requested_quantity AS REAL)), 0) AS total
            FROM funding_perpetual_attempts
            WHERE batch_id = ?
            """,
            (first.batch_id,),
        ).fetchone()
    assert Decimal(str(total_requested["total"])) <= Decimal("1")


def test_reconciliation_query_unavailable_keeps_instruction_reconciling(
    runtime: tuple[str, Path],
    tmp_path: Path,
    monkeypatch,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")

    instruction_id = _make_instruction("phase2-reconcile-unavailable")
    first = execute_instruction(instruction_id)

    from app.strategies import funding_orchestration as orchestration

    original_runtime_get = orchestration._runtime_get

    def blocked_runtime_get(path: str, *args, **kwargs):
        if path == "/venue/positions":
            raise HTTPException(status_code=502, detail="runtime unavailable")
        return original_runtime_get(path, *args, **kwargs)

    monkeypatch.setattr(orchestration, "_runtime_get", blocked_runtime_get)
    second = execute_instruction(instruction_id)

    assert first.status == "hedged"
    assert second.status == "hedged"
    assert _instruction_row(instruction_id)["status"] == "reconciling"
    with connection() as db:
        active_claims = db.execute(
            """
            SELECT COUNT(*) AS count FROM execution_resource_claims
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
        active_reservations = db.execute(
            """
            SELECT COUNT(*) AS count FROM execution_balance_reservations
            WHERE owner_type = 'batch' AND owner_id = ? AND status = 'active'
            """,
            (first.batch_id,),
        ).fetchone()
    assert int(active_claims["count"]) > 0
    assert int(active_reservations["count"]) > 0


def test_spot_reconciliation_reads_native_cash_after_base_coin_fee(
    runtime: tuple[str, Path],
    tmp_path: Path,
    monkeypatch,
) -> None:
    from app.strategies import funding_orchestration as orchestration

    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    instruction_id = _make_instruction("phase2-native-spot")
    first = execute_instruction(instruction_id)
    assert first.status == "hedged"
    original = orchestration._runtime_get

    def bybit_spot_shape(path, *args, **kwargs):
        if path == "/venue/balances":
            return [
                {
                    "accountId": ACCOUNT_ID,
                    "currency": "BTC",
                    "equity": "0.999",
                    "walletBalance": "0.999",
                }
            ]
        result = original(path, *args, **kwargs)
        if path == "/venue/positions":
            return [row for row in result if row["instrumentId"] != "instrument_btc_usdt"]
        if path == "/venue/fills":
            return [
                {**row, "fee": "0.001", "currency": "BTC"}
                if row["instrumentId"] == "instrument_btc_usdt"
                else row
                for row in result
            ]
        return result

    monkeypatch.setattr(orchestration, "_runtime_get", bybit_spot_shape)
    assert execute_instruction(instruction_id).status == "completed"


def test_reconciliation_position_mismatch_enters_manual_intervention(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")

    instruction_id = _make_instruction("phase2-reconcile-mismatch")
    first = execute_instruction(instruction_id)
    _set_runtime_position(
        journal_dir,
        account_id=ACCOUNT_ID,
        instrument_id="instrument_btc_usdt_perp",
        symbol="BTCUSDT",
        net_quantity="-2",
    )
    second = execute_instruction(instruction_id)

    assert first.status == "hedged"
    assert second.status == "manual_intervention"
    assert "mismatches plan" in str(second.failure_reason)


def test_hedged_batch_leaves_instruction_in_reconciling_and_legacy_route_uses_principal_user_id(
    runtime: tuple[str, Path],
    tmp_path: Path,
) -> None:
    runtime_url, _journal_dir = runtime
    _configure_live_ceo_auth(tmp_path)
    settings = get_settings()
    settings.default_trading_environment = "simulation"
    settings.runtime_base_url = runtime_url
    settings.live_trading_enabled = True
    initialize_database()
    apply_platform_migrations()
    with connection() as db:
        db.execute("UPDATE accounts SET status = 'active' WHERE id = ?", (ACCOUNT_ID,))
        db.execute(
            "UPDATE strategy_instances SET status = 'active' WHERE id = ?",
            (INSTANCE_ID,),
        )

    with TestClient(app) as client:
        principal_id = _authorize_ceo_client(client)
        response = client.post(
            FUNDING_ENDPOINT,
            json={
                "action": "OPEN_SHORT_PERP_LONG_SPOT",
                "perpetualSymbol": "BTCUSDT",
                "spotSymbol": "BTC",
                "quantity": "1",
                "idempotencyKey": "phase2-requested-by",
            },
        )

    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch["status"] == "hedged", batch
    with connection() as db:
        row = db.execute(
            "SELECT requested_by, status FROM strategy_runs WHERE idempotency_key = ?",
            ("phase2-requested-by",),
        ).fetchone()
    assert row is not None
    assert row["requested_by"] == principal_id
    assert row["status"] == "reconciling"


def test_controlled_live_funding_still_returns_423_when_readiness_is_missing(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "funding-phase2-live-gate.db")
    monkeypatch.setattr(
        "app.funding.get_funding_controlled_live_readiness", lambda **_: {"ready": False}
    )
    settings.runtime_base_url = "http://127.0.0.1:1"
    settings.live_trading_enabled = True
    settings.environment = "development"
    settings.auth_mode = "development"
    settings.default_trading_environment = "live"

    with TestClient(app) as client:
        _authorize_ceo_client(client)
        response = client.post(
            "/api/v1/trading/funding/market-command",
            json={
                "action": "OPEN_SHORT_PERP_LONG_SPOT",
                "perpetualSymbol": "BTCUSDT",
                "spotSymbol": "BTC",
                "quantity": "1",
            },
        )

    assert response.status_code == 423, response.text
    assert response.json()["detail"] == (
        "Funding controlled-live execution requires Phase 2 post-only "
        "chase and authoritative incremental release"
    )


def test_controlled_live_funding_path_uses_single_postonly_attempt_when_ready(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = get_settings()
    settings.database_path = str(tmp_path / "funding-phase2-live-ready.db")
    settings.live_trading_enabled = True
    settings.environment = "development"
    settings.auth_mode = "development"
    settings.default_trading_environment = "live"
    initialize_database()
    apply_platform_migrations()
    with connection() as db:
        db.execute(
            "UPDATE strategy_instances SET trading_mode = 'live', status = 'active' WHERE id = ?",
            (INSTANCE_ID,),
        )
        db.execute("UPDATE accounts SET status = 'active' WHERE id = ?", ("bybit-live-main",))
        db.execute(
            """
            INSERT INTO balance_snapshots (
                id, account_id, currency, equity, available_balance, source,
                data_quality_state, as_of, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "balance_bybit_live_main_live_test",
                "bybit-live-main",
                "USDT",
                "100000",
                "100000",
                "seed",
                "complete",
                datetime.now(UTC).isoformat(),
                datetime.now(UTC).isoformat(),
            ),
        )
    monkeypatch.setattr(
        "app.strategies.funding_orchestration.get_funding_controlled_live_readiness",
        lambda **_: {"ready": True},
    )
    monkeypatch.setattr(
        "app.funding.get_funding_controlled_live_readiness",
        lambda **_: {"ready": True},
    )
    monkeypatch.setattr(
        "app.trade_command_execution.enforce_order_safety",
        lambda *args, **kwargs: None,
    )
    # This test isolates the single-attempt command shape; native admission is
    # exercised end to end in test_funding_bybit_contract.
    monkeypatch.setattr("app.strategies.plan_service.validate_funding_plan_markets", lambda _: None)
    monkeypatch.setattr(
        "app.execution_batches._reservation_reference_price",
        lambda **_: Decimal("100"),
    )
    monkeypatch.setattr(
        "app.execution_batches._reservation_margin_estimate",
        lambda **_: ("USDT", Decimal("100")),
    )
    monkeypatch.setattr(
        "app.strategies.funding_orchestration._authoritative_quote",
        lambda **_: {"bid": Decimal("100"), "ask": Decimal("100.1")},
    )
    monkeypatch.setattr(
        "app.strategies.instruction_service.build_plan",
        lambda strategy_instance_id, action, parameters: build_funding_carry_plan(
            action=StrategyInstructionAction(action).value,
            parameters={
                "perpetualSymbol": "BTCUSDT",
                "perpetualQuantity": "1",
                "spotSymbol": "BTCUSDT",
                "spotQuantity": "1",
                "accountId": "bybit-live-main",
                "perpetualInstrumentId": "instrument_btc_usdt_perp",
                "spotInstrumentId": "instrument_btc_usdt",
                "perpetualQuantityStep": "0.001",
                "spotQuantityStep": "0.001",
            },
            created_at=datetime.now(UTC),
        ),
    )

    captured_payloads: list[dict[str, object]] = []

    class FakeRuntimeResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[dict[str, object]]:
            payload = captured_payloads[-1]
            return [
                {
                    "command_id": payload["command_id"],
                    "platform_order_id": payload["platform_order_id"],
                    "event_type": "order_acknowledged",
                    "external_order_id": "BYBIT-ORDER-1",
                    "occurred_at": "2026-08-23T00:00:00+00:00",
                }
            ]

    def runtime_post(url: str, *, json: dict[str, object], timeout: float, **kwargs):
        assert url.endswith("/commands/orders")
        assert timeout == settings.runtime_timeout_seconds
        captured_payloads.append(json)
        return FakeRuntimeResponse()

    monkeypatch.setattr("app.runtime_transport.post", runtime_post)

    with TestClient(app) as client:
        _authorize_ceo_client(client)
        response = client.post(
            "/api/v1/trading/funding/market-command",
            json={
                "action": "OPEN_SHORT_PERP_LONG_SPOT",
                "perpetualSymbol": "BTCUSDT",
                "spotSymbol": "BTC",
                "quantity": "1",
                "idempotencyKey": "phase2-live-single-attempt",
            },
        )

    assert response.status_code == 200, response.text
    assert captured_payloads
    assert captured_payloads[0]["execution_policy"] == "post_only_single_attempt"
    assert response.json()["status"] in {"executing", "manual_intervention"}


@pytest.mark.parametrize("policy", ["market", "fok"])
def test_funding_execution_modes_complete_and_partial_close_without_duplicate_orders(
    runtime, tmp_path, policy
):
    from app.strategies.funding_workspace import (
        get_funding_instruction_workspace,
        list_funding_position_groups,
        submit_funding_instruction,
    )

    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    instruction_id = _make_instruction("funding-new-mode", execution_policy=policy)
    first = execute_instruction(instruction_id)
    assert first.status == "hedged", first
    assert execute_instruction(instruction_id).status == "completed"
    assert execute_instruction(instruction_id).status == "completed"
    with connection() as db:
        commands = db.execute(
            "SELECT side,order_type,quantity,price FROM trade_commands ORDER BY created_at"
        ).fetchall()
    assert len(commands) == 2
    assert commands[0]["order_type"] == ("market" if policy == "market" else "limit")
    assert commands[0]["price"] == (None if policy == "market" else "99")
    assert commands[1]["order_type"] == "market"
    group = list_funding_position_groups(scope="active")[0]
    assert Decimal(group["remainingClosableQuantity"]) == 1
    # The account monitor supplies the coin-balance evidence used by close admission.
    with connection() as db:
        db.execute(
            "INSERT INTO balance_snapshots (id,account_id,currency,equity,available_balance,"
            "source,data_quality_state,as_of,created_at) VALUES (?,?, 'BTC','1','1',"
            "'fake_venue_snapshot','complete',?,?)",
            (
                "funding-close-btc",
                ACCOUNT_ID,
                datetime.now(UTC).isoformat(),
                datetime.now(UTC).isoformat(),
            ),
        )
    closed = submit_funding_instruction(
        action="close",
        idempotency_key="funding-partial-close",
        perpetual_symbol="BTCUSDT",
        spot_symbol="BTCUSDT",
        quantity=Decimal("0.25"),
        requested_by="ceo-test",
        target_open_instruction_id=instruction_id,
        execution_policy="market",
    )
    close_id = closed["instruction"]["instructionId"]
    assert closed["workspaceState"]["executionState"] == "accepted"
    assert execute_instruction(close_id).status == "hedged"
    assert execute_instruction(close_id).status == "completed"
    group = list_funding_position_groups(scope="active")[0]
    assert Decimal(group["remainingClosableQuantity"]) == Decimal("0.75")
    with connection() as db:
        intent = db.execute(
            "SELECT i.reduce_only FROM funding_perpetual_attempts a "
            "JOIN order_execution_intents i ON i.idempotency_key=a.idempotency_key "
            "WHERE a.batch_id=?",
            (closed["executionBatch"]["batchId"],),
        ).fetchone()
        count_before = db.execute("SELECT count(*) FROM trade_commands").fetchone()[0]
    assert bool(intent[0])
    assert count_before == 4
    for _ in range(3):
        get_funding_instruction_workspace(close_id)
        execute_instruction(close_id)
    with connection() as db:
        assert db.execute("SELECT count(*) FROM trade_commands").fetchone()[0] == count_before


def test_rejected_funding_admission_recovers_as_failed_without_active_position(
    tmp_path, monkeypatch
):
    from app.strategies.funding_workspace import (
        get_funding_instruction_workspace_by_idempotency,
        list_funding_position_groups,
    )

    _seed_environment(tmp_path, "http://127.0.0.1:1")
    instruction_id = _make_instruction("funding-rejected-price")

    def unavailable(**kwargs):
        raise HTTPException(409, "Reference price is unavailable for reservation of BTCUSDT")

    monkeypatch.setattr("app.execution_batches._reservation_reference_price", unavailable)
    with pytest.raises(HTTPException):
        execute_instruction(instruction_id)
    workspace = get_funding_instruction_workspace_by_idempotency("funding-rejected-price")
    assert workspace["instruction"]["status"] == "rejected"
    assert workspace["workspaceState"]["executionState"] == "failed"
    assert list_funding_position_groups(scope="active") == []
    assert list_funding_position_groups(scope="history")[0]["status"] == "failed"
    with connection() as db:
        assert db.execute("SELECT count(*) FROM trade_commands").fetchone()[0] == 0


@pytest.mark.parametrize(
    "mode,account_id", [("simulation", ACCOUNT_ID), ("live", "bybit-live-main")]
)
def test_funding_context_and_plan_choose_the_same_authoritative_account(
    tmp_path, monkeypatch, mode, account_id
):
    from app.strategies.funding_workspace import _funding_account_binding
    from app.strategies.instruction_service import get_instruction

    _seed_environment(tmp_path, "http://127.0.0.1:1")
    monkeypatch.setattr(
        "app.strategies.plan_service._funding_live_specification",
        lambda account, spec, kind: dict(spec),
    )
    with connection() as db:
        db.execute("UPDATE strategy_instances SET trading_mode=? WHERE id=?", (mode, INSTANCE_ID))
        db.execute("UPDATE accounts SET status='active' WHERE id=?", (account_id,))
    binding = _funding_account_binding()
    instruction_id = _make_instruction(
        "funding-binding-consistency",
        quantity="0.999" if mode == "live" else "1",
        spot_quantity="1",
    )
    plan = get_instruction(instruction_id)["executionPlan"]
    assert binding["account_id"] == account_id
    assert {leg["accountId"] for leg in plan["legs"]} == {account_id}


def test_live_funding_plan_freezes_native_spot_precision_and_rejects_wrong_market(
    tmp_path, monkeypatch
):
    from app.strategies.instruction_service import get_instruction

    _seed_environment(tmp_path, "http://127.0.0.1:1")
    with connection() as db:
        db.execute("UPDATE strategy_instances SET trading_mode='live' WHERE id=?", (INSTANCE_ID,))
        db.execute("UPDATE accounts SET status='active' WHERE id='bybit-live-main'")
    invalid = False
    calls = []

    def native_spec(url, *, params, **kwargs):
        calls.append(params)
        spot = params["instrumentType"] == "crypto_spot"
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "accountId": params["accountId"],
                "symbol": "BTCUSDT",
                "instrumentType": params["instrumentType"],
                "category": "wrong" if invalid else params["category"],
                "dataQualityState": "complete",
                "status": "Trading",
                "quantityStep": "0.000001" if spot else "0.001",
                "minQuantity": "0.000001" if spot else "0.001",
                "priceTick": "0.1",
                "contractMultiplier": "1",
                "accessChecks": {
                    "readOnly": False,
                    "ipBound": True,
                    "orderPermission": True,
                    "positionPermission": True,
                },
            },
        )

    monkeypatch.setattr("app.runtime_transport.get", native_spec)
    # The perpetual target is authoritative.  The spot leg must include the
    # 0.1% base-asset fee, so 0.002 perpetual requires 0.002002 gross spot.
    instruction_id = _make_instruction(
        "funding-live-native-rules",
        quantity="0.002",
        spot_quantity="0.002002",
        execution_policy="fok",
    )
    plan = get_instruction(instruction_id)["executionPlan"]
    assert plan["legs"][0]["priceTick"] == "0.1"
    assert plan["legs"][1]["quantityStep"] == "0.000001"
    assert {call["accountId"] for call in calls} == {"bybit-live-main"}
    invalid = True
    with pytest.raises(HTTPException, match="交易所交易规则未获确认"):
        _make_instruction("funding-bad-native-rules", execution_policy="market")
    with connection() as db:
        assert db.execute("SELECT count(*) FROM trade_commands").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM strategy_runs").fetchone()[0] == 1


def test_fok_partial_fill_never_releases_spot_or_replays_the_order(runtime, tmp_path):
    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(
        journal_dir, symbol="BTCUSDT", behavior="partial_fill", partial_fill_quantity="0.4"
    )
    instruction_id = _make_instruction("funding-fok-partial", execution_policy="fok")
    result = execute_instruction(instruction_id)
    assert result.status == "manual_intervention"
    assert _release_rows(result.batch_id) == []
    for _ in range(2):
        execute_instruction(instruction_id)
    assert len(_attempt_rows(result.batch_id)) == 1
    with connection() as db:
        assert db.execute("SELECT count(*) FROM trade_commands").fetchone()[0] == 1


def test_fok_terminal_zero_fill_releases_reservations_without_resubmission(runtime, tmp_path):
    from app.strategies.funding_orchestration import _active_attempt, _request_cancel
    from app.strategies.funding_workspace import list_funding_position_groups

    runtime_url, journal_dir = runtime
    _seed_environment(tmp_path, runtime_url)
    _set_quote(journal_dir, symbol="BTCUSDT", bid="100", ask="100.1")
    _seed_script(journal_dir, symbol="BTCUSDT", behavior="accepted_no_fill")
    instruction_id = _make_instruction("funding-fok-zero", execution_policy="fok")
    first = execute_instruction(instruction_id)
    # The fake venue exposes a deterministic cancel; the adapter test verifies native FOK.
    _request_cancel(_active_attempt(first.batch_id))
    final = execute_instruction(instruction_id)
    assert final.status == "failed", final
    assert list_funding_position_groups(scope="active") == []
    assert list_funding_position_groups(scope="history")[0]["status"] == "failed"
    execute_instruction(instruction_id)
    with connection() as db:
        assert db.execute("SELECT count(*) FROM trade_commands").fetchone()[0] == 1
        assert (
            db.execute(
                "SELECT count(*) FROM execution_resource_claims WHERE status='active'"
            ).fetchone()[0]
            == 0
        )
        assert (
            db.execute(
                "SELECT count(*) FROM execution_balance_reservations WHERE status='active'"
            ).fetchone()[0]
            == 0
        )
