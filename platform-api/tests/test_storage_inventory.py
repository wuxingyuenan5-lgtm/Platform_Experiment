from datetime import UTC, datetime, timedelta

from app import storage_inventory as inventory


def test_unique_shards_and_receipt(tmp_path):
    file = tmp_path / "platform.db"
    file.write_bytes(b"content")
    archive = tmp_path / "archive"
    archive.mkdir()
    (archive / "reference").hardlink_to(file)
    assert inventory.measure(tmp_path, set(), links=True) == (7, 0)
    (tmp_path / "manifest.json").write_text("[]")
    inventory.record_verified(file, "research")
    assert inventory._receipt(tmp_path) == ("research", "verified")
    file.write_bytes(b"changed content")
    assert inventory._receipt(tmp_path) == ("other", "unverified")


def test_nested_backup_honors_own_and_parent_pins(tmp_path):
    nested = tmp_path / "business"
    nested.mkdir()
    db = nested / "business-platform.db"
    db.write_bytes(b"example")
    (nested / "business-platform.db.sha256").write_text("proof")
    inventory.record_verified(db, "business")
    assert inventory._backup_state(nested) == ("business", "verified")
    assert inventory._backup_state(nested, parent_pinned=True) == ("business", "pinned")
    (nested / "PINNED").touch()
    assert inventory._backup_state(nested) == ("business", "pinned")
    assert inventory._backup_state(tmp_path) == ("other", "unverified")


def test_keep_two_for_each_family_and_pin_exceptions():
    rows = [
        dict(kind=kind, time=i, status=status)
        for kind in ["business", "research"]
        for i, status in enumerate(["verified", "verified", "verified", "pinned", "unverified"])
    ]
    inventory.retention(rows)
    assert [r["status"] for r in rows] == ["review", "keep", "keep", "pinned", "unverified"] * 2


def test_one_observation_per_day_and_partial_scan_not_used_for_growth(tmp_path):
    file = tmp_path / "report.json"
    now = datetime(2026, 12, 14, 16, tzinfo=UTC)
    report = {"items": [dict(drive="C:", bytes=123, skipped=0)]}
    for i in range(32):
        inventory.save_snapshot(report, file, now + timedelta(days=i))
    inventory.save_snapshot(report, file, now + timedelta(days=31, hours=1))
    assert len(report["history"]) == 31
    assert report["history"][0]["day"] == "2026-12-16"
    report["items"][0]["skipped"] = 1
    inventory.save_snapshot(report, file, now + timedelta(days=32))
    assert report["history"][-1]["day"] == "2027-01-15"
