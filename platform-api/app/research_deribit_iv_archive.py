"""Read the paired native Deribit option-book and index files used by all IV projections."""

import json
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.research_local_data import hedge_board_data_root
from app.research_provider_errors import ResearchProviderError
from app.research_provider_overseas import build_btc_iv_snapshot


def _captures(folder: Path, day: date) -> list[tuple[datetime, Path]]:
    captures = []
    for utc_day in (day - timedelta(days=1), day):
        for path in folder.glob(utc_day.strftime("%Y%m%d") + "T*Z.json"):
            try:
                stamp = datetime.strptime(path.stem, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
            except ValueError:
                continue
            captures.append((stamp, path))
    return sorted(captures, reverse=True)


def iter_iv_archive(day: date) -> Iterator[tuple[dict, str, str, str]]:
    china = ZoneInfo("Asia/Shanghai")
    root = hedge_board_data_root() / "raw/research"
    indexes = _captures(root / "deribit_index", day)
    if not indexes:
        return
    books = _captures(root / "deribit", day) + _captures(root / "deribit_distribution", day)
    for captured, book_path in sorted(books, reverse=True):
        if captured.astimezone(china).date() != day or captured > datetime.now(UTC):
            continue
        index_time, index_path = min(indexes, key=lambda item: abs(item[0] - captured))
        if abs(index_time - captured) > timedelta(seconds=120) or index_time > datetime.now(UTC):
            continue
        try:
            book = json.loads(book_path.read_bytes())["result"]
            if not isinstance(book, list) or not book:
                continue
            latest = max(item["creation_timestamp"] for item in book)
            source_stamp = datetime.fromtimestamp(latest / 1000, UTC)
            if (
                source_stamp.astimezone(china).date() != day
                or abs(source_stamp - captured) > timedelta(minutes=5)
            ):
                continue
            index = float(json.loads(index_path.read_bytes())["result"]["index_price"])
            snapshot = build_btc_iv_snapshot(index, book, day)
        except (OSError, ValueError, KeyError, TypeError, OverflowError, ResearchProviderError):
            continue
        yield snapshot, captured.isoformat(), book_path.name, index_path.name
