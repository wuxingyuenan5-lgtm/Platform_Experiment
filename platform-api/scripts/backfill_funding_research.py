"""Import Bybit public funding history and chart series into the research projection."""

import argparse
import csv
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from itertools import islice
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.strategy_research_database import connection, database_path, read_only_connection
from app.strategy_research_projection import (
    DAY_MS,
    FUNDING_RESEARCH_SYMBOLS,
    HISTORY_BUCKETS,
    HOUR_MS,
)

HOST = "https://api.bybit.com"
FIRST = int(datetime(2018, 1, 1, tzinfo=UTC).timestamp() * 1000)


class Bybit:
    def __init__(self, client):
        self.client = client

    def get(self, path, **params):
        for attempt in range(4):
            try:
                response = self.client.get(HOST + "/v5/market/" + path, params=params)
                response.raise_for_status()
                body = response.json()
                if body["retCode"] == 0:
                    break
                if body["retCode"] not in (10000, 10006, 10016) or attempt == 3:
                    raise ValueError(f"{path}: {body['retCode']} {body['retMsg']}")
            except httpx.HTTPError as error:
                if attempt == 3 or (
                    isinstance(error, httpx.HTTPStatusError)
                    and error.response.status_code not in (408, 429, 500, 502, 503, 504)
                ):
                    raise
            time.sleep(1.5 * (attempt + 1))
        return body["result"]

    def candles(self, symbol, category, candle, interval, lo, hi):
        path = "kline" if candle == "trade" else "index-price-kline"
        step = {"1": 60_000, "5": HISTORY_BUCKETS["5m"], "60": HOUR_MS, "D": DAY_MS}[interval]
        while hi - lo >= step:
            result = self.get(
                path,
                category=category,
                symbol=symbol,
                interval=interval,
                start=lo,
                end=hi - 1,
                limit=1000,
            )
            if result["symbol"] != symbol or result["category"] != category:
                raise ValueError("unexpected instrument in candle result")
            rows = result["list"]
            newest_seen = hi
            for row in rows:
                close_at = int(row[0]) + step
                close = Decimal(row[4])
                if lo <= int(row[0]) < hi and close_at <= hi and close.is_finite() and close > 0:
                    yield (
                        "funding_research_candle",
                        f"{symbol}:{category}:{candle}:{interval}",
                        close_at,
                        {
                            "close": str(close),
                            "closeTimeMs": close_at,
                            "source": HOST + "/v5/market/" + path,
                        },
                    )
            if len(rows) < 1000:
                return
            hi = min(int(row[0]) for row in rows)
            if hi >= newest_seen:
                raise ValueError("candle pagination did not advance")

    def oi(self, symbol, lo, hi):
        cursor = ""
        while True:
            result = self.get(
                "open-interest",
                category="linear",
                symbol=symbol,
                intervalTime="1d",
                startTime=lo,
                endTime=hi,
                limit=200,
                cursor=cursor,
            )
            if result["symbol"] != symbol or result["category"] != "linear":
                raise ValueError("unexpected instrument in open-interest result")
            for row in result["list"]:
                size = Decimal(row["openInterest"])
                if size.is_finite() and size >= 0:
                    yield ("funding_research_oi", symbol, int(row["timestamp"]), row)
            next_cursor = result.get("nextPageCursor")
            if not next_cursor:
                return
            if next_cursor == cursor:
                raise ValueError("repeating open-interest cursor")
            cursor = next_cursor

    def settlements(self, symbol, hi, *, older=False):
        while hi >= FIRST:
            result = self.get(
                "funding/history", category="linear", symbol=symbol, limit=200, endTime=hi
            )
            rows = result["list"]
            for row in rows:
                stamp = int(row["fundingRateTimestamp"])
                if row["symbol"] != symbol or stamp > hi:
                    raise ValueError("unexpected instrument or time in funding history")
                yield settlement(symbol, stamp, row["fundingRate"])
            if not older or len(rows) < 200:
                return
            next_end = min(int(row["fundingRateTimestamp"]) for row in rows) - 1
            if next_end >= hi:
                raise ValueError("settlement pagination did not advance")
            hi = next_end


