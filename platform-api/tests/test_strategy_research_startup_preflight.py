"""Isolated startup preflight checks; never launches the managed services."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.schema_migrations import PLATFORM_MIGRATIONS
from app.user_product_migrations import USER_PRODUCT_MIGRATIONS

ROOT = Path(__file__).resolve().parents[2]
OPS = ROOT / "platform-api" / "scripts" / "strategy_research_ops.py"
START = ROOT / "scripts" / "start-strategy-research.ps1"
ALL_MIGRATIONS = tuple(
    sorted((*PLATFORM_MIGRATIONS, *USER_PRODUCT_MIGRATIONS), key=lambda item: item.version)
)


def make_ledger(path: Path, *, omit_latest: bool = False, mismatch: int | None = None) -> None:
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
            "checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        migrations = ALL_MIGRATIONS[:-1] if omit_latest else ALL_MIGRATIONS
        for migration in migrations:
            checksum = "wrong" if migration.version == mismatch else migration.checksum
            db.execute(
                "INSERT INTO schema_migrations VALUES (?, ?, ?, '2026-11-27T00:00:00Z')",
                (migration.version, migration.name, checksum),
            )
        db.commit()
    finally:
        db.close()


def run_check(tmp_path: Path, db_path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(
        {
            "VG_DATABASE_PATH": str(db_path),
            "VG_STRATEGY_RESEARCH_PATH": str(tmp_path / "archive"),
            "VG_LIVE_TRADING_ENABLED": "false",
        }
    )
    return subprocess.run(
        [sys.executable, str(OPS), "check"],
        cwd=ROOT / "platform-api",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_verify_business_requires_an_intact_offline_snapshot(tmp_path: Path) -> None:
    command = [sys.executable, str(OPS), "verify-business", "--destination", str(tmp_path)]

    def verify():
        return subprocess.run(command, capture_output=True, text=True, check=False)

    snapshot = tmp_path / "business-platform.db"
    assert verify().returncode != 0 and not snapshot.exists()
    make_ledger(snapshot, omit_latest=True)
    original = snapshot.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    checksum = snapshot.with_suffix(".db.sha256")
    checksum.write_text(f"{digest}  {snapshot.name}\n", encoding="ascii")
    result = verify()
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "verified" and payload["migrationPending"] is True
    assert snapshot.read_bytes() == original
    assert set(tmp_path.iterdir()) == {snapshot, checksum}
    snapshot.write_bytes(original + b"changed")
    assert "checksum" in verify().stderr
    snapshot.with_suffix(".db-wal").touch()
    assert "standalone" in verify().stderr


def test_check_reports_pending_only_for_missing_declared_migration(tmp_path: Path) -> None:
    db_path = tmp_path / "platform.db"
    make_ledger(db_path, omit_latest=True)

    result = run_check(tmp_path, db_path)

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["migrationPending"] is True
    assert payload["pending"] == [ALL_MIGRATIONS[-1].version]


def test_check_ignores_historical_unknown_row_below_declared_max(tmp_path: Path) -> None:
    db_path = tmp_path / "platform.db"
    make_ledger(db_path)
    db = sqlite3.connect(db_path)
    try:
        # Version 19 is a retired historical slot in stores created by older releases.
        db.execute(
            "INSERT INTO schema_migrations VALUES (19, ?, ?, ?)",
            ("retired-history", "legacy", "2026-01-01"),
        )
        db.commit()
    finally:
        db.close()

    result = run_check(tmp_path, db_path)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["migrationPending"] is False


@pytest.mark.parametrize("kind", ["ahead", "mismatch"])
def test_check_rejects_invalid_current_ledger(tmp_path: Path, kind: str) -> None:
    db_path = tmp_path / "platform.db"
    make_ledger(db_path, mismatch=ALL_MIGRATIONS[-1].version if kind == "mismatch" else None)
    if kind == "ahead":
        db = sqlite3.connect(db_path)
        try:
            db.execute(
                "INSERT INTO schema_migrations VALUES (?, 'future', 'future', '2026-11-27')",
                (ALL_MIGRATIONS[-1].version + 1,),
            )
            db.commit()
        finally:
            db.close()

    result = run_check(tmp_path, db_path)

    assert result.returncode != 0
    assert "migration" in (result.stderr + result.stdout).lower()


def test_backup_business_seals_distinct_business_database(tmp_path: Path) -> None:
    business = tmp_path / "business.db"
    research = tmp_path / "research.db"
    make_ledger(business)
    make_ledger(research, omit_latest=True)
    destination = tmp_path / "backup"
    env = os.environ.copy()
    env.update(
        {
            "VG_DATABASE_PATH": str(business),
            "VG_STRATEGY_RESEARCH_DATABASE_PATH": str(research),
            "VG_LIVE_TRADING_ENABLED": "false",
        }
    )
    result = subprocess.run(
        [sys.executable, str(OPS), "backup-business", "--destination", str(destination)],
        cwd=ROOT / "platform-api",
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    backup = destination / "business-platform.db"
    assert payload["status"] == "verified"
    assert payload["integrity"] == "ok"
    with backup.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    assert payload["sha256"] == checksum
    assert backup.with_suffix(".db.sha256").read_text().split()[0] == checksum
    with sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("SELECT max(version) FROM schema_migrations").fetchone() == (
            ALL_MIGRATIONS[-1].version,
        )
    db.close()


@pytest.mark.parametrize("pending,failed", [(False, False), (True, False), (True, True)])
def test_startup_runs_backups_only_before_an_actual_migration(tmp_path, pending, failed):
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if shell is None:
        pytest.skip("PowerShell unavailable")

    # Run the real launcher flow with local command shims in an isolated checkout.
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / START.name).write_text(
        START.read_text(encoding="utf-8").replace("python.exe", "python.ps1"),
        encoding="utf-8",
    )
    (scripts / "dev-platform.ps1").write_text(
        'Add-Content -LiteralPath $env:VG_STARTUP_TEST_TRACE "managed-start"\n',
        encoding="utf-8",
    )
    shim = """
