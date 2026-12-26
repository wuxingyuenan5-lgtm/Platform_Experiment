"""Observed five-minute aggregates; no invented ticks, gap filling or leg extrema subtraction."""

from decimal import Decimal, InvalidOperation
from threading import RLock
from typing import Any

SAMPLE_MS = 300_000


class MinuteHistory:
    def __init__(self):
        self.lock = RLock()
        self.buckets = {}
        self.latest = {}
        self.first_bucket = None

    def observe(self, stream, at_ms, source_ms, bid, ask, quality=()):
        with self.lock:
            bucket = at_ms // SAMPLE_MS * SAMPLE_MS
            if self.first_bucket is None:
                self.first_bucket = bucket
            try:
                bid, ask = Decimal(str(bid)), Decimal(str(ask))
                if not bid.is_finite() or not ask.is_finite() or bid <= 0 or ask < bid:
                    raise ValueError("invalid quote")
            except (ValueError, InvalidOperation):
                self.latest.pop(stream, None)
                return
            flags = list(quality)
            if ask - bid > bid * Decimal("0.05"):
                flags.append("wide_spread")
            quote = dict(at=at_ms, source=source_ms, bid=bid, ask=ask, quality=flags)
            self.latest[stream] = quote
            for pair, left, right in (
                ("funding-btc", "bybit:spot:BTCUSDT", "bybit:linear:BTCUSDT"),
                ("cross-gold", "bybit:linear:XAUTUSDT", "mt5:XAUUSD"),
            ):
                if (
                    stream not in (left, right)
                    or left not in self.latest
                    or right not in self.latest
                ):
                    continue
                a, b = self.latest[left], self.latest[right]
                if min(a["at"], b["at"]) < bucket:
                    continue
                flags = set(a["quality"] + b["quality"])
                ages = [at_ms - q["at"] for q in (a, b)]
                if min(ages) < 0 or max(ages) > 2000:
                    continue  # Never turn stale legs into an observed spread.
                self._add(
                    "spread_minute",
                    pair,
                    bucket,
                    at_ms,
                    {
                        "buySpread": a["ask"] - b["bid"],
                        "sellSpread": a["bid"] - b["ask"],
                        "midSpread": (a["bid"] + a["ask"] - b["bid"] - b["ask"]) / 2,
                    },
                    flags,
                )

    def _add(self, kind, entity, bucket, at, values, flags):
        key = (kind, entity, bucket)
        row = self.buckets.setdefault(
            key,
            dict(
                kind=kind,
                entity=entity,
                bucketStartMs=bucket,
                intervalMs=SAMPLE_MS,
                count=0,
                firstObservedMs=at,
                lastObservedMs=at,
                maxGapMs=0,
                quality=set(),
                values={},
                coverage="observed_updates_only",
            ),
        )
        row["maxGapMs"] = max(row["maxGapMs"], at - row["lastObservedMs"])
        row["lastObservedMs"] = at
        row["count"] += 1
        row["lastQuality"] = sorted(flags)
        row["quality"].update(flags)
        if bucket == self.first_bucket:
            row["quality"].add("collector_partial_bucket")
        for metric, value in values.items():
            ohlc = row["values"].setdefault(
                metric, dict(open=value, high=value, low=value, close=value)
            )
            ohlc.update(high=max(ohlc["high"], value), low=min(ohlc["low"], value), close=value)

    def flush(self, now_ms, emit):
        with self.lock:
            for key in sorted(self.buckets):
                row = self.buckets[key]
                if row["bucketStartMs"] + SAMPLE_MS + 2000 > now_ms:
                    continue
                result: dict[str, Any] = dict(
                    row,
                    quality=sorted(row["quality"]),
                    values={
                        metric: {field: str(value) for field, value in ohlc.items()}
                        for metric, ohlc in row["values"].items()
                    },
                )
                result["maxGapMs"] = max(
                    row["maxGapMs"],
                    row["firstObservedMs"] - row["bucketStartMs"],
                    row["bucketStartMs"] + SAMPLE_MS - row["lastObservedMs"],
                )
                if row["entity"] == "funding-btc":
                    result["basisDefinition"] = "funding-spot-minus-perpetual.v1"
                if result["maxGapMs"] > 2000:
                    result["quality"] = sorted(set(result["quality"] + ["observation_gap"]))
                if emit(result) is False:
                    return
                del self.buckets[key]