def settlement(symbol, stamp, rate):
    rate = Decimal(rate)
    if not rate.is_finite():
        raise ValueError("non-finite settlement rate")
    return (
        "funding_settlement",
        symbol,
        stamp,
        {
            "kind": "funding_settlement",
            "payload": {
                "symbol": symbol,
                "fundingRateTimestamp": str(stamp),
                "fundingRate": str(rate),
            },
            "source": HOST + "/v5/market/funding/history",
        },
    )


def import_archive(path, now_ms):
    folder = Path(path)
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    if metadata["source"] != HOST + "/v5/market/funding/history":
        raise ValueError("unexpected funding archive source")
    observed_ms = int(datetime.fromisoformat(metadata["observed_at_utc"]).timestamp() * 1000)
    with (folder / "settlements.csv").open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            symbol = row["symbol"]
            stamp = int(datetime.fromisoformat(row["settlement_utc"]).timestamp() * 1000)
            if (
                symbol in metadata["symbols"]
                and symbol.removesuffix("USDT") in FUNDING_RESEARCH_SYMBOLS
                and stamp <= min(observed_ms, now_ms)
            ):
                yield settlement(symbol, stamp, row["funding_rate"])


def write(rows):
    with connection() as db:
        db.executemany(
            "INSERT OR IGNORE INTO research_strategy_projection VALUES (?,?,?,?)",
            [
                (kind, entity, stamp, json.dumps(payload, separators=(",", ":")))
                for kind, entity, stamp, payload in rows
            ],
        )
        return db.total_changes


def seed_tickers(bybit, now, symbols, *, single_symbol=None):
    params = {"symbol": single_symbol + "USDT"} if single_symbol else {}
    tickers = bybit.get("tickers", category="linear", **params)["list"]
    rows = []
    with connection() as db:
        for ticker in tickers:
            symbol = ticker["symbol"]
            if symbol.removesuffix("USDT") in symbols and ticker.get(
                "fundingRate"
            ):
                payload = json.dumps(
                    {
                        "receivedAt": now.isoformat(),
                        "payload": ticker,
                        "source": HOST + "/v5/market/tickers",
                    },
                    separators=(",", ":"),
                )
                db.execute(
                    "INSERT INTO research_strategy_projection VALUES ('funding_latest',?,0,?) "
                    "ON CONFLICT(kind,entity,at_ms) DO UPDATE "
                    "SET payload_json=excluded.payload_json "
                    "WHERE json_extract(payload_json,'$.receivedAt') < ?",
                    (symbol, payload, now.isoformat()),
                )
                rows.append(symbol)
    return len(rows)


def oldest_five_minute(bybit, symbol, categories, hi):
    streams = [(category, "trade") for category in categories]
    if "spot" in categories:
        streams.append(("linear", "index"))
    ok = True
    for category, candle in streams:
        entity = f"{symbol}:{category}:{candle}:5"
        with read_only_connection() as db:
            current = db.execute(
                "SELECT MIN(at_ms) FROM research_strategy_projection "
                "WHERE kind='funding_research_candle' AND entity=?",
                (entity,),
            ).fetchone()[0]
        inserted = 0
        earliest = current
        try:
            native = bybit.candles(symbol, category, candle, "5", FIRST, current or hi)
            while batch := list(islice(native, 12_000)):
                inserted += write(batch)
                earliest = batch[-1][2]
                if inserted and inserted % 120_000 < len(batch):
                    print(f"{entity} {inserted} inserted through {earliest}", flush=True)
        except (httpx.HTTPError, ValueError, KeyError) as error:
            ok = False
            print(json.dumps({"entity": entity, "error": str(error)}), flush=True)
        print(
            json.dumps({"entity": entity, "inserted": inserted, "earliest": earliest}), flush=True
        )
    return ok