$global:LASTEXITCODE = 0
if ($args[0] -eq '-') { return }
if ($args[0] -eq '-c') {
  if ($args[1] -match 'initialize_database') {
    Add-Content -LiteralPath $env:VG_STARTUP_TEST_TRACE 'initialize-database'
  }
  return
}
$command = $args[1]
Add-Content -LiteralPath $env:VG_STARTUP_TEST_TRACE $command
if ($command -eq 'check') { Write-Output $env:VG_STARTUP_TEST_PREFLIGHT }
if ($command -eq 'verify-backup' -and $env:VG_STARTUP_TEST_FAIL -eq '1') {
  $global:LASTEXITCODE = 3
}
"""
    for service in ("platform-api", "execution-runtime"):
        python = tmp_path / service / ".venv" / "Scripts" / "python.ps1"
        python.parent.mkdir(parents=True)
        python.write_text(shim, encoding="utf-8")

    wrapper = tmp_path / "start-fixture.ps1"
    wrapper.write_text(
        "function Get-NetTCPConnection { param($State, $LocalPort) }\n"
        "& (Join-Path $PSScriptRoot 'scripts/start-strategy-research.ps1') -Action start\n",
        encoding="utf-8",
    )
    trace = tmp_path / "trace.txt"
    env = {
        **os.environ,
        "VG_STARTUP_TEST_TRACE": str(trace),
        "VG_STARTUP_TEST_PREFLIGHT": json.dumps({"migrationPending": pending}),
        "VG_STARTUP_TEST_FAIL": "1" if failed else "0",
    }
    result = subprocess.run(
        [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if failed:
        assert result.returncode != 0
        assert trace.read_text().splitlines() == ["check", "backup", "verify-backup"]
    else:
        assert result.returncode == 0, result.stderr
        backups = ["backup", "verify-backup", "backup-business"] if pending else []
        assert trace.read_text().splitlines() == ["check", *backups, "managed-start"]
