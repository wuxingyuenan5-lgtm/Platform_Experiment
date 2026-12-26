"""Sole research SQL/manifest owner. Compression is outside SQLite transactions."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import threading
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.config import PLATFORM_API_ROOT, get_settings
from app.strategy_research_database import (
    connection,
    database_path,
    read_only_connection,
    stamp_basis_parameters,
)
from app.strategy_research_series import (
    FUNDING_BASIS_METHOD,
    FUNDING_PAIR,
    METHOD,
    QUALITY,
    Deriver,
    funding_basis_view,
    negate_decimal_text,
    normalize_funding_archive_row,
    stable_hash,
)

SCHEMA = "strategy-research.parquet.v2"
MT5_CANDLE_KIND = "mt5_research_candle"
MT5_M5_ENTITY = "XAUUSD+:M5"
_CAPTURE_STATUS_CACHE: tuple[tuple[Path, Path], float, dict] | None = None
_CAPTURE_STATUS_LOCK = threading.Lock()
_CAPTURE_STATUS_TTL_SECONDS = 30.0


def invalidate_capture_status_cache():
    global _CAPTURE_STATUS_CACHE
    with _CAPTURE_STATUS_LOCK:
        _CAPTURE_STATUS_CACHE = None


def root_path():
    path = Path(get_settings().strategy_research_path)
    return (path if path.is_absolute() else PLATFORM_API_ROOT / path).resolve()


def now():
    return datetime.now(UTC).isoformat()


def checkpoint():
    with connection() as db:
        row = db.execute("SELECT * FROM research_strategy_capture WHERE id=1").fetchone()
    return dict(row) if row else {"cursor": None, "state_json": "null", "status_json": "{}"}


def assert_sqlite_safe(db):
    # Upstream fixes: 3.51.3, 3.50.7, 3.44.6 (do not infer all intervening releases safe).
    version = sqlite3.sqlite_version_info
    fixed = (
        version >= (3, 51, 3)
        or ((3, 50, 7) <= version < (3, 51, 0))
        or ((3, 44, 6) <= version < (3, 45, 0))
    )
    if db.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal" and not fixed:
        raise RuntimeError("SQLite WAL-reset fix required before research ingest")
    if db.execute("PRAGMA synchronous").fetchone()[0] < 2:
        raise RuntimeError("research requires existing FULL-or-stronger durability")


def latest_mt5_close_ms():
    with read_only_connection() as db:
        row = db.execute(
            "SELECT at_ms FROM research_strategy_projection WHERE kind=? AND entity=? "
            "ORDER BY at_ms DESC LIMIT 1",
            (MT5_CANDLE_KIND, MT5_M5_ENTITY),
        ).fetchone()
    return row[0] if row else None


def mt5_candle_payloads(start, end):
    with read_only_connection() as db:
        return db.execute(
            "SELECT at_ms,payload_json FROM research_strategy_projection "
            "WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ?",
            (MT5_CANDLE_KIND, MT5_M5_ENTITY, start, end),
        ).fetchall()


def insert_unseen_mt5_candles(bars):
    with connection() as db:
        assert_sqlite_safe(db)
        db.executemany(
            "INSERT INTO research_strategy_projection VALUES (?,?,?,?) "
            "ON CONFLICT(kind,entity,at_ms) DO NOTHING",
            [(k, e, t, json.dumps(p, separators=(",", ":"))) for k, e, t, p in bars],
        )
        return db.total_changes


def mt5_session_days(db, start, end):
    return db.execute(
        """
        WITH bars AS (
            SELECT at_ms, json_extract(payload_json,'$.nativeOpenTime') AS native
            FROM research_strategy_projection
            WHERE kind=? AND entity=? AND at_ms BETWEEN ? AND ?
        )
        SELECT native/86400 AS day, MIN(native), MAX(native), MIN(at_ms), MAX(at_ms), COUNT(*)
        FROM bars WHERE typeof(native)='integer' GROUP BY day ORDER BY day
        """,
        (MT5_CANDLE_KIND, MT5_M5_ENTITY, start, end),
    ).fetchall()


def mt5_positive_close(db, at_ms):
    row = db.execute(
        "SELECT json_extract(payload_json,'$.close') FROM research_strategy_projection "
        "WHERE kind=? AND entity=? AND at_ms=? "
        "AND CAST(json_extract(payload_json,'$.close') AS REAL)>0",
        (MT5_CANDLE_KIND, MT5_M5_ENTITY, at_ms),
    ).fetchone()
    return row[0] if row else None


def upsert_inventory_fees(db, kind, symbol, observations):
    """Write on the projection worker's transaction so fees and its cursor commit together."""
    db.executemany(
        "INSERT INTO research_strategy_projection VALUES(?,?,?,?) "
        "ON CONFLICT(kind,entity,at_ms) DO UPDATE SET payload_json=excluded.payload_json "
        "WHERE json_extract(excluded.payload_json,'$.observedAt') > "
        "json_extract(research_strategy_projection.payload_json,'$.observedAt') "
        "OR (json_extract(excluded.payload_json,'$.observedAt') = "
        "json_extract(research_strategy_projection.payload_json,'$.observedAt') "
        "AND json_type(excluded.payload_json,'$.settlesAt')='integer' "
        "AND json_type(research_strategy_projection.payload_json,'$.settlesAt') IS NULL)",
        [
            (kind, symbol, stamp, json.dumps(row, separators=(",", ":")))
            for stamp, row in observations
        ],
    )