def backup_research_db(backup):
    backup = backup.resolve()
    if backup == database_path() or backup.exists():
        raise ValueError("use a new backup path outside the active database")
    backup.parent.mkdir(parents=True, exist_ok=True)
    with read_only_connection() as source, sqlite3.connect(backup) as destination:
        source.backup(destination)
        if destination.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("research backup did not pass quick_check")
    print(f"backup verified: {backup}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--symbol", type=str.upper, choices=sorted(FUNDING_RESEARCH_SYMBOLS))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--settlements-only", action="store_true")
    mode.add_argument("--five-minute-only", action="store_true")
    mode.add_argument("--extend-five-minute", action="store_true")
    mode.add_argument("--extend-open-interest", action="store_true")
    args = parser.parse_args()
    symbols = [args.symbol] if args.symbol else sorted(FUNDING_RESEARCH_SYMBOLS)
    backup_research_db(args.backup)
    now = datetime.now(UTC)
    hi = int(now.timestamp() * 1000)
    if args.archive:
        print(f"archived funding rows added: {write(import_archive(args.archive, hi))}", flush=True)
    with httpx.Client(timeout=15, trust_env=True) as client:
        bybit = Bybit(client)
        params = {"symbol": args.symbol + "USDT"} if args.symbol else {}
        spot = {r["symbol"] for r in bybit.get("instruments-info", category="spot", **params)["list"]}
        if not (args.five_minute_only or args.extend_five_minute or args.extend_open_interest):
            count = seed_tickers(bybit, now, symbols, single_symbol=args.symbol)
            print(f"current funding contracts: {count}", flush=True)

        def collect(base):
            symbol = base + "USDT"
            categories = ["linear", "spot"] if symbol in spot else ["linear"]
            if args.extend_open_interest:
                with read_only_connection() as db:
                    first_candle = db.execute(
                        "SELECT MIN(at_ms) FROM research_strategy_projection "
                        "WHERE kind='funding_research_candle' AND entity=?",
                        (f"{symbol}:linear:trade:D",),
                    ).fetchone()[0]
                    first_oi = db.execute(
                        "SELECT MIN(at_ms) FROM research_strategy_projection "
                        "WHERE kind='funding_research_oi' AND entity=?",
                        (symbol,),
                    ).fetchone()[0]
                try:
                    rows = list(bybit.oi(symbol, (first_candle or FIRST) - DAY_MS, first_oi or hi))
                    print(json.dumps({"entity": symbol, "oiInserted": write(rows)}), flush=True)
                    return True
                except (httpx.HTTPError, ValueError, KeyError) as error:
                    print(json.dumps({"entity": symbol, "error": str(error)}), flush=True)
                    return False
            inserted = {}
            errors = {}
            five_minute_tasks = {
                f"{category}/5": lambda category=category: bybit.candles(
                    symbol, category, "trade", "5", hi - 32 * DAY_MS, hi
                )
                for category in categories
            }
            if symbol in spot:
                five_minute_tasks["index/5"] = lambda: bybit.candles(
                    symbol, "linear", "index", "5", hi - 32 * DAY_MS, hi
                )
            if args.extend_five_minute:
                return oldest_five_minute(bybit, symbol, categories, hi)
            tasks = {
                f"{cat}/{freq}": lambda cat=cat, freq=freq: bybit.candles(
                    symbol, cat, "trade", freq, FIRST if freq == "D" else hi - 32 * DAY_MS, hi
                )
                for cat in categories
                for freq in ("D", "60")
            }
            if symbol in spot:
                tasks["index/D"] = lambda: bybit.candles(symbol, "linear", "index", "D", FIRST, hi)
                tasks["index/60"] = lambda: bybit.candles(
                    symbol, "linear", "index", "60", hi - 32 * DAY_MS, hi
                )
            tasks["OI"] = lambda: bybit.oi(symbol, hi - 90 * DAY_MS, hi)

            if args.five_minute_only:
                tasks = five_minute_tasks
            elif args.settlements_only:
                tasks.clear()
            else:
                tasks.update(five_minute_tasks)
            if not args.five_minute_only:
                tasks["settlements"] = lambda: bybit.settlements(symbol, hi, older=True)
            for name, query in tasks.items():
                try:
                    rows = list(query())
                    inserted[name] = {"source": len(rows), "inserted": write(rows)}
                except (httpx.HTTPError, ValueError, KeyError) as error:
                    errors[name] = str(error)
            print(json.dumps({"symbol": symbol, "rows": inserted, "errors": errors}), flush=True)
            return not errors

        with ThreadPoolExecutor(max_workers=8 if args.extend_five_minute else 4) as workers:
            outcomes = list(workers.map(collect, symbols))
        if not all(outcomes):
            raise SystemExit("partial backfill; see failed sources above")


if __name__ == "__main__":
    main()
