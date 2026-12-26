"""Compressed raw responses keyed by their original relative paths."""

import hashlib
import sqlite3
import zlib
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def archive_writer(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "CREATE TABLE IF NOT EXISTS objects(digest BLOB PRIMARY KEY, body BLOB NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS files("
            "name TEXT PRIMARY KEY, digest BLOB NOT NULL REFERENCES objects(digest)) WITHOUT ROWID"
        )
        with db:
            yield db


def store_raw(db, name: str, content: bytes) -> str:
    digest = hashlib.sha256(content).digest()
    if not db.execute("SELECT 1 FROM objects WHERE digest=?", (digest,)).fetchone():
        db.execute("INSERT OR IGNORE INTO objects VALUES(?,?)", (digest, zlib.compress(content, 3)))
    db.execute(
        "INSERT INTO files VALUES(?,?) ON CONFLICT(name) DO UPDATE SET digest=excluded.digest "
        "WHERE digest!=excluded.digest",
        (name, digest),
    )
    return digest.hex()


def load_raw(db, name: str) -> bytes | None:
    row = db.execute(
        "SELECT digest,body FROM files JOIN objects USING(digest) WHERE name=?", (name,)
    ).fetchone()
    if row is None:
        return None
    content = zlib.decompress(row[1])
    if hashlib.sha256(content).digest() != row[0]:
        raise ValueError("raw archive digest mismatch")
    return content


def read_raw(path: Path, name: str) -> bytes | None:
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)) as db:
        return load_raw(db, name)


def cached_price(path: Path) -> bytes | None:
    # Older installations can still have standalone source files.
    if path.is_file():
        return path.read_bytes()
    root = path.parents[2]
    return read_raw(root / "crowding-prices.sqlite3", path.relative_to(root).as_posix())
