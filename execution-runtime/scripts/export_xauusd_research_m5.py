"""Recover local native five-minute XAUUSD+ bid closes from historical ticks."""

import argparse
import csv
import math
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import MetaTrader5 as mt5
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings

SYMBOL = "XAUUSD+"
STEP = 300


def native_seconds(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None or int(parsed.timestamp()) % STEP:
        raise ValueError("native timestamps must have a timezone and align to five minutes")
    return int(parsed.timestamp())


def closed_bids(start, end):
    data = mt5.copy_ticks_range(
        SYMBOL,
        datetime.fromtimestamp(start, UTC),
        datetime.fromtimestamp(end, UTC),
        mt5.COPY_TICKS_INFO,
    )
    if data is None:
        raise RuntimeError(f"MT5 historical tick read failed with code {mt5.last_error()[0]}")
    stamps, bid = data["time_msc"], data["bid"]
    valid = (stamps >= start * 1000) & (stamps < end * 1000) & np.isfinite(bid) & (bid > 0)
    times, prices = stamps[valid], bid[valid]
    if not len(times):
        return {}
    if (times[1:] < times[:-1]).any():
        order = np.argsort(times, kind="stable")
        times, prices = times[order], prices[order]
    buckets = times // (STEP * 1000) * STEP
    ends = np.flatnonzero(np.r_[buckets[:-1] != buckets[1:], True])
    return {int(buckets[at]): str(float(prices[at])) for at in ends}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-start", type=native_seconds, required=True)
    parser.add_argument("--native-end", type=native_seconds, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0 < args.native_end - args.native_start <= 100 * 86_400:
        raise ValueError("select at most a 100-day native UTC-encoded interval")
    settings = get_settings()
    path = settings.mt5_terminal_for_account(settings.mt5_primary_account_id)
    if settings.live_write_enabled or not path or not mt5.initialize(path=path, timeout=6000):
        raise RuntimeError("owned read-only MT5 terminal unavailable")
    try:
        info = mt5.account_info()
        if not info or info.server != "Bybit-Live-2" or not mt5.symbol_info(SYMBOL):
            raise RuntimeError("unexpected server or contract")
        args.output.mkdir(parents=True, exist_ok=True)
        for day in range(args.native_start // 86_400 * 86_400, args.native_end, 86_400):
            tag = datetime.fromtimestamp(day, UTC).date().isoformat()
            final = args.output / f"{tag}.csv"
            if final.exists():
                continue
            left, right = max(day, args.native_start), min(day + 86_400, args.native_end)
            control = mt5.copy_rates_range(
                SYMBOL,
                mt5.TIMEFRAME_M15,
                datetime.fromtimestamp(left, UTC),
                datetime.fromtimestamp(right - 1, UTC),
            )
            if control is None:
                # The native weekend has no bars; no synthetic samples are emitted.
                if datetime.fromtimestamp(day, UTC).weekday() < 5:
                    raise RuntimeError(f"native history controls unavailable on {tag}")
                control = ()
            closes = {}
            if len(control):
                for stamp in range(left, right, 6 * 3600):
                    closes.update(closed_bids(stamp, min(stamp + 6 * 3600, right)))
            matched = []
            for bar in control:
                start = int(bar["time"])
                if not left <= start or start + 900 > right:
                    continue
                eligible = [
                    closes[stamp] for stamp in range(start, start + 900, STEP) if stamp in closes
                ]
                if eligible:
                    matched.append(abs(float(eligible[-1]) - float(bar["close"])))
            if len(control) >= 10 and (
                len(matched) < len(control) * 0.9
                or sum(error <= 1 for error in matched) < len(matched) * 0.90
            ):
                print(f"{tag} source controls unmatched: {len(matched)}/{len(control)}", flush=True)
                continue
            temp = final.with_suffix(".pending")
            with temp.open("w", newline="", encoding="utf-8") as handle:
                out = csv.writer(handle)
                out.writerow(("native_open_seconds", "close"))
                out.writerows(sorted(closes.items()))
                handle.flush()
                os.fsync(handle.fileno())
            temp.replace(final)
            within = sum(math.isfinite(error) and error <= 1 for error in matched)
            print(
                f"{tag}: {len(closes)} closes, checked {within}/{len(matched)} M15 controls",
                flush=True,
            )
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
