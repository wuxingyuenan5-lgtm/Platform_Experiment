"""Import closed Bybit-Live XAUUSD+ M5 bars for research-only cross-venue comparison."""

import argparse
import csv
import hashlib
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import cache
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backfill_funding_research import backup_research_db, write

from app.config import get_settings
from app.strategy_research_database import read_only_connection

STEP = 300
M5 = "XAUUSD+:M5"


@cache
def offset_transitions(year):
    def sunday(month, occurrence):
        day = datetime(year, month, 1, 2, tzinfo=UTC)
        return int(
            (day + timedelta(days=(6 - day.weekday()) % 7 + (occurrence - 1) * 7)).timestamp()
        )

    return sunday(3, 2), sunday(11, 1)


def utc_open(native):
    """Apply Bybit's published 02:00 UTC Sunday switches, excluding ambiguous labels."""
    start, end = offset_transitions(datetime.fromtimestamp(native, UTC).year)
    possible = [
        candidate
        for offset in (7200, 10800)
        if (start <= (candidate := native - offset) < end) == (offset == 10800)
    ]
    return possible[0] if len(possible) == 1 else None


def read_bars(client):
    position = 1
    by_native_time = {}
    max_bars = None
    server = None
    for _ in range(110):
        count = min(10_000, max_bars - position + 1) if max_bars else 10_000
        for retry in range(5):
            response = client.get(
                "/v1/market-data/xauusd-intraday",
                params={"timeframe": "M5", "position": position, "count": count},
            )
            if response.status_code != 503:
                response.raise_for_status()
                break
            time.sleep(0.5 * (retry + 1))
        response.raise_for_status()
        data = response.json()
        max_bars = data.get("maxBars") or max_bars
        identity = data.get("server", "")
        if (
            data.get("symbol") != "XAUUSD+"
            or not identity.startswith("Bybit-Live")
            or (server is not None and server != identity)
            or data.get("timeframe") != "M5"
            or not data.get("closedOnly")
            or data.get("startPosition") != position
        ):
            raise ValueError("MT5 history identity changed")
        server = identity
        rows = data["rows"]
        if not rows:
            break
        earliest_before = min(by_native_time, default=2**63)
        times = {int(row["time"]) for row in rows}
        if by_native_time and not times.intersection(by_native_time):
            raise ValueError("MT5 position pages did not overlap")
        if min(times) >= earliest_before:
            if len(rows) < count:
                break
            raise ValueError("MT5 oldest position did not advance")
        for row in rows:
            native = int(row["time"])
            quote = Decimal(row["close"])
            if native % STEP or not quote.is_finite() or quote <= 0:
                raise ValueError("invalid MT5 M5 bar")
            by_native_time.setdefault(native, quote)
        print(
            f"{server}: {len(by_native_time)} bars, maxBars={max_bars}, position={position}",
            flush=True,
        )
        if len(rows) < count or (max_bars and position + len(rows) > max_bars):
            break
        position += len(rows) - 21
    else:
        raise ValueError("MT5 position scan exceeded budget")
    return server, by_native_time


def verify_reference(path, closes):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reference = {int(row["utc_start"]): Decimal(row["C"]) for row in csv.DictReader(handle)}
    shared = reference.keys() & closes.keys()
    matched = sum(abs(reference[stamp] - closes[stamp]) <= Decimal(".02") for stamp in shared)
    print(f"Reference agreement: {matched}/{len(shared)} common closes within 0.02 USD", flush=True)
    if len(shared) < 100 or matched * 100 < len(shared) * 90:
        raise ValueError("MT5 historical clock/product mismatch with independent reference")


def import_tick_closes(folder, backup):
    with read_only_connection() as db:
        first = db.execute(
            "SELECT MIN(at_ms) FROM research_strategy_projection "
            "WHERE kind='funding_research_candle' AND entity='XAUTUSDT:linear:trade:5'"
        ).fetchone()[0]
        end = db.execute(
            "SELECT MIN(at_ms) FROM research_strategy_projection "
            "WHERE kind='mt5_research_candle' AND entity=? "
            "AND json_extract(payload_json,'$.source')='mt5-fixed-account-m5'",
            (M5,),
        ).fetchone()[0]
    if not first or not end:
        raise ValueError("native five-minute histories must be imported first")
    rows = []
    for path in sorted(folder.glob("*.csv")):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for item in csv.DictReader(handle):
                native = int(item["native_open_seconds"])
                close = Decimal(item["close"])
                utc = utc_open(native)
                if (
                    not close.is_finite()
                    or close <= 0
                    or native % STEP
                    or (datetime.fromtimestamp(native, UTC).date().isoformat() != path.stem)
                ):
                    raise ValueError("invalid verified native tick-close file")
                if utc is None or not first <= (utc + STEP) * 1000 < end:
                    continue
                rows.append(
                    (
                        "mt5_research_candle",
                        M5,
                        (utc + STEP) * 1000,
                        {
                            "close": str(close),
                            "nativeOpenTime": native,
                            "utcOpenTime": utc,
                            "source": "mt5-native-ticks-last-bid",
                            "server": "Bybit-Live-2",
                            "symbol": "XAUUSD+",
                            "timeConversion": "bybit-server-sunday-dst.v1",
                            "sourceSha256": digest,
                        },
                    )
                )
    if not rows:
        raise ValueError("no eligible verified native tick closes")
    backup_research_db(backup)
    inserted = sum(write(rows[i : i + 12_000]) for i in range(0, len(rows), 12_000))
    print(f"MT5 tick closes inserted {inserted}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--ticks-directory", type=Path)
    args = parser.parse_args()
    if args.ticks_directory is not None:
        if args.backup is None:
            parser.error("--ticks-directory requires --backup")
        import_tick_closes(args.ticks_directory, args.backup)
        return
    if args.reference is None:
        parser.error("a native M5 read requires --reference")
    endpoint = httpx.URL(get_settings().runtime_base_url)
    if endpoint.host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("local fixed-account Runtime required")
    with httpx.Client(base_url=endpoint, trust_env=False, timeout=35) as client:
        server, native = read_bars(client)
    mapped = {
        utc: (stamp, close)
        for stamp, close in native.items()
        if (utc := utc_open(stamp)) is not None
    }
    verify_reference(args.reference, {utc: close for utc, (_, close) in mapped.items()})
    print(
        f"UTC opens {datetime.fromtimestamp(min(mapped), UTC)} .. "
        f"{datetime.fromtimestamp(max(mapped), UTC)}; "
        f"{len(native) - len(mapped)} ambiguous labels",
        flush=True,
    )
    if args.backup is None:
        return
    backup_research_db(args.backup)
    rows = [
        (
            "mt5_research_candle",
            M5,
            (utc + STEP) * 1000,
            {
                "close": str(close),
                "nativeOpenTime": stamp,
                "utcOpenTime": utc,
                "source": "mt5-fixed-account-m5",
                "server": server,
                "symbol": "XAUUSD+",
                "timeConversion": "bybit-server-sunday-dst.v1",
            },
        )
        for utc, (stamp, close) in mapped.items()
    ]
    inserted = sum(write(rows[index : index + 12_000]) for index in range(0, len(rows), 12_000))
    print(f"MT5 XAUUSD+ M5 inserted {inserted}", flush=True)


if __name__ == "__main__":
    main()