def list_inventory_fees(kind, symbol, since):
    with read_only_connection() as db:
        rows = db.execute(
            "SELECT payload_json FROM research_strategy_projection "
            "WHERE kind=? AND entity=? AND at_ms>=? ORDER BY at_ms DESC",
            (kind, symbol, since),
        )
        return [json.loads(payload) for (payload,) in rows]


def publish(batch):
    import pyarrow as pa
    import pyarrow.parquet as pq

    events = batch["events"]
    if not events:
        return None
    if batch["schemaVersion"] != "market-events.v1":
        raise ValueError("unsupported market batch schema")
    before = checkpoint()
    if before["cursor"] != batch["after"]:
        with connection() as db:
            prior = db.execute(
                "SELECT part_id FROM research_strategy_parts WHERE end_cursor=?",
                (batch["nextCursor"],),
            ).fetchone()
        if prior:
            return prior[0]
        raise ValueError("market cursor conflict")
    if not batch["nextCursor"] or batch["after"] == batch["nextCursor"]:
        raise ValueError("batch did not advance")
    deriver = Deriver(json.loads(before["state_json"]))
    derived = []
    ids = set()
    for event in events:
        if event["eventId"] in ids:
            raise ValueError("duplicate event within batch")
        ids.add(event["eventId"])
        derived.extend(deriver.consume(event))
    # Deterministic filename and payload allow replay after rename-before-commit crash.
    part_id = stable_hash(
        {
            "from": batch["after"],
            "to": batch["nextCursor"],
            "schema": SCHEMA,
            "method": METHOD,
            "fundingBasis": FUNDING_BASIS_METHOD,
            "quality": QUALITY,
        }
    )
    folder = root_path()
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / (part_id + ".parquet")
    temp = folder / (part_id + ".pending")
    rows = [
        {
            "layer": "raw",
            "kind": e["kind"],
            "pair": "",
            "scope": e["quoteScope"],
            "received_at": e["runtimeReceivedAt"],
            "event_json": json.dumps(e, sort_keys=True),
        }
        for e in events
    ]
    rows += [
        {
            "layer": "derived",
            "kind": e["kind"],
            "pair": e.get("pairId", ""),
            "scope": e.get("quoteScope", "public"),
            "received_at": e.get("receivedAt", ""),
            "event_json": json.dumps(e, sort_keys=True),
        }
        for e in derived
    ]
    # Frequently queried minute facts are physical columns, with exact decimal text.
    metrics = ("bid", "ask", "buySpread", "sellSpread", "midSpread")
    for row in rows:
        value = json.loads(row["event_json"])
        if row["layer"] == "raw":
            value = value.get("payload", {})
        row["entity"] = value.get("entity")
        row["bucket_start_ms"] = value.get("bucketStartMs")
        row["sample_count"] = (
            value.get("count") if value.get("kind") in {"quote_minute", "spread_minute"} else None
        )
        for metric in metrics:
            for field in ("open", "high", "low", "close"):
                row[metric + "_" + field] = value.get("values", {}).get(metric, {}).get(field)
    schema = pa.schema(
        [
            (name, pa.string())
            for name in ("layer", "kind", "pair", "scope", "received_at", "event_json")
        ]
        + [("entity", pa.string()), ("bucket_start_ms", pa.int64()), ("sample_count", pa.int64())]
        + [
            (metric + "_" + field, pa.string())
            for metric in metrics
            for field in ("open", "high", "low", "close")
        ],
        metadata={
            b"schema": SCHEMA.encode(),
            b"numbers": b"lossless decimal-text",
            b"times": b"UTC ISO8601; native ns/ms integer-text",
        },
    )
    table = pa.Table.from_pylist(rows, schema=schema)
    if shutil.disk_usage(folder).free < get_settings().strategy_research_min_free_bytes:
        raise OSError("archive disk budget exhausted")
    pq.write_table(table, temp, compression="zstd")
    with temp.open("r+b") as f:
        os.fsync(f.fileno())
    payload_hash = stable_hash(rows)
    if final.exists():
        existing = pq.read_table(final).to_pylist()
        if stable_hash(existing) != payload_hash:
            raise ValueError("orphan shard content conflict")
        # Keep evidence; replacing with identical durable content is safe and bounded.
    os.replace(temp, final)
    checksum = hashlib.sha256(final.read_bytes()).hexdigest()
    pq.read_metadata(final)  # footer validation before publication
    with connection() as db:
        assert_sqlite_safe(db)
        # Keep the connection-level 30s wait.  A-share close publishing and
        # the serving projection are bounded writers on the same SQLite file;
        # a 250ms override made normal overlap look like a failed ingest.
        db.execute("PRAGMA busy_timeout=30000")
        current = db.execute("SELECT cursor FROM research_strategy_capture WHERE id=1").fetchone()
        if (current[0] if current else None) != batch["after"]:
            raise ValueError("concurrent research publisher")
        db.execute(
            """INSERT INTO research_strategy_parts
            (part_id,start_cursor,end_cursor,path,checksum,row_count,first_at,last_at,published_at)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                part_id,
                batch["after"],
                batch["nextCursor"],
                final.name,
                checksum,
                len(rows),
                min((e["runtimeReceivedAt"] for e in events), key=datetime.fromisoformat),
                max((e["runtimeReceivedAt"] for e in events), key=datetime.fromisoformat),
                now(),
            ),
        )
        db.execute(
            """INSERT INTO research_strategy_capture(id,cursor,state_json,status_json)
            VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET cursor=excluded.cursor,
            state_json=excluded.state_json,status_json=excluded.status_json""",
            (batch["nextCursor"], json.dumps(deriver.state), json.dumps(batch.get("capture", {}))),
        )
    invalidate_capture_status_cache()
    return part_id


def latest_part():
    with read_only_connection() as db:
        row = db.execute(
            "SELECT end_cursor,path,checksum,row_count FROM research_strategy_parts "
            "ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else None


def parts():
    with read_only_connection() as db:
        rows = db.execute("SELECT * FROM research_strategy_parts ORDER BY rowid").fetchall()
    return [dict(row) for row in rows]


def read_rows(
    *,
    pair=None,
    layer="derived",
    kind=None,
    start=None,
    end=None,
    part_ids=None,
    max_rows=200000,
    symbol=None,
    source_start_ms=None,
    source_end_ms=None,
):
    import pyarrow.parquet as pq

    out = []
    for part in parts():
        if part_ids is not None and part["part_id"] not in part_ids:
            continue
        if start and datetime.fromisoformat(part["last_at"]) < datetime.fromisoformat(start):
            continue
        if end and datetime.fromisoformat(part["first_at"]) > datetime.fromisoformat(end):
            continue
        path = root_path() / part["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != part["checksum"]:
            raise ValueError("published shard checksum mismatch")
        filters = [("layer", "=", layer)]
        if pair:
            filters.append(("pair", "=", pair))
        if kind:
            filters.append(("kind", "=", kind))
        table = pq.read_table(path, filters=filters, columns=["event_json", "received_at"])
        for row in table.to_pylist():
            if (
                start and datetime.fromisoformat(row["received_at"]) < datetime.fromisoformat(start)
            ) or (end and datetime.fromisoformat(row["received_at"]) > datetime.fromisoformat(end)):
                continue
            event = json.loads(row["event_json"])
            if symbol and event.get("symbol") != symbol:
                continue
            # Historical source windows are distinct from archive receipt windows.
            source = event.get("closeTimeMs", event.get("sourceTimeMs"))
            if source_start_ms is not None and (source is None or int(source) < source_start_ms):
                continue
            if source_end_ms is not None and (source is None or int(source) > source_end_ms):
                continue
            out.append(normalize_funding_archive_row(event) if layer == "derived" else event)
            if len(out) > max_rows:
                raise ValueError("research scan budget exceeded; narrow the window")
    return out


def capture_status():
    global _CAPTURE_STATUS_CACHE
    folder = root_path()
    cache_key = (database_path().resolve(), folder)
    with _CAPTURE_STATUS_LOCK:
        if (
            _CAPTURE_STATUS_CACHE is not None
            and _CAPTURE_STATUS_CACHE[0] == cache_key
            and time.monotonic() - _CAPTURE_STATUS_CACHE[1] < _CAPTURE_STATUS_TTL_SECONDS
        ):
            return dict(_CAPTURE_STATUS_CACHE[2])
        result = _read_capture_status(folder)
        _CAPTURE_STATUS_CACHE = (cache_key, time.monotonic(), result)
        return dict(result)


def _read_capture_status(folder: Path):
    # Read the catalog and checkpoint at the same commit. Release the SQLite
    # snapshot before doing filesystem work so it does not hold up publication.
    with read_only_connection() as db:
        db.execute("BEGIN")
        entries = db.execute(
            "SELECT path,checksum,first_at,last_at FROM research_strategy_parts ORDER BY rowid"
        ).fetchall()
        checkpoint_row = db.execute(
            "SELECT cursor,status_json FROM research_strategy_capture WHERE id=1"
        ).fetchone()

    pending = {entry["path"] for entry in entries}
    size = 0
    if pending:
        # On Windows scandir returns sizes with the directory listing. Use
        # DirEntry instead of issuing a separate filesystem query per shard.
        with os.scandir(folder) as files:
            for file in files:
                if file.name in pending:
                    size += file.stat().st_size
                    pending.remove(file.name)
        # Keep ordinary path resolution and missing-file errors for entries
        # that could not be matched directly in the listing.
        size += sum((folder / path).stat().st_size for path in pending)
    elapsed = (
        (
            datetime.fromisoformat(entries[-1]["last_at"])
            - datetime.fromisoformat(entries[0]["first_at"])
        ).total_seconds()
        if entries
        else 0
    )
    free = shutil.disk_usage(folder if folder.exists() else folder.parent).free
    per_day = str(int(size / elapsed * 86400)) if elapsed > 0 else None
    return {
        "runtime": json.loads(checkpoint_row["status_json"]) if checkpoint_row else {},
        "publishedThrough": entries[-1]["last_at"] if entries else None,
        "historyStart": entries[0]["first_at"] if entries else None,
        "parts": len(entries),
        "bytes": str(size),
        "diskFreeBytes": str(free),
        "projectedBytesPerDay": per_day,
        "projectionWindowSeconds": str(elapsed),
        "capacityProjectionIsMeasuredWindowOnly": True,
        "dataVersion": stable_hash([p["checksum"] for p in entries]),
        "cursor": checkpoint_row["cursor"] if checkpoint_row else None,
        "sqliteVersion": sqlite3.sqlite_version,
        "backup": "not_verified",
        "theoreticalTradingDuration": None,
        "calendarCoverage": "unverified",
    }


def capture_metadata():
    """Return the small manifest subset needed by ordinary HTTP envelopes.

    Full ``capture_status`` also reads archive sizes for the capacity estimate.
    Ordinary chart reads only need publication bounds and the manifest version.
    """
    # Read boundary rows and the cursor in one snapshot. The full manifest
    # checksum belongs to capture_status, not each chart response.
    with read_only_connection() as db:
        row = db.execute(
            """
            SELECT
              (SELECT first_at FROM research_strategy_parts ORDER BY rowid LIMIT 1) first_at,
              (SELECT last_at FROM research_strategy_parts ORDER BY rowid DESC LIMIT 1) last_at,
              (SELECT part_id FROM research_strategy_parts ORDER BY rowid DESC LIMIT 1) last_part,
              (SELECT cursor FROM research_strategy_capture WHERE id=1) cursor
            """
        ).fetchone()
    return {
        "publishedThrough": row["last_at"],
        "historyStart": row["first_at"],
        "dataVersion": stable_hash(["manifest-head.v1", row["cursor"], row["last_part"]]),
    }


def enqueue_experiment(user_id, params):
    params = stamp_basis_parameters(dict(params))
    cutoff = params["cutoff"]
    frozen = [
        p
        for p in parts()
        if datetime.fromisoformat(p["first_at"]) <= datetime.fromisoformat(cutoff)
    ]
    identity = {
        "user": user_id,
        "parameters": params,
        "parts": [p["part_id"] for p in frozen],
        "method": "experiment.v1",
    }
    run_id = stable_hash(identity)
    with connection() as db:
        db.execute(
            """INSERT OR IGNORE INTO research_strategy_experiments
            (run_id,user_id,parameters_json,parts_json,status,created_at)
            VALUES(?,?,?,?,'queued',?)""",
            (run_id, user_id, json.dumps(params), json.dumps(identity["parts"]), now()),
        )
    return get_experiment(run_id, user_id)


def get_experiment(run_id, user_id):
    with connection() as db:
        row = db.execute(
            "SELECT * FROM research_strategy_experiments WHERE run_id=? AND user_id=?",
            (run_id, user_id),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    for key in ("parameters_json", "parts_json", "result_json"):
        result[key.removesuffix("_json")] = json.loads(result.pop(key) or "null")
    if isinstance(result.get("result"), dict) and "artifact" in result["result"]:
        import pyarrow.parquet as pq

        ref = result["result"]["artifact"]
        path = root_path() / ref["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != ref["checksum"]:
            raise ValueError("experiment artifact checksum mismatch")
        result["result"] = json.loads(
            pq.read_table(path, columns=["result_json"]).column(0)[0].as_py()
        )
    if result["parameters"]["pairId"] == FUNDING_PAIR and result.get("result"):
        _upgrade_funding_experiment_result(result["result"])
    return result


def _upgrade_funding_experiment_result(result):
    if result.get("basisDefinition") == FUNDING_BASIS_METHOD:
        return
    for cell in result.get("matrix", []):
        for key in ("entry", "target"):
            cell[key] = negate_decimal_text(cell[key])
    for section in [result, *result.get("matrix", []), *result.get("exitRuleComparison", [])]:
        for event in section.get("events", []):
            if "entrySpread" in event:
                event["entrySpread"] = negate_decimal_text(event["entrySpread"])
            cash = event.get("cashflow")
            if cash and "breakEvenExitSpread" in cash:
                cash["breakEvenExitSpread"] = negate_decimal_text(cash["breakEvenExitSpread"])
    for settlement in result.get("settlementEvents", []):
        settlement["points"] = [funding_basis_view(point) for point in settlement["points"]]
    result["basisDefinition"] = FUNDING_BASIS_METHOD


def experiment_cancelled(run_id):
    with connection() as db:
        row = db.execute(
            "SELECT status FROM research_strategy_experiments WHERE run_id=?", (run_id,)
        ).fetchone()
    return row is None or row[0] == "cancelled"


def next_experiment():
    with connection() as db:
        row = db.execute(
            "SELECT * FROM research_strategy_experiments WHERE status='queued' "
            "ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        changed = db.execute(
            "UPDATE research_strategy_experiments SET status='running' "
            "WHERE run_id=? AND status='queued'",
            (row["run_id"],),
        ).rowcount
    return dict(row) if changed else None


def finish_experiment(run_id, result=None, error=None):
    if result is not None:
        import pyarrow as pa
        import pyarrow.parquet as pq

        folder = root_path()
        folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(folder).free < get_settings().strategy_research_min_free_bytes:
            raise OSError("experiment archive disk budget exhausted")
        final = folder / ("experiment-" + run_id + ".parquet")
        temp = final.with_suffix(".pending")
        pq.write_table(pa.table({"result_json": [json.dumps(result)]}), temp, compression="zstd")
        with temp.open("r+b") as f:
            os.fsync(f.fileno())
        pq.read_metadata(temp)
        os.replace(temp, final)
        result = {
            "summary": result["summary"],
            "artifact": {
                "path": final.name,
                "checksum": hashlib.sha256(final.read_bytes()).hexdigest(),
            },
        }
    with connection() as db:
        db.execute(
            "UPDATE research_strategy_experiments SET status=?,result_json=?,error=? "
            "WHERE run_id=? AND status='running'",
            ("failed" if error else "completed", json.dumps(result), error, run_id),
        )


def cancel_experiment(run_id, user_id):
    with connection() as db:
        db.execute(
            "UPDATE research_strategy_experiments SET status='cancelled' "
            "WHERE run_id=? AND user_id=? AND status IN ('queued','running')",
            (run_id, user_id),
        )


def recover_experiments():
    with connection() as db:
        db.execute(
            "UPDATE research_strategy_experiments SET status='queued' WHERE status='running'"
        )


def save_draft(user_id, payload):
    payload = stamp_basis_parameters(dict(payload))
    key = stable_hash({"owner": user_id, "payload": payload})
    with connection() as db:
        db.execute(
            "INSERT OR IGNORE INTO research_strategy_drafts(id,user_id,payload_json,created_at)"
            " VALUES(?,?,?,?)",
            (key, user_id, json.dumps(payload), now()),
        )
    return {
        "id": key,
        "parameters": payload,
        "executionAuthorized": False,
        "requires": ["identity", "fresh_quotes", "quantity_matching", "risk_checks"],
    }


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _backup_shard(source: Path, objects: Path, checksum: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("invalid backup shard checksum")
    object_path = objects / checksum
    if object_path.is_symlink():
        raise ValueError("linked backup object path")
    if object_path.exists():
        if _sha256_file(source) != checksum:
            raise ValueError("backup shard checksum mismatch")
        if _sha256_file(object_path) != checksum:
            raise ValueError("shared backup object checksum mismatch")
        return object_path

    fd, name = tempfile.mkstemp(dir=objects, suffix=".pending")
    pending = Path(name)
    created = False
    try:
        with os.fdopen(fd, "wb") as target, source.open("rb") as reader:
            shutil.copyfileobj(reader, target)
            target.flush()
            os.fsync(target.fileno())
        if _sha256_file(pending) != checksum:
            raise ValueError("backup shard checksum mismatch")
        try:
            # Linking a completed file publishes it without replacing a peer's object.
            object_path.hardlink_to(pending)
            created = True
        except FileExistsError:
            if object_path.is_symlink() or _sha256_file(object_path) != checksum:
                raise ValueError("shared backup object checksum mismatch") from None
    finally:
        pending.unlink()
    if created:
        object_path.chmod(stat.S_IRUSR)
    return object_path


def backup(destination: Path):
    """Snapshot the catalog, then link verified shards into a portable flat package."""
    from app.storage_inventory import prepare_backup, record_verified

    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    prepare_backup(destination / "platform.db")
    with (
        read_only_connection() as source,
        closing(sqlite3.connect(destination / "platform.db")) as target,
    ):
        source.backup(target)
        exists = target.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_strategy_parts'"
        ).fetchone()
        manifest = []
        if exists:
            cur = target.execute("SELECT * FROM research_strategy_parts")
            manifest = [
                dict(zip([x[0] for x in cur.description], row, strict=True))
                for row in cur.fetchall()
            ]
        if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("backup integrity check failed")
        if exists:
            for row in target.execute(
                "SELECT result_json FROM research_strategy_experiments "
                "WHERE result_json IS NOT NULL"
            ):
                result = json.loads(row[0])
                if isinstance(result, dict) and result.get("artifact"):
                    manifest.append(result["artifact"])

    if manifest:
        objects = destination.parent / ".research-backup-objects"
        objects.mkdir(exist_ok=True)
        if objects.resolve() != objects:
            raise ValueError("linked backup object directory")
        archive = root_path()
        for part in manifest:
            name = part["path"]
            source = archive / name
            target_path = destination / name
            if target_path.parent != destination or source.resolve().parent != archive:
                raise ValueError("invalid backup shard path")
            object_path = _backup_shard(source, objects, part["checksum"])
            target_path.hardlink_to(object_path)

    # A package becomes verifiable only after every referenced shard is linked.
    pending = destination / ".manifest.pending"
    with pending.open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle)
        handle.flush()
        os.fsync(handle.fileno())
    pending.replace(destination / "manifest.json")
    record_verified(destination / "platform.db", "research")
    return {"parts": len(manifest), "integrity": "ok"}


def get_draft(user_id, draft_id):
    with connection() as db:
        row = db.execute(
            "SELECT payload_json FROM research_strategy_drafts WHERE id=? AND user_id=?",
            (draft_id, user_id),
        ).fetchone()
    return json.loads(row[0]) if row else None


def verify_backup(destination: Path):
    """Verify the complete frozen catalog, including every experiment artifact."""
    destination = destination.resolve()
    db = sqlite3.connect((destination / "platform.db").as_uri() + "?mode=ro", uri=True)
    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Backup integrity failed")
        expected = {}
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='research_strategy_parts'"
        ).fetchone()
        if exists:
            expected.update(db.execute("SELECT path,checksum FROM research_strategy_parts"))
            for row in db.execute(
                "SELECT result_json FROM research_strategy_experiments "
                "WHERE result_json IS NOT NULL"
            ):
                result = json.loads(row[0])
                if isinstance(result, dict) and result.get("artifact"):
                    ref = result["artifact"]
                    expected[ref["path"]] = ref["checksum"]
        manifest = json.loads((destination / "manifest.json").read_text())
        actual = {part["path"]: part["checksum"] for part in manifest}
        if len(actual) != len(manifest) or expected != actual:
            raise ValueError("Backup catalog differs from its manifest")
        for name, checksum in actual.items():
            file = (destination / name).resolve()
            if file.parent != destination or _sha256_file(file) != checksum:
                raise ValueError("Backup manifest/checksum failed")
        return {"status": "verified", "parts": len(actual), "restore": "isolated_read_only"}
    finally:
        db.close()
