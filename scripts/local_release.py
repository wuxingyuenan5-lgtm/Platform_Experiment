"""Fingerprint local Web builds and verify the selected release using read-only evidence."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "platform-api"
WEB = ROOT / "platform-web"
MARKER = ROOT / ".codex/releases/web/current.json"
sys.path.insert(0, str(API))
from app.monitor_health import MONITORS


def source_hash() -> str:
    files = subprocess.check_output(
        [
            "git",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "src",
            "public",
            "types",
            "internal",
            "packages",
            "index.html",
            "package.json",
            "pnpm-lock.yaml",
            "*.config.ts",
            ".env.production",
            "tsconfig.json",
            "scripts/sync-trading-tools-from-md.cjs",
            "docs/trading-tools-bookmarks-review.md",
        ],
        cwd=WEB,
    )
    digest = hashlib.sha256()
    for raw in sorted(set(files.split(b"\0")) | {b".env", b".env.local", b".env.production.local"}):
        file = WEB / raw.decode()
        if raw and file.is_file() and not file.is_symlink():
            digest.update(raw + b"\0" + hashlib.sha256(file.read_bytes()).digest())
    return digest.hexdigest()


def entry_hash(read) -> str:
    html = read("index.html")
    paths = re.findall(rb'(?:src|href)="/(assets/[\w./-]+\.(?:js|css))"', html)
    if not any(path.startswith(b"assets/entry/") and path.endswith(b".js") for path in paths):
        raise ValueError("Missing Web entry script")
    digest = hashlib.sha256(html)
    for path in [b"_app.config.js", *paths]:
        if b".." in path.split(b"/"):
            raise ValueError("Invalid asset path")
        digest.update(hashlib.sha256(read(path.decode())).digest())
    return digest.hexdigest()


def build_identity() -> dict:
    return {
        "version": (ROOT / "VERSION").read_text().strip(),
        "webSourceSha256": source_hash(),
        "webEntrySha256": entry_hash(lambda path: (WEB / "dist" / path).read_bytes()),
    }


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


http = build_opener(ProxyHandler({}), LocalOnly())


def read_local(port: int, path: str) -> bytes:
    with http.open(f"http://127.0.0.1:{port}/{path}", timeout=5) as response:
        return response.read()


def migrations() -> dict:
    raw = subprocess.check_output(
        [sys.executable, "-B", "-X", "utf8", "scripts/strategy_research_ops.py", "check"],
        cwd=API,
        stderr=subprocess.PIPE,
        timeout=15,
    )
    result = json.loads(raw)
    return {k: result[k] for k in ("migration", "latest", "pending", "migrationPending")}


def monitor_report(payload: dict) -> dict:
    statuses = {}
    for field in ("watchdog", *MONITORS):
        row = payload.get(field)
        status = row.get("status") if isinstance(row, dict) else None
        if field != "watchdog" and status == "healthy" and not row.get("lastSuccessAt"):
            status = "starting"
        statuses[field] = status or "missing"
    return {
        "status": "ready"
        if all(s in ("healthy", "disabled", "paused") for s in statuses.values())
        else "attention",
        "jobs": statuses,
    }


def audit_report(payload: dict) -> dict:
    summary = payload.get("summary")
    counts = ("healthy", "warning", "error", "info")
    if (
        not payload.get("checkedAt")
        or not isinstance(summary, dict)
        or not all(type(summary.get(key)) is int and summary[key] >= 0 for key in counts)
        or not sum(summary[key] for key in counts)
    ):
        return {"status": "unknown"}
    if payload.get("monitorStale") is not False:
        status = "stale" if payload.get("monitorStale") is True else "unknown"
    elif summary["warning"] or summary["error"] or payload.get("issueCount"):
        status = "attention"
    else:
        status = "ready"
    return {
        "status": status,
        **{
            key: payload.get(key)
            for key in (
                "checkedAt",
                "summary",
                "issueCount",
                "highestIssuePriority",
            )
        },
    }


def verify() -> dict:
    errors = {}

    def check(label, operation):
        try:
            return operation()
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
            errors[label] = type(exc).__name__
            return None

    def endpoint(port, path):
        data = json.loads(read_local(port, path))
        if not isinstance(data, dict):
            raise TypeError("Invalid status response")
        return data

    marker = check("marker", lambda: json.loads(MARKER.read_text(encoding="utf-8-sig")))
    if not isinstance(marker, dict):
        errors["marker"] = "InvalidReleaseMarker"
        marker = {}
    version = (ROOT / "VERSION").read_text().strip()
    actual_source = check("source", source_hash)
    actual_entry = check("web", lambda: entry_hash(lambda path: read_local(4373, path)))
    api = check("api", lambda: endpoint(4373, "api/v1/system/info")) or {}
    runtime = check("runtime", lambda: endpoint(8100, "status")) or {}
    health = check("health", lambda: endpoint(8000, "health")) or {}
    db = check("database", migrations) or {}
    monitors = check("monitors", lambda: endpoint(8000, "health/monitors"))
    audit = check("audit", lambda: endpoint(4373, "api/v1/risk/data-audit?summary_only=true"))
    versions = {
        "web": marker.get("version"),
        "api": api.get("version"),
        "runtime": runtime.get("version"),
    }
    services = {
        "api": health.get("service") == "platform-api" and health.get("status") == "ok",
        "proxy": api.get("service") == "platform-api" and api.get("apiVersion") == "v1",
        "runtime": runtime.get("service") == "execution-runtime"
        and runtime.get("status") == "available",
    }
    matched = {
        "webEntry": bool(actual_entry and actual_entry == marker.get("webEntrySha256")),
        "webSource": bool(actual_source and actual_source == marker.get("webSourceSha256")),
        "versions": all(v == version for v in versions.values()),
    }
    verified = (
        all(matched.values()) and all(services.values()) and db.get("migrationPending") is False
    )
    return {
        "release": Path(marker.get("release") or "").name,
        "engineering": "verified" if verified else "failed",
        "expectedVersion": version,
        "versions": versions,
        "matched": matched,
        "services": services,
        "database": db,
        "monitors": monitor_report(monitors) if monitors is not None else {"status": "unknown"},
        "data": audit_report(audit or {}),
        "errors": errors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["source", "build", "verify"], nargs="?", default="verify"
    )
    action = parser.parse_args().action
    if action == "source":
        print(source_hash())
    elif action == "build":
        print(json.dumps(build_identity()))
    else:
        report = verify()
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["engineering"] == "verified" else 1)
