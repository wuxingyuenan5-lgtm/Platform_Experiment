"""Local disk accounting. Scan out of process. HTTP reads only the last snapshot."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import shutil
import stat as filemode
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from app.config import PLATFORM_API_ROOT, get_settings
from app.database_connection import database_path
from app.research_local_data import hedge_board_data_root

LOG = logging.getLogger(__name__)
TZ = timezone(timedelta(hours=8))
DAY = 86400
REPORT = "storage-inventory.json"


def prepare_backup(path: Path):
    """Set transparent compression before writing a new standalone SQLite snapshot."""
    if os.name != "nt":
        return
    path.touch(exist_ok=False)
    try:
        subprocess.run(
            [str(Path(os.environ["SystemRoot"]) / "System32/compact.exe"), "/c", "/q", str(path)],
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=True,
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        LOG.warning("Backup compression unavailable; retaining a regular SQLite snapshot")


def report_path() -> Path:
    return database_path().resolve().parent / "audits" / REPORT


def read_inventory():
    try:
        return json.loads(report_path().read_bytes())
    except FileNotFoundError:
        return {"checkedAt": None, "items": [], "copies": [], "history": [], "disks": []}


def current_inventory():
    report = read_inventory()
    for disk in report["disks"]:
        try:
            if not re.fullmatch("[a-zA-Z]:|/", disk["name"]):
                raise ValueError("Invalid local volume")
            usage = shutil.disk_usage(disk["name"] + os.sep)
            disk.update(free=usage.free, total=usage.total)
        except OSError:
            disk.update(free=None, total=None)
    return report


def _allocated(p: Path, st):
    if os.name == "nt" and st.st_file_attributes & (2048 | 512):
        size = ctypes.windll.kernel32.GetCompressedFileSizeW
        size.restype = ctypes.c_uint32
        high = ctypes.c_uint32()
        low = size(str(p), ctypes.byref(high))
        if low == 0xFFFFFFFF:
            raise OSError("Unknown allocation")
        return (high.value << 32) + low
    return st.st_size


def measure(root: Path, seen: set, *, links=False):
    # Use a single pass over directory entries for the large raw archive.
    stack = [root]
    total = skipped = 0
    while stack:
        path = stack.pop()
        try:
            stat = path.lstat()
            if getattr(stat, "st_file_attributes", 0) & 1024 or (
                os.name != "nt" and path.is_symlink()
            ):
                continue
            if filemode.S_ISDIR(stat.st_mode):
                with os.scandir(path) as entries:
                    for entry in entries:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False) or links:
                            stack.append(Path(entry.path))
                        else:
                            total += _allocated(Path(entry.path), entry.stat(follow_symlinks=False))
                continue
            if stat.st_nlink > 1:
                key = (stat.st_dev, stat.st_ino)
                if key in seen:
                    continue
                seen.add(key)
            total += _allocated(path, stat)
        except OSError:
            skipped += 1
    return total, skipped


def retention(copies):
    """Two most recent verified snapshots per family, never expire pinned evidence."""
    kept: dict[str, int] = {}
    for row in sorted(copies, key=lambda x: x["time"], reverse=True):
        if row["status"] != "verified":
            continue
        kind = row["kind"]
        kept[kind] = kept.get(kind, 0) + 1
        row["status"] = "keep" if kept[kind] <= 2 else "review"


def _identity(db: Path, kind: str):
    info = db.stat()
    proof = db.parent / ("manifest.json" if kind == "research" else db.name + ".sha256")
    meta = proof.stat()
    return dict(
        kind=kind,
        file=db.name,
        bytes=info.st_size,
        modified=info.st_mtime_ns,
        proofBytes=meta.st_size,
        proofTime=meta.st_mtime_ns,
    )


def record_verified(db: Path, kind: str) -> None:
    # Only the backup tool writes this evidence, after successful validation.
    receipt = _identity(db, kind)
    target = db.parent / ".storage-verified.json"
    pending = target.with_suffix(".pending")
    pending.write_text(json.dumps(receipt), encoding="utf8")
    pending.replace(target)


def _receipt(folder: Path):
    path = folder / ".storage-verified.json"
    if path.is_file():
        try:
            info = json.loads(path.read_bytes())
            kind = info["kind"]
            name = {"business": "business-platform.db", "research": "platform.db"}[kind]
            if info == _identity(folder / name, kind):
                return kind, "verified"
        except (OSError, KeyError, TypeError, ValueError):
            pass
    return "other", "unverified"


def _backup_state(folder: Path, *, parent_pinned: bool = False):
    kind, status = _receipt(folder)
    if parent_pinned or (folder / "PINNED").exists():
        return kind, "pinned"
    if kind == "other" and (folder / "manifest.json").is_file():
        return kind, "protected"
    return kind, status


def snapshot():
    cfg = get_settings()
    business = database_path().resolve()
    research = Path(cfg.strategy_research_database_path or business).resolve()
    archive = Path(cfg.strategy_research_path)
    raw = hedge_board_data_root()
    api = Path(PLATFORM_API_ROOT)
    repo = api.parent
    backup = Path(cfg.operations_backup_root).resolve()
    seen: set = set()
    items: list[dict] = []
    copies: list[dict] = []
    disks = set()

    def add(key, label, path, *, links=False, optional=False):
        if optional and not path.exists():
            return
        total, errors = measure(path, seen, links=links)
        drive = path.anchor.rstrip("\\") or "/"
        disks.add(drive)
        items.append(dict(key=key, name=label, drive=drive, bytes=total, skipped=errors))

    add("business", "业务库", business)
    add("management", "管理报表库", business.with_name(business.stem + "-management.sqlite3"))
    if research != business:
        add("research", "研究库", research)
    # Attribute the live archive to its physical volume through directory junctions.
    add("parts", "研究归档", (api / archive).resolve())
    add("audit", "数据审计", business.parent / "audits", optional=True)
    add("backup", "平台备份（共享分片只计一次）", backup, links=True, optional=True)
    add("drill", "业务恢复演练", Path(cfg.operations_restore_root).resolve(), optional=True)
    if backup.is_dir():
        for child in backup.iterdir():
            if (
                not child.is_dir()
                or child.name.startswith(".")
                or child.is_symlink()
                or child.is_junction()
            ):
                continue
            kind, status = _backup_state(child)
            dbs = [
                child / name
                for name in ("business-platform.db", "platform.db", "runtime_journal.db")
            ]
            dbs = [f for f in dbs if f.is_file() and not f.is_symlink()]
            if dbs:
                copies.append(
                    dict(
                        kind=kind,
                        status=status,
                        time=max(int(f.stat().st_mtime) for f in dbs),
                        bytes=sum(_allocated(f, f.stat()) for f in dbs),
                    )
                )
            nested = child / "business"
            if nested.is_dir() and not nested.is_symlink() and not nested.is_junction():
                db = nested / "business-platform.db"
                if db.is_file() and not db.is_symlink():
                    kind, status = _backup_state(nested, parent_pinned=status == "pinned")
                    copies.append(
                        dict(
                            kind=kind,
                            status=status,
                            time=int(db.stat().st_mtime),
                            bytes=_allocated(db, db.stat()),
                        )
                    )
    retention(copies)
    for key, name in (("backups", "开发备份"), ("dev-platform/backups", "变更前备份")):
        add(key, name, repo / ".codex" / key, links=True, optional=True)
    for root in {research.parent, business.parent}:
        for folder in root.glob("storage-rollback-*"):
            add("rollback-" + folder.name, "维护回退点", folder, links=True)
    if research != business:
        for pattern, label in (
            ("basis-migration-backups", "基差回填前备份"),
            ("recovery-*", "研究迁移凭据"),
            ("restore-drill-*", "研究恢复演练"),
            ("strategy-research.before-*.db", "研究变更前备份"),
        ):
            for path in research.parent.glob(pattern):
                add(path.name, label, path, links=True)
    for sub, label in (
        ("research", "研究原始响应"),
        ("equity", "权益原始响应"),
        ("choice", "市场数据原文"),
    ):
        add("raw-" + sub, label, raw / "raw" / sub)
    return dict(
        items=sorted(items, key=lambda x: -x["bytes"]),
        copies=sorted(copies, key=lambda x: -x["time"]),
        disks=[{"name": d} for d in sorted(disks)],
    )


def save_snapshot(report, file: Path, now: datetime):
    old = json.loads(file.read_bytes()) if file.exists() else {}
    history = old.get("history", [])
    day = now.astimezone(TZ).date().isoformat()
    totals: dict[str, int] = {}
    for item in report["items"]:
        totals[item["drive"]] = totals.get(item["drive"], 0) + item["bytes"]
    if not any(i["skipped"] for i in report["items"]):
        history = [h for h in history if h["day"] != day][-30:] + [dict(day=day, totals=totals)]
    report.update(history=history, checkedAt=now.isoformat())
    file.parent.mkdir(parents=True, exist_ok=True)
    pending = file.with_suffix(".pending")
    pending.write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    pending.replace(file)


def launch_if_due():
    file = report_path()
    if file.exists() and time.time() - file.stat().st_mtime < DAY:
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    log = file.with_suffix(".log")
    if log.exists() and time.time() - log.stat().st_mtime < 3600:
        return
    flags = (
        subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        if os.name == "nt"
        else 0
    )
    with log.open("wb") as output:
        subprocess.Popen(
            [sys.executable, "-m", "app.storage_inventory"],
            cwd=PLATFORM_API_ROOT,
            stdout=output,
            stderr=output,
            close_fds=True,
            creationflags=flags,
        )


if __name__ == "__main__":
    save_snapshot(snapshot(), report_path(), datetime.now(UTC))
