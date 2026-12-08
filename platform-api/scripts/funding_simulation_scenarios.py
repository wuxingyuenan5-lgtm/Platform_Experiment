"""Exercise every funding execution mode against an isolated fake venue.

Nothing here touches the production database, the live venue or the running
platform. The venue is the runtime's own fake gateway in a temporary journal,
and the platform database is a throwaway file, so a scenario can be observed
without risking a real order.

Each scenario submits through the real HTTP route, ticks the same state machine
the background runner uses, and then prints what the execution-record detail
endpoint reports. That is the evidence a reviewer needs to tell "the strategy
followed the contract" apart from "the strategy happened to fill".
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = REPO_ROOT / "execution-runtime"
RUNTIME_PYTHON = RUNTIME_DIR / ".venv" / "Scripts" / "python.exe"
if not RUNTIME_PYTHON.exists():  # pragma: no cover - developer machine fallback
    RUNTIME_PYTHON = Path(sys.executable)

INSTANCE_ID = "strategy_funding_arbitrage_instance_default"
ACCOUNT_ID = "account_sim_usdt"
SYMBOL = "BTCUSDT"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def start_runtime(journal_dir: Path) -> tuple[subprocess.Popen, str]:
    port = free_port()
    env = dict(os.environ)
    env["VG_RUNTIME_GATEWAY_NAME"] = "fake"
    env["VG_RUNTIME_JOURNAL_PATH"] = str(journal_dir / "runtime_journal.db")
    env["VG_RUNTIME_LIVE_WRITE_ENABLED"] = "false"
    env["VG_RUNTIME_RESEARCH_CAPTURE_ENABLED"] = "false"
    log = journal_dir / "runtime.log"
    handle = log.open("ab")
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
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    return proc, f"http://127.0.0.1:{port}"


def wait_runtime(proc: subprocess.Popen, base_url: str, timeout: float = 90.0) -> bool:
    import httpx

    deadline = time.monotonic() + timeout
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


def journal(journal_dir: Path) -> str:
    return str(journal_dir / "runtime_journal.db")


def set_quote(journal_dir: Path, *, bid: str, ask: str, last: str = "100") -> None:
    import sqlite3

    with sqlite3.connect(journal(journal_dir)) as db:
        db.execute(
            """
            INSERT INTO fake_venue_quotes (symbol, bid, ask, last, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(symbol) DO UPDATE SET
                bid = excluded.bid, ask = excluded.ask,
                last = excluded.last, updated_at = excluded.updated_at
            """,
            (SYMBOL, bid, ask, last, datetime.now(UTC).isoformat()),
        )


def script_order(
    journal_dir: Path,
    *,
    behavior: str,
    partial_quantity: str | None = None,
    partial_price: str | None = None,
) -> None:
    """Queue the next venue behaviour for the perpetual leg."""
    import sqlite3

    with sqlite3.connect(journal(journal_dir)) as db:
        db.execute(
            """
            INSERT INTO fake_venue_order_scripts (
                symbol, behavior, partial_fill_quantity, partial_fill_price,
                cancel_terminal_after_queries, created_at, consumed_at
            ) VALUES (?, ?, ?, ?, 0, ?, NULL)
            """,
            (SYMBOL, behavior, partial_quantity, partial_price, datetime.now(UTC).isoformat()),
        )


def tick(
    journal_dir: Path,
    instruction_id: str,
    *,
    budget_seconds: float,
    quote_step: str | None = None,
) -> None:
    """Advance the persisted state machine the way the background runner does."""
    from app.strategies.instruction_service import execute_instruction

    started = time.monotonic()
    deadline = started + budget_seconds
    moved = False
    while time.monotonic() < deadline:
        try:
            execute_instruction(instruction_id)
        except Exception as exc:  # a paused instruction is a result, not a crash
            print(f"      tick paused: {type(exc).__name__}: {exc}")
            return
        if quote_step and not moved and time.monotonic() - started > 3:
            set_quote(journal_dir, bid="99", ask=quote_step)
            moved = True
        time.sleep(0.4)


def terminal(instruction_id: str) -> bool:
    from app.database import connection

    with connection() as db:
        row = db.execute(
            "SELECT status FROM strategy_runs WHERE id = ?", (instruction_id,)
        ).fetchone()
    return row is not None and str(row[0]) in {
        "completed",
        "failed",
        "manual_intervention",
        "cancelled",
    }


def settle_batch(batch_id: str, reason: str) -> None:
    """Close an unanswered venue order so the next scenario starts from a clean book.

    A real venue eventually reports the order canceled; the fake one leaves it
    open, and an open order legitimately blocks the next instruction on the same
    account and symbol. This only rewrites the fake-run state, never a plan.
    """
    from app.database import connection

    at = datetime.now(UTC).isoformat()
    with connection() as db:
        db.execute(
            "UPDATE funding_perpetual_attempts SET status='canceled',"
            " cancel_requested_at=COALESCE(cancel_requested_at,?), cancel_terminal_at=?"
            " WHERE batch_id=? AND status IN ('declared','acknowledged','partially_filled')",
            (at, at, batch_id),
        )
        db.execute(
            "UPDATE execution_batch_legs SET status='canceled', updated_at=?"
            " WHERE batch_id=? AND status IN"
            " ('submitting','accepted','processing','acknowledged','result_unknown')",
            (at, batch_id),
        )
        db.execute(
            "UPDATE execution_batches SET status='failed', failure_reason=?, updated_at=?"
            " WHERE id=?",
            (reason, at, batch_id),
        )
        db.execute(
            "UPDATE execution_resource_claims SET status='released', updated_at=?"
            " WHERE status='active' AND account_id=?",
            (at, ACCOUNT_ID),
        )
    print(f"  (settled {batch_id[:8]}: {reason})")


def settle_active_batches(label: str) -> None:
    """Force-finish any batch the fake venue left open before the next scenario."""
    from app.database import connection

    with connection() as db:
        rows = db.execute(
            "SELECT id,status FROM execution_batches WHERE status NOT IN ('completed','failed')"
        ).fetchall()
    for row in rows:
        settle_batch(str(row[0]), f"reset before {label}")


def credit_balance(currency: str, amount: str) -> None:
    """Give the simulated account a settled balance for one asset.

    The fake venue reports fills but does not re-price the account's balances,
    so a Spot *sell* would be refused for lack of BTC evidence. Recording the
    balance the fill would have produced is environment setup, not a shortcut
    around the trading path: the order itself still goes through the same
    reservation, claim and release checks.
    """

    from app.database import connection

    stamp = datetime.now(UTC).isoformat()
    with connection() as db:
        db.execute(
            "INSERT INTO balance_snapshots (id, account_id, currency, equity,"
            " available_balance, source, data_quality_state, as_of, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"sim-balance-{currency}-{int(time.time() * 1000)}",
                ACCOUNT_ID,
                currency,
                amount,
                amount,
                "scenario_setup",
                "complete",
                stamp,
                stamp,
            ),
        )


def dump_batch(batch_id: str) -> None:
    """Fallback evidence when the record projection has not been written yet."""
    from app.database import connection

    with connection() as db:
        batch = db.execute("SELECT * FROM execution_batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is not None:
            print(
                "  batch         : status={} reason={}".format(
                    batch["status"], batch["failure_reason"]
                )
            )
        for attempt in db.execute(
            "SELECT attempt_number,status,limit_price,requested_quantity,quote_bid,quote_ask,"
            "failure_reason FROM funding_perpetual_attempts WHERE batch_id=? ORDER BY attempt_number",
            (batch_id,),
        ):
            print("     attempt #{} {}".format(attempt["attempt_number"], dict(attempt)))
        for release in db.execute(
            "SELECT cumulative_perpetual_fill,release_quantity,cumulative_spot_quantity,status,"
            "failure_reason FROM funding_spot_release_commands WHERE batch_id=?",
            (batch_id,),
        ):
            print("     release {}".format(dict(release)))
        records = db.execute(
            "SELECT id,status FROM execution_records WHERE batch_id = ?", (batch_id,)
        ).fetchall()
        print("  records       : {}".format([tuple(row) for row in records]))
    print()


def _checks(body: dict) -> dict:
    return {
        check["key"]: check
        for check in ((body.get("compliance") or {}).get("checks") or [])
    }


def _release_total(body: dict) -> Decimal:
    return sum(
        (Decimal(str(item.get("releaseQuantity") or "0")) for item in body.get("spotReleases") or []),
        Decimal("0"),
    )


def _plan_spot_cap(body: dict) -> Decimal:
    for leg in body.get("planLegs") or []:
        if leg.get("role") == "spot_leg":
            return Decimal(str(leg.get("maximumQuantity") or "0"))
    return Decimal("0")


def _attempt_fill(body: dict) -> Decimal:
    return sum(
        (Decimal(str(item.get("filledQuantity") or "0")) for item in body.get("attempts") or []),
        Decimal("0"),
    )


def assertions_for(scenario: str, body: dict) -> list[tuple[str, bool, str]]:
    """What each scenario must prove, expressed as pass/fail rows.

    These are contract assertions, not "did it make money": a scenario defines
    the behaviour the strategy promised, and the record has to show it.
    """

    record = body.get("record") or {}
    status = str(record.get("status") or "-")
    attempts = body.get("attempts") or []
    releases = body.get("spotReleases") or []
    checks = _checks(body)
    summary = (body.get("compliance") or {}).get("summary") or {}
    filled = _attempt_fill(body)
    released = _release_total(body)
    no_fail = (summary.get("failed") or 0) == 0

    spot_cap = _plan_spot_cap(body)
    if scenario == "S1":
        return [
            ("批次进入 completed", status == "completed", status),
            ("永续成交 = 0.001", filled == Decimal("0.001"), str(filled)),
            ("现货释放 = 计划现货量", released == spot_cap and spot_cap > 0, f"{released} / {spot_cap}"),
            ("合规无 fail", no_fail, json.dumps(summary, ensure_ascii=False)),
        ]
    if scenario == "S2":
        return [
            ("FOK 恰好一次委托", len(attempts) == 1, str(len(attempts))),
            ("FOK 成交 = 0.001", filled == Decimal("0.001"), str(filled)),
            (
                "fok_full_fill 通过",
                checks.get("fok_full_fill", {}).get("status") == "pass",
                checks.get("fok_full_fill", {}).get("status"),
            ),
            (
                "现货释放 1 条且等于计划量",
                len(releases) == 1 and released == spot_cap and spot_cap > 0,
                f"{len(releases)} 条 / {released} / {spot_cap}",
            ),
            ("合规无 fail", no_fail, json.dumps(summary, ensure_ascii=False)),
        ]
    if scenario == "S3":
        return [
            ("零成交", filled == 0, str(filled)),
            ("未释放现货", not releases and released == 0, f"{len(releases)} 条 / {released}"),
            (
                "fok_full_fill 判为合规零成交",
                checks.get("fok_full_fill", {}).get("status") == "pass",
                checks.get("fok_full_fill", {}).get("status"),
            ),
            ("合规无 fail", no_fail, json.dumps(summary, ensure_ascii=False)),
        ]
    if scenario == "S4":
        return [
            ("至少改单一次", len(attempts) >= 2, str(len(attempts))),
            (
                "chase_ttl 通过",
                checks.get("chase_ttl", {}).get("status") == "pass",
                checks.get("chase_ttl", {}).get("status"),
            ),
            ("合规无 fail", no_fail, json.dumps(summary, ensure_ascii=False)),
        ]
    if scenario == "S5":
        trip = (body.get("accounting") or {})
        return [
            ("部分成交 0.0005", filled == Decimal("0.0005"), str(filled)),
            ("现货按已成交增量释放", released > 0, str(released)),
            (
                "release_covers_fill 通过",
                checks.get("release_covers_fill", {}).get("status") == "pass",
                checks.get("release_covers_fill", {}).get("status"),
            ),
            ("合规无 fail", no_fail, json.dumps(summary, ensure_ascii=False)),
            (
                "永续记账本已生成",
                bool(trip.get("perpetual")),
                "ok" if trip.get("perpetual") else "缺失",
            ),
        ]
    if scenario == "S6":
        trip = (body.get("accounting") or {}).get("roundTrip") or {}
        result = trip.get("result") or {}
        basis = trip.get("basis") or {}
        return [
            ("开平闭环已关联", bool(trip), trip.get("openBatchId", "缺失")),
            ("记账行 4 条", len(trip.get("ledger") or []) == 4, str(len(trip.get("ledger") or []))),
            ("开仓基差有值", basis.get("open") is not None, str(basis.get("open"))),
            ("平仓基差有值", basis.get("close") is not None, str(basis.get("close"))),
            ("收敛值有值", basis.get("convergence") is not None, str(basis.get("convergence"))),
            (
                "已实现盈亏有值",
                result.get("realized") is not None,
                str(result.get("realized")),
            ),
            (
                "盈亏口径已标注",
                result.get("pnlBasis") in {"complete", "excludes_funding"},
                str(result.get("pnlBasis")),
            ),
        ]
    return []


def report(label: str, response: dict) -> None:
    record = response.get("record") or {}
    batch = response.get("batch") or {}
    plan_legs = response.get("planLegs") or []
    attempts = response.get("attempts") or []
    releases = response.get("spotReleases") or []
    compliance = response.get("compliance") or {}
    orders = response.get("orders") or []
    accounting = response.get("accounting") or {}

    print(f"  status        : {record.get('status')} / batch {batch.get('status')}")
    if batch.get("failureReason"):
        print(f"  failureReason : {batch['failureReason']}")
    for leg in plan_legs:
        print(
            "  plan leg      :"
            f" {leg.get('role')} {leg.get('side')} {leg.get('executionPolicy')}"
            f" qty={leg.get('maximumQuantity')} limit={leg.get('limitPrice')}"
            f" ttl={leg.get('ttlSeconds')}s maxMutations={leg.get('maxMutations')}"
        )
    plan = ((response.get("instruction") or {}).get("executionPlan") or {})
    for raw in plan.get("legs") or []:
        if raw.get("role") == "spot_leg":
            print(
                "  spot plan     : release_cap={} release_ratio={} step={}".format(
                    raw.get("release_cap"), raw.get("release_ratio"), raw.get("quantity_step")
                )
            )
    print(f"  attempts      : {len(attempts)}")
    for attempt in attempts:
        print(
            "     #{} {} {} qty={} filled={} avg={} quote={}/{}".format(
                attempt.get("attemptNumber"),
                attempt.get("status"),
                attempt.get("limitPrice"),
                attempt.get("requestedQuantity"),
                attempt.get("filledQuantity"),
                attempt.get("averagePrice"),
                attempt.get("quoteBid"),
                attempt.get("quoteAsk"),
            )
        )
    print(f"  spot releases : {len(releases)}")
    for release in releases:
        print(
            "     cumulativePerp={} release={} spotCum={} status={}".format(
                release.get("cumulativePerpetualFill"),
                release.get("releaseQuantity"),
                release.get("cumulativeSpotQuantity"),
                release.get("status"),
            )
        )
    print(f"  orders        : {len(orders)}")
    for order in orders:
        print(
            "     {} {} {} {} qty={} filled={} avg={}".format(
                order.get("symbol"),
                order.get("side"),
                order.get("order_type"),
                order.get("status"),
                order.get("quantity"),
                order.get("filled_quantity"),
                order.get("average_price"),
            )
        )
    if compliance.get("applicable"):
        print(f"  compliance    : {compliance.get('summary')}")
        for check in compliance.get("checks") or []:
            if check.get("status") != "pass":
                print(
                    "     {} {} -> {}".format(
                        check.get("status"), check.get("label"), check.get("actual")
                    )
                )
    if accounting:
        for role in ("perpetual", "spot"):
            leg = accounting.get(role)
            if not leg:
                continue
            print(
                "  book {:<9}: {} {} @ {} gross={} fee={} {} net={} cash={}".format(
                    role,
                    leg.get("side"),
                    leg.get("symbol"),
                    leg.get("averagePrice"),
                    leg.get("grossQuantity"),
                    leg.get("quoteFee"),
                    leg.get("settlementCurrency"),
                    leg.get("netQuantity"),
                    leg.get("cashFlow"),
                )
            )
        print("  funding       : {} / {}".format(
            accounting.get("funding", {}).get("amount"),
            accounting.get("funding", {}).get("source"),
        ))
        trip = accounting.get("roundTrip")
        if trip:
            print(
                "  round trip    : basis {} -> {} (收敛 {}) = {} {}".format(
                    trip["basis"]["open"],
                    trip["basis"]["close"],
                    trip["basis"]["convergence"],
                    trip["basis"]["convergenceNotional"],
                    accounting.get("settlementCurrency"),
                )
            )
            print(
                "  result        : spot={} perp={} fee={} dust={} funding={} => {}".format(
                    trip["result"]["spotLeg"],
                    trip["result"]["perpetualLeg"],
                    trip["result"]["tradingFees"],
                    trip["result"]["dustValue"],
                    trip["result"]["funding"],
                    trip["result"]["realized"],
                )
            )
            print("  pnl basis     : {} / missing {}".format(
                trip["result"]["pnlBasis"], trip["missing"]
            ))
            print("  ledger        : {} 行".format(len(trip["ledger"])))
    print()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true", help="keep the temporary database")
    parser.add_argument(
        "--regress",
        action="store_true",
        help="assert the contract for every scenario and exit non-zero on a failure",
    )
    args = parser.parse_args()

    outcomes: list[dict] = []
    tmp_root = Path(tempfile.mkdtemp(prefix="funding-sim-"))
    journal_dir = tmp_root / "runtime-journal"
    journal_dir.mkdir()

    os.environ["VG_DATABASE_PATH"] = str(tmp_root / "platform.db")
    os.environ["VG_DEFAULT_TRADING_ENVIRONMENT"] = "simulation"
    os.environ["VG_LIVE_TRADING_ENABLED"] = "true"
    os.environ["VG_AUTH_MODE"] = "development"
    os.environ["VG_STRATEGY_RESEARCH_ENABLED"] = "false"
    os.environ["VG_STRATEGY_RESEARCH_WORKER_ENABLED"] = "false"
    os.environ["VG_STRATEGY_RESEARCH_PROJECTION_ENABLED"] = "false"

    proc, base_url = start_runtime(journal_dir)
    try:
        if not wait_runtime(proc, base_url):
            print(f"runtime did not start; log={journal_dir / 'runtime.log'}")
            return 1

        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.auth import AuthenticationMiddleware
        from app.config import get_settings
        from app.database import connection, initialize_database
        from app.schema_migrations import apply_platform_migrations
        from app.trading_routes import create_trading_router
        from app.user_service import create_initial_ceo, issue_browser_session

        settings = get_settings()
        settings.default_trading_environment = "simulation"
        settings.runtime_base_url = base_url
        settings.live_trading_enabled = True
        settings.environment = "development"
        settings.auth_mode = "development"
        initialize_database()
        apply_platform_migrations()
        with connection() as db:
            db.execute("UPDATE accounts SET status = 'active' WHERE id = ?", (ACCOUNT_ID,))
            # Match the real venue's Spot step (1e-6). The seeded simulation
            # spec is 0.001, which would make every sub-step fill unhedgeable
            # and hide the exact gap S5 exists to catch.
            db.execute(
                "UPDATE contract_specifications SET quantity_step = '0.000001',"
                " min_order_quantity = '0.000001'"
                " WHERE instrument_id = 'instrument_btc_usdt'"
            )
            db.execute(
                "UPDATE strategy_instances SET status='active', trading_mode='simulation'"
                " WHERE id = ?",
                (INSTANCE_ID,),
            )

        # Only the trading surface: the full application lifespan would start
        # research, equity and macro workers that this scenario does not need
        # and that depend on the operator's production data directories.
        app = FastAPI()
        app.add_middleware(AuthenticationMiddleware)
        app.include_router(create_trading_router("/api/v1"))
        client = TestClient(app)
        if True:
            user = create_initial_ceo(
                username="funding-sim", password="isolated funding simulation 123!"
            )
            issued = issue_browser_session(
                user_id=user.id,
                ip_address="127.0.0.1",
                user_agent="scenario-runner",
                now=datetime.now(UTC),
            )
            client.cookies.set(settings.session_cookie_name, issued.session_token)
            client.headers.update(
                {"Origin": settings.allowed_cors_origins[0], "X-CSRF-Token": issued.csrf_token}
            )
            set_quote(journal_dir, bid="99", ask="101")

            def submit(payload: dict) -> dict:
                response = client.post("/api/v1/trading/funding/instructions", json=payload)
                if response.status_code >= 400:
                    raise RuntimeError(f"{response.status_code} {response.text[:400]}")
                return response.json()

            def detail(record_or_batch_id: str) -> dict:
                response = client.get(f"/api/v1/trading/execution-records/{record_or_batch_id}")
                if response.status_code == 404:
                    return {}
                response.raise_for_status()
                return response.json()

            def regress(scenario: str, body: dict) -> None:
                rows = assertions_for(scenario, body)
                if not rows:
                    return
                passed = all(row[1] for row in rows)
                outcomes.append({"scenario": scenario, "ok": passed, "rows": rows})
                if args.regress:
                    for check in (body.get("compliance") or {}).get("checks") or []:
                        print(
                            "       · {} = {} (expected {}, actual {})".format(
                                check.get("key"),
                                check.get("status"),
                                check.get("expected"),
                                check.get("actual"),
                            )
                        )
                    for name, ok, detail_text in rows:
                        print(
                            "     [{}] {}  ({})".format(
                                "PASS" if ok else "FAIL", name, detail_text
                            )
                        )

            def run(label: str, payload: dict, *, budget: float, quote_step: str | None = None):
                print(f"== {label}")
                settle_active_batches(label)
                try:
                    body = submit(payload)
                except RuntimeError as exc:
                    print(f"  submit refused: {exc}\n")
                    return None
                instruction = body.get("instruction") or {}
                instruction_id = (
                    instruction.get("instructionId")
                    or instruction.get("id")
                    or body.get("instructionId")
                )
                if not instruction_id:
                    print(f"  submit returned no instruction id: {json.dumps(body)[:400]}\n")
                    return None
                batch = body.get("executionBatch") or {}
                batch_id = batch.get("id") or batch.get("batchId")
                tick(journal_dir, instruction_id, budget_seconds=budget, quote_step=quote_step)
                if not batch_id:
                    print(f"  no batch id; executionBatch keys={list(batch)}\n")
                    return {"body": {}, "instructionId": instruction_id, "batchId": None}
                try:
                    from app.execution_records import sync_pending_records

                    sync_pending_records()
                except Exception as exc:
                    print(f"  record projection failed: {type(exc).__name__}: {exc}")
                found = detail(batch_id)
                if not found:
                    dump_batch(batch_id)
                return {
                    "body": found,
                    "instructionId": instruction_id,
                    "batchId": batch_id,
                }

            # S1 market open: both legs must fill in one attempt.
            script_order(journal_dir, behavior="filled")
            s1 = run(
                "S1 市价开仓（永续市价 + 现货市价）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-market-open",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "market",
                },
                budget=12,
            )
            if s1:
                report("S1", s1["body"])
                regress("S1", s1["body"])

            # S2 FOK that the venue can fill: exactly one attempt.
            script_order(journal_dir, behavior="filled")
            s2 = run(
                "S2 限价 FOK 全成交（限价贴在可成交侧）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-fok-fill",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "fok",
                    "perpetualLimitPrice": "99",
                },
                budget=12,
            )
            if s2:
                report("S2", s2["body"])
                regress("S2", s2["body"])

            # S3 FOK the venue accepts but never fills: no spot leg may be sent.
            script_order(journal_dir, behavior="accepted_no_fill")
            s3 = run(
                "S3 限价 FOK 零成交（交易所接受但不成交）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-fok-nofill",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "fok",
                    "perpetualLimitPrice": "99",
                },
                budget=25,
            )
            if s3:
                report("S3", s3["body"])
                regress("S3", s3["body"])


            # S4 chase: the book moves, so the orchestrator must re-quote at least
            # once, then give up when the TTL expires.
            script_order(journal_dir, behavior="accepted_no_fill")
            script_order(journal_dir, behavior="accepted_no_fill")
            s4 = run(
                "S4 挂单追价（盘口移动 + 15 秒 TTL 收摊）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-chase-ttl",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "post_only_chase",
                },
                budget=34,
                quote_step="102",
            )
            if s4:
                report("S4", s4["body"])
                regress("S4", s4["body"])

            # S5 partial fill: the spot release must track the verified increment.
            script_order(
                journal_dir,
                behavior="partial_fill",
                partial_quantity="0.0005",
                partial_price="99",
            )
            s5 = run(
                "S5 追价部分成交（现货只放已核实的增量）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-chase-partial",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "post_only_chase",
                },
                budget=28,
            )
            if s5:
                report("S5", s5["body"])
                regress("S5", s5["body"])

            # S6 round trip: open, move the book, close. This is the only
            # scenario that proves the basis comparison and the realised result,
            # because both need an open and its close in the same database.
            set_quote(journal_dir, bid="99", ask="101")
            script_order(journal_dir, behavior="filled")
            s6_open = run(
                "S6a 开仓（为平仓对照准备持仓）",
                {
                    "action": "open",
                    "idempotencyKey": "sim-roundtrip-open",
                    "perpetualSymbol": SYMBOL,
                    "spotSymbol": SYMBOL,
                    "quantity": "0.001",
                    "executionPolicy": "market",
                },
                budget=12,
            )
            if s6_open:
                report("S6a", s6_open["body"])
            if s6_open and s6_open["instructionId"]:
                # The filled Spot buy left BTC in the account; the fake venue
                # does not restate balances, so record it before selling.
                credit_balance("BTC", "0.01")
                set_quote(journal_dir, bid="103", ask="105")
                script_order(journal_dir, behavior="filled")
                s6 = run(
                    "S6b 平仓（价差收敛与已实现盈亏）",
                    {
                        "action": "close",
                        "idempotencyKey": "sim-roundtrip-close",
                        "perpetualSymbol": SYMBOL,
                        "spotSymbol": SYMBOL,
                        "quantity": "0.001",
                        "executionPolicy": "market",
                        "targetOpenInstructionId": s6_open["instructionId"],
                    },
                    budget=16,
                )
                if s6:
                    report("S6", s6["body"])
                    regress("S6", s6["body"])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        if not args.keep:
            print(f"temporary workspace: {tmp_root}")

    if args.regress:
        return _print_verdict(outcomes)
    return 0


def _print_verdict(outcomes: list[dict]) -> int:
    """One screen that says whether the strategy still honours its contract."""

    print("== 回归结论")
    if not outcomes:
        print("  没有可评估的场景")
        return 2
    failed = 0
    for outcome in outcomes:
        bad = [row for row in outcome["rows"] if not row[1]]
        mark = "PASS" if outcome["ok"] else "FAIL"
        print(f"  [{mark}] {outcome['scenario']}  {len(outcome['rows']) - len(bad)}/{len(outcome['rows'])}")
        for name, _ok, detail_text in bad:
            print(f"          - {name} ({detail_text})")
        failed += 0 if outcome["ok"] else 1
    print(f"  合计 {len(outcomes)} 个场景，失败 {failed} 个")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
