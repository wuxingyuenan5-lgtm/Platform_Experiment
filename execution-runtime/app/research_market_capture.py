"""Lifecycle-owned public capture; fixed MT5 account reads use the existing Worker."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from time import monotonic
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from app.cross_spread_schedule import resolve_mt5_session_state
from app.market_spool import MarketSpool
from app.research_clock import quote_time_quality
from app.research_minute import SAMPLE_MS, MinuteHistory


def next_slot(now, period, offset):
    return (int(now - offset) // period + 1) * period + offset


class ResearchCapture:
    def __init__(self, settings, gateway):
        self.settings, self.gateway = settings, gateway
        self.spool = None
        self.stop_event = threading.Event()
        self.threads = []
        self.error = None
        self.source_health = {}
        self.bybit_clock = None
        self.mt5_clock = None
        self._bybit_last_received: dict[str, float] = {}
        self._sample_lock = threading.Lock()
        self._sampled_at: dict[str, float] = {}
        self._research_tickers: dict[str, dict] = {}
        self._mt5_fee_bucket = -1
        self.minute_history = MinuteHistory()
        self._mt5_minute_seen = set()
        self._funding_due = {}

    def start(self):
        if not self.settings.research_capture_enabled:
            return
        if self.gateway.name != "bybit_mt5":
            self.error = "real_market_gateway_required"
            return
        try:
            self.spool = MarketSpool(
                Path(self.settings.research_spool_path),
                max_bytes=self.settings.research_spool_max_bytes,
                min_free_bytes=self.settings.research_min_free_bytes,
            )
            schedule = self.spool.root / "funding-schedule.json"
            if schedule.exists():
                self._funding_due = json.loads(schedule.read_text())
            self.spool.start()
        except Exception as exc:
            self.error = str(exc)
            return
        for target in (
            self._bybit,
            self._minutes,
            self._mt5,
            self._rates,
            self._scan,
            self._clock,
            self._mt5_clock,
            self._prices,
            self._daily_review,
        ):
            t = threading.Thread(target=target, name="research-" + target.__name__, daemon=True)
            t.start()
            self.threads.append(t)

    def _minutes(self):
        while not self.stop_event.wait(1):
            spool = self.spool
            if spool and not spool.error:
                emit = spool.capture
                self.minute_history.flush(
                    int(datetime.now(UTC).timestamp() * 1000),
                    lambda row, emit=emit: emit(
                        row["kind"],
                        row["entity"],
                        "fixed_account_worker"
                        if row["entity"] in {"mt5:XAUUSD", "cross-gold"}
                        else "public",
                        row,
                        source_layer="observed_5m_aggregate",
                        quality=row["quality"],
                    ),
                )

    def _quality(self, stream, scope, reason):
        self.source_health[stream] = {
            "status": "gap",
            "reason": reason,
            "at": datetime.now(UTC).isoformat(),
        }
        if self.spool:
            self.spool.capture("quality", stream, scope, {"reason": reason}, quality=["source_gap"])

    def _capture_bybit(self, kind, stream, scope, payload, **kwargs):
        # SDK callbacks execute on socket threads; only accepted raw events advance health.
        assert self.spool
        topic = payload.get("topic", "")
        if kind == "bybit_message" and topic:
            with self._sample_lock:
                now = monotonic()
                bucket = int(datetime.now(UTC).timestamp()) // 60
                if topic.startswith("tickers."):
                    previous = self._research_tickers.get(stream, {})
                    ticker = {} if payload.get("type") == "snapshot" else dict(previous)
                    ticker.update(payload.get("data", {}))
                    self._research_tickers[stream] = ticker
                    payload = dict(
                        payload,
                        type="snapshot",
                        data={
                            k: v
                            for k, v in ticker.items()
                            if k in {"symbol", "fundingRate", "markPrice", "nextFundingTime"}
                        },
                        samplingIntervalMs=60000,
                    )
                    kwargs["source_layer"] = "sampled_funding_indication_1m"
                elif topic.startswith("orderbook.1.") and payload.get("type") == "snapshot":
                    data = payload.get("data", {})
                    bids, asks = data.get("b", []), data.get("a", [])
                    if not bids or not asks:
                        self._quality(":".join(stream.split(":")[:2]), scope, "empty_top_quote")
                        return False
                    category = ":".join(stream.split(":")[:2])
                    self.minute_history.observe(
                        category + ":" + topic.rsplit(".", 1)[-1],
                        int(datetime.now(UTC).timestamp() * 1000),
                        kwargs.get("source_ms"),
                        bids[0][0],
                        asks[0][0],
                        quote_time_quality(self.bybit_clock, kwargs.get("source_ms")),
                    )
                    # The best bid/ask only lives in memory for the next paired observation.
                    self._bybit_last_received[category] = now
                    self.source_health[category] = {
                        "status": "receiving",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                    }
                    return True
                else:
                    # Never persist an unexpected depth/delta as a complete sampled quote.
                    self._quality(
                        ":".join(stream.split(":")[:2]), scope, "unsupported_research_feed"
                    )
                    return False
                # Native and receive timestamps remain the actual observation times.
                if self._sampled_at.get(stream) == bucket:
                    self._bybit_last_received[":".join(stream.split(":")[:2])] = now
                    return False
                self._sampled_at[stream] = bucket
        accepted = self.spool.capture(
            kind, stream, scope, payload, source_clock=self.bybit_clock, **kwargs
        )
        if accepted:
            self.source_health[stream] = {
                "status": "received" if kind == "bybit_message" else "gap",
                "lastReceivedAt": datetime.now(UTC).isoformat(),
                "sourceTimeMs": str(kwargs["source_ms"])
                if kwargs.get("source_ms") is not None
                else None,
                "reason": payload.get("reason") if kind == "quality" else None,
            }
        if accepted and kind == "bybit_message":
            category = ":".join(stream.split(":")[:2])
            self._bybit_last_received[category] = monotonic()
            self.source_health[category] = {
                "status": "receiving",
                "lastReceivedAt": datetime.now(UTC).isoformat(),
            }
        return accepted

    def _clock(self):
        assert self.spool
        account = self.settings.research_bybit_account_id
        while not self.stop_event.is_set() and not self.spool.error:
            delay = 60
            try:
                from app.research_clock import sample_clock

                client = self.gateway.bybit._connections.client(account)
                evidence = sample_clock(client)
                evidence["collectorSessionId"] = self.spool.session
                accepted = self.spool.capture(
                    "clock_calibration",
                    "bybit:clock",
                    "public",
                    evidence,
                    source_layer="rest_clock_interval",
                )
                if accepted:
                    self.bybit_clock = evidence | {"eventId": f"{self.spool.session}:{accepted}"}
                    self.source_health["bybit:clock"] = {
                        "status": "interval_measured",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                        **self.bybit_clock,
                    }
            except Exception as exc:
                from app.research_clock import conservative_utc_now

                if conservative_utc_now(self.bybit_clock) is None:
                    reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                    self._quality("bybit:clock", "public", reason)
                    delay = 5
            self.stop_event.wait(delay)

    def _bybit(self):
        assert self.spool
        # Exactly three distinct subscriptions. XAUT linear is shared by consumers.
        owner = self.gateway.bybit._connections
        delay = 2
        last_start = monotonic()
        while not self.stop_event.is_set() and not self.spool.error:
            try:
                now = monotonic()
                stale = [
                    category
                    for category in ("bybit:linear", "bybit:spot")
                    if now - max(last_start, self._bybit_last_received.get(category, 0)) > 120
                ]
                if stale:
                    for category in stale:
                        self._quality(category, "public", "research_stream_stale")
                restarted = owner.start_research_streams(
                    self._capture_bybit, force_reconnect=bool(stale)
                )
                if restarted:
                    last_start = monotonic()
                    self.source_health["bybit"] = {"status": "subscriptions_started"}
                delay = 2
                self.stop_event.wait(15)
            except Exception as exc:
                self._quality("bybit", "public", type(exc).__name__)
                self.stop_event.wait(delay)
                delay = min(30, delay * 2)

    def _mt5_clock(self):
        from app.research_clock import Mt5ObservedClock, conservative_utc_now

        calibration = Mt5ObservedClock()
        account = self.settings.mt5_primary_account_id
        if not account or account not in self.settings.mt5_accounts:
            return
        while not self.stop_event.is_set():
            try:
                if self.settings.live_write_enabled:
                    self.stop_event.wait(2)
                    continue
                quote = self.gateway.get_market_quote(account_id=account, symbol="XAUUSD")
                reference = conservative_utc_now(self.bybit_clock)
                if reference is not None and quote.source_as_of is not None:
                    previous_clock = self.mt5_clock
                    self.mt5_clock = calibration.observe(
                        int(quote.source_as_of.timestamp() * 1000),
                        int(reference.timestamp() * 1000),
                        account,
                        quote.symbol,
                    )
                    if self.mt5_clock and self.spool:
                        self.mt5_clock["collectorSessionId"] = self.spool.session
                        if (
                            previous_clock
                            and previous_clock.get("nativeUtcOffsetMs")
                            == self.mt5_clock["nativeUtcOffsetMs"]
                            and "queryOffsetMs" in previous_clock
                        ):
                            self.mt5_clock["queryOffsetMs"] = previous_clock["queryOffsetMs"]
                        if "queryOffsetMs" not in self.mt5_clock:
                            offset = int(self.mt5_clock["nativeUtcOffsetMs"])
                            for query_offset in (0, offset):
                                end = reference + timedelta(milliseconds=query_offset)
                                probe = self.gateway.get_research_ticks(
                                    account_id=account,
                                    symbol="XAUUSD",
                                    start=end - timedelta(seconds=10),
                                    end=end,
                                    historical=True,
                                )
                                if any(
                                    abs(
                                        int(t["time_msc"])
                                        - offset
                                        - int(reference.timestamp() * 1000)
                                    )
                                    < 10000
                                    for t in probe.get("ticks", [])
                                ):
                                    self.mt5_clock["queryOffsetMs"] = query_offset
                                    break
                            self.source_health["mt5:clock_query"] = {
                                "status": "received"
                                if "queryOffsetMs" in self.mt5_clock
                                else "empty_range",
                                "queryOffsetMs": self.mt5_clock.get("queryOffsetMs"),
                                "lastReceivedAt": datetime.now(UTC).isoformat(),
                            }
                    self.source_health["mt5:clock"] = {
                        "status": "interval_measured" if self.mt5_clock else "calibrating",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                        "evidence": self.mt5_clock,
                    }
            except Exception as exc:
                self.source_health["mt5:clock"] = {"status": "gap", "reason": type(exc).__name__}
            self.stop_event.wait(2 if self.mt5_clock else 1)

    def _mt5(self):
        assert self.spool
        account = self.settings.mt5_primary_account_id
        if not account or account not in self.settings.mt5_accounts:
            self._quality("mt5", "unavailable", "fixed_quote_account_missing")
            return
        scope = "account:" + account
        start = None
        while not self.stop_event.is_set() and not self.spool.error:
            if self.settings.live_write_enabled:
                self._quality("mt5", scope, "research_yielded_to_live_write")
                self.stop_event.wait(1)
                continue
            from app.research_clock import conservative_utc_now

            reference = conservative_utc_now(self.bybit_clock)
            if reference is None:
                self.source_health["mt5"] = {
                    "status": "waiting_utc_reference",
                    "clock": "unverified",
                }
                self.source_health["mt5:XAUUSD"] = dict(self.source_health["mt5"])
                self.stop_event.wait(self.settings.research_mt5_poll_seconds)
                continue
            from app.research_clock import live_mt5_clock

            evidence = live_mt5_clock(self.mt5_clock)
            if evidence is None:
                self.source_health["mt5:XAUUSD"] = {"status": "waiting_native_clock"}
                self.stop_event.wait(1)
                continue
            # No quote history or tick replay. Only current observations can form a spread.
            if start is None or (reference - start).total_seconds() > 5:
                self._mt5_minute_seen.clear()
                start = reference - timedelta(seconds=1)
            end = min(reference, start + timedelta(seconds=10))
            if end <= start:
                self.stop_event.wait(self.settings.research_mt5_poll_seconds)
                continue
            try:
                batch = self.gateway.get_research_ticks(
                    account_id=account,
                    symbol="XAUUSD",
                    start=start + timedelta(milliseconds=int(evidence.get("queryOffsetMs", 0))),
                    end=end + timedelta(milliseconds=int(evidence.get("queryOffsetMs", 0))),
                    historical=True,
                )
                received = datetime.now(UTC).isoformat()
                session = resolve_mt5_session_state(
                    schedule=self.settings.cross_spread_mt5_trading_schedule,
                    timezone=self.settings.cross_spread_mt5_schedule_timezone,
                    guard_minutes=self.settings.cross_spread_auto_exit_guard_minutes,
                    overrides=self.settings.cross_spread_mt5_session_overrides,
                    now=reference,
                )
                self.source_health["mt5"] = {
                    "status": "received" if batch.get("ticks") else "empty_range",
                    "lastReadAt": received,
                    "marketStatus": session.status,
                    "nativeSymbol": batch.get("symbol"),
                    "instrumentId": batch.get("instrumentId"),
                    "lastRangeTickCount": len(batch.get("ticks", [])),
                    "lastRangeSourceTimeMs": max(
                        (int(x["time_msc"]) for x in batch.get("ticks", [])), default=None
                    ),
                    "clock": "observed_utc_consistent",
                    "clockEvidence": evidence,
                }
                self.source_health["mt5:XAUUSD"] = dict(self.source_health["mt5"])
                if batch.get("ticks"):
                    self.source_health["mt5:clock_query"] = {
                        "status": "received",
                        "queryOffsetMs": evidence.get("queryOffsetMs", 0),
                        "lastReceivedAt": received,
                    }
                mode = "backfill" if (reference - start).total_seconds() > 2 else "realtime"
                new_seen = set()
                for tick in batch.get("ticks", []):
                    identity = (tick.get("time_msc"), tick.get("bid"), tick.get("ask"))
                    new_seen.add(identity)
                    if mode != "realtime" or identity in self._mt5_minute_seen:
                        continue
                    self.minute_history.observe(
                        "mt5:XAUUSD",
                        int(datetime.now(UTC).timestamp() * 1000),
                        int(tick["time_msc"]) - int(evidence["nativeUtcOffsetMs"]),
                        tick.get("bid"),
                        tick.get("ask"),
                        quote_time_quality(
                            self.bybit_clock,
                            int(tick["time_msc"]) - int(evidence["nativeUtcOffsetMs"]),
                        ),
                    )
                self._mt5_minute_seen = new_seen
                fee_bucket = int(reference.timestamp() * 1000) // SAMPLE_MS
                if mode == "realtime" and batch.get("ticks") and fee_bucket > self._mt5_fee_bucket:
                    fee = fee_sample(batch, evidence)
                    if fee is not None and self.spool.capture(
                        "mt5_fee_sample",
                        "mt5:XAUUSD",
                        scope,
                        fee,
                        received_at=received,
                        source_layer="inventory_fee_reference_5m",
                    ):
                        self._mt5_fee_bucket = fee_bucket
                start = end - timedelta(milliseconds=2)
            except Exception as exc:
                reason = (
                    "research_yielded_to_account_operations"
                    if str(exc) == "Research yielded to account operations"
                    else type(exc).__name__
                )
                if reason == "research_yielded_to_account_operations":
                    self.source_health["mt5:XAUUSD"] = {
                        "status": "deferred",
                        "reason": reason,
                        "at": datetime.now(UTC).isoformat(),
                        "lastReadAt": self.source_health.get("mt5", {}).get("lastReadAt"),
                    }
                else:
                    self._quality("mt5:XAUUSD", scope, reason)
                self.stop_event.wait(2)
            self.stop_event.wait(self.settings.research_mt5_poll_seconds)

    def _rates(self):
        from app.research_price_history import FUNDING_RESEARCH_SYMBOLS
        from app.research_rate_history import capture_funding_history, capture_hourly_open_interest

        assert self.spool
        account = self.settings.research_bybit_account_id
        if not account or account not in self.settings.bybit_accounts:
            self._quality("bybit:rates", "public", "configured_bybit_owner_required")
            return
        pending = set(FUNDING_RESEARCH_SYMBOLS)
        interest = set(FUNDING_RESEARCH_SYMBOLS)
        borrow_due = True
        hourly = next_slot(time.time(), 3600, 300)
        while not self.stop_event.is_set() and not self.spool.error:
            if time.time() >= hourly:
                pending.update(FUNDING_RESEARCH_SYMBOLS)
                interest.update(FUNDING_RESEARCH_SYMBOLS)
                borrow_due = True
                hourly = next_slot(time.time(), 3600, 300)
            for symbol in sorted(pending):
                if self.stop_event.is_set():
                    return
                key = f"bybit:rates:{symbol}"
                try:
                    client = self.gateway.bybit._connections.client(account)
                    result = capture_funding_history(
                        client,
                        self.spool,
                        symbol,
                        self.settings.research_funding_history_days,
                        expected=self._funding_due.get(symbol, ()),
                    )
                    if result.get("backfill"):
                        self.source_health[key] = {"status": "backfilling"}
                        continue
                    missing = result["missing"]
                    if missing and time.time() * 1000 >= missing[0] + 1800000:
                        self._quality(key, "public", "settlement_overdue")
                        continue
                    self.source_health[key] = {
                        "status": "received",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                        "through": result["through"],
                        "pendingSettlement": missing,
                    }
                    if not missing:
                        pending.remove(symbol)
                except Exception as exc:
                    self._quality(key, "public", type(exc).__name__)
            for symbol in sorted(interest):
                if self.stop_event.is_set():
                    return
                key = f"bybit:open_interest:{symbol}"
                try:
                    client = self.gateway.bybit._connections.client(account)
                    stamp = capture_hourly_open_interest(client, self.spool, symbol)
                    self.source_health[key] = {
                        "status": "received",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                        "through": stamp,
                    }
                    interest.remove(symbol)
                except Exception as exc:
                    self._quality(key, "public", type(exc).__name__)
            if borrow_due:
                try:
                    self._borrow(self.gateway.bybit._connections.client(account))
                    self.source_health["bybit:borrow"] = {
                        "status": "received",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                    }
                    borrow_due = False
                except Exception as exc:
                    self._quality("bybit:borrow", "public", type(exc).__name__)
            delay = max(0, hourly - time.time())
            self.stop_event.wait(min(delay, 300) if pending or interest or borrow_due else delay)

    def _borrow(self, client):
        from app.research_rate_history import capture_borrow_history

        # Public VIP tiers; never include private account borrow balances.
        borrow = client.spot_margin_trade_get_vip_margin_data()
        if borrow.get("retCode") != 0:
            raise ValueError("public borrow profile rejected")
        # Only the public VIP0 USDT profile is consumed by this research module.
        tiers = []
        for tier in borrow.get("result", {}).get("vipCoinList", []):
            if tier.get("vipLevel") in ("No VIP", "VIP 0", "0"):
                tiers.append(
                    dict(
                        tier,
                        list=[r for r in tier.get("list", []) if r.get("currency") == "USDT"],
                    )
                )
        borrow = dict(borrow, result=dict(borrow.get("result", {}), vipCoinList=tiers))
        if not self.spool.capture(
            "borrow_rates",
            "bybit:borrow",
            "public",
            borrow,
            source_layer="public_vip0_usdt_profile",
        ):
            raise OSError("borrow sample refused")
        try:
            capture_borrow_history(client, self.spool)
            self.source_health["bybit:borrow_history"] = {
                "status": "received",
                "lastReceivedAt": datetime.now(UTC).isoformat(),
            }
        except Exception as exc:
            self._quality("bybit:borrow_history", "public", type(exc).__name__)

    def _price_streams(self):
        from app.research_price_history import (
            DAILY_HISTORY_DAYS,
            DAILY_SPOT_STREAMS,
            FUNDING_PAIRED_SYMBOLS,
            FUNDING_RESEARCH_SYMBOLS,
            MARK_SYMBOLS,
        )

        streams = [(c, s, p, "D", DAILY_HISTORY_DAYS) for c, s, p in DAILY_SPOT_STREAMS]
        streams += [("linear", symbol, "trade", "5", 2) for symbol in FUNDING_RESEARCH_SYMBOLS]
        streams += [
            (category, symbol, price, "5", 2)
            for symbol in FUNDING_PAIRED_SYMBOLS
            for category, price in (("spot", "trade"), ("linear", "index"))
        ]
        streams += [("linear", symbol, "mark", "5", 2) for symbol in MARK_SYMBOLS]
        return streams

    def _prices(self):
        from app.research_price_history import capture_prices, exchange_time_ms

        assert self.spool
        due = {stream: 0 for stream in self._price_streams()}
        while not self.stop_event.is_set() and not self.spool.error:
            now = time.time()
            try:
                client = self.gateway.bybit._connections.client(
                    self.settings.research_bybit_account_id
                )
                venue_ms = exchange_time_ms(client)
            except Exception as exc:
                self._quality("bybit:history_clock", "public", type(exc).__name__)
                self.stop_event.wait(30)
                continue
            self.source_health["bybit:history_clock"] = {
                "status": "received",
                "lastReceivedAt": datetime.now(UTC).isoformat(),
            }
            for stream in due:
                if self.stop_event.is_set():
                    return
                if due[stream] > now:
                    continue
                category, symbol, price_type, interval, days = stream
                period = 86400 if interval == "D" else 300
                key = (
                    f"history:{category}:{symbol}:{price_type}" + {"D": ":1d", "5": ":5m"}[interval]
                )
                try:
                    state = capture_prices(
                        client,
                        self.spool,
                        category,
                        symbol,
                        price_type,
                        days,
                        interval=interval,
                        now_ms=venue_ms,
                    )
                    self.source_health[key] = {
                        "status": "up_to_date" if state["complete"] else "backfilling",
                        **state,
                    }
                    due[stream] = next_slot(now, period, 30) if state["complete"] else now + 5
                except Exception as exc:
                    due[stream] = time.time() + 30
                    self._quality(key, "public", type(exc).__name__)
                self.stop_event.wait(0.5)
            self.stop_event.wait(max(0, min(due.values()) - time.time()))

    def _daily_review(self):
        from app.research_price_history import exchange_time_ms, review_previous_day

        assert self.spool
        while not self.stop_event.is_set() and not self.spool.error:
            try:
                client = self.gateway.bybit._connections.client(
                    self.settings.research_bybit_account_id
                )
                venue = exchange_time_ms(client)
                for category, symbol, kind, interval, _ in self._price_streams():
                    if self.stop_event.is_set():
                        return
                    if interval != "D":
                        review_previous_day(
                            client, self.spool, category, symbol, kind, interval, venue
                        )
                        self.stop_event.wait(0.5)
                self.source_health["bybit:daily_review"] = {
                    "status": "received",
                    "lastReceivedAt": datetime.now(UTC).isoformat(),
                }
                self.stop_event.wait(next_slot(time.time(), 86400, 600) - time.time())
            except Exception as exc:
                self._quality("bybit:daily_review", "public", type(exc).__name__)
                self.stop_event.wait(900)

    def _scan(self):
        assert self.spool
        account = self.settings.research_bybit_account_id
        if not account or account not in self.settings.bybit_accounts:
            self._quality("bybit:scan", "public", "configured_bybit_owner_required")
            return
        from app.research_price_history import FUNDING_RESEARCH_SYMBOLS, checkpoint, durable

        catalog = self.spool.root / "spot-catalog.json"
        schedule = self.spool.root / "funding-schedule.json"
        while not self.stop_event.is_set() and not self.spool.error:
            try:
                client = self.gateway.bybit._connections.client(account)
                today = datetime.now(UTC).date().isoformat()
                try:
                    if not catalog.exists() or json.loads(catalog.read_text())["day"] != today:
                        spot = client.get_instruments_info(category="spot")
                        if spot.get("retCode") != 0 or not spot["result"]["list"]:
                            raise ValueError("public catalog rejected")
                        snapshot = project_scan_fields(spot, {"symbol", "status"})
                        durable(
                            self.spool,
                            self.spool.capture(
                                "spot_catalog",
                                "bybit:spot_catalog",
                                "public",
                                snapshot,
                                source_layer="rest_daily_spot_catalog",
                            ),
                        )
                        checkpoint(catalog, {"day": today})
                    self.source_health["bybit:spot_catalog"] = {
                        "status": "received",
                        "lastReceivedAt": datetime.now(UTC).isoformat(),
                        "catalogDay": today,
                    }
                except Exception as exc:
                    self._quality("bybit:spot_catalog", "public", type(exc).__name__)
                tickers = client.get_tickers(category="linear")
                if tickers.get("retCode") != 0 or not tickers["result"]["list"]:
                    raise ValueError("public scan rejected")
                projected = project_scan_fields(
                    tickers,
                    {
                        "symbol",
                        "fundingRate",
                        "markPrice",
                        "nextFundingTime",
                        "fundingIntervalHour",
                    },
                )
                durable(
                    self.spool,
                    self.spool.capture(
                        "market_scan",
                        "bybit:scan",
                        "public",
                        {"linearTickers": projected, "samplingIntervalMs": 60000},
                        source_layer="rest_funding_field_projection_60s",
                    ),
                )
                deadlines = dict(self._funding_due)
                for row in projected["result"]["list"]:
                    symbol = row.get("symbol")
                    if symbol in FUNDING_RESEARCH_SYMBOLS and row.get("nextFundingTime"):
                        due = int(row["nextFundingTime"])
                        deadlines[symbol] = sorted(set(deadlines.get(symbol, [])) | {due})[-3:]
                if deadlines != self._funding_due:
                    checkpoint(schedule, deadlines)
                    self._funding_due = deadlines
                self.source_health["bybit:scan"] = {
                    "status": "received",
                    "lastReceivedAt": datetime.now(UTC).isoformat(),
                    "samplingIntervalMs": 60000,
                }
            except Exception as exc:
                self._quality("bybit:scan", "public", type(exc).__name__)
            self.stop_event.wait(60)

    def status(self):
        if not self.spool:
            return {"status": "disabled", "error": self.error}
        return self.spool.status() | {
            "error": self.error or self.spool.error,
            "sources": dict(self.source_health),
            "borrowHistory": self.source_health.get("bybit:borrow_history", {}).get("status"),
            "quoteSamplingIntervalMs": None,
            "spreadSamplingIntervalMs": SAMPLE_MS,
            "researchDepth": 1,
            "clockCalibration": {
                "bybit": self.bybit_clock,
                "mt5": self.mt5_clock or "unverified",
                "host": "unchanged",
            },
        }

    def close(self):
        self.stop_event.set()
        for thread in self.threads:
            thread.join(timeout=3)
        if self.spool:
            self.spool.close()


def project_scan_fields(response: dict[str, Any], fields: set[str]) -> dict[str, Any]:
    result = response.get("result", {})
    return dict(
        response,
        result=dict(
            result,
            list=[{k: v for k, v in row.items() if k in fields} for row in result.get("list", [])],
        ),
    )


def fee_sample(batch, evidence):
    """Only the mid and contract terms are needed to value a rollover."""
    tick = max(batch["ticks"], key=lambda row: int(row["time_msc"]))
    bid, ask = Decimal(str(tick["bid"])), Decimal(str(tick["ask"]))
    if not (bid.is_finite() and ask.is_finite() and 0 < bid <= ask):
        return None
    fields = (
        "swap_long",
        "swap_short",
        "swap_mode",
        "swap_rollover3days",
        "currency_profit",
        "point",
        "trade_contract_size",
    )
    return {
        "symbol": batch["symbol"],
        "server": batch["server"],
        "specification": {k: v for k, v in batch.get("specification", {}).items() if k in fields},
        "timeConversionVersion": evidence["methodVersion"],
        "nativeClockEvidence": evidence,
        "referencePrice": str((bid + ask) / 2),
        "nativeTimeMs": tick["time_msc"],
    }


def create_research_market_router(capture):
    router = APIRouter(tags=["research-market"])

    @router.get("/v1/market-data/xauusd-daily")
    def xauusd_daily(count: int = Query(default=1500, ge=1, le=2000)):
        account = capture.settings.mt5_primary_account_id
        if (
            capture.settings.live_write_enabled
            or not account
            or account not in capture.settings.mt5_accounts
        ):
            raise HTTPException(503, "fixed MT5 research source unavailable or busy")
        try:
            return capture.gateway.get_research_daily_rates(account_id=account, count=count)
        except Exception as exc:
            raise HTTPException(
                503, f"MT5 daily history unavailable: {type(exc).__name__}"
            ) from exc

    @router.get("/v1/market-data/xauusd-intraday")
    def xauusd_intraday(
        count: int = Query(default=35000, ge=1, le=35000),
        timeframe: Literal["M5", "M30"] = "M30",
        position: int = Query(default=1, ge=1, le=1_000_000),
    ):
        account = capture.settings.mt5_primary_account_id
        if (
            capture.settings.live_write_enabled
            or not account
            or account not in capture.settings.mt5_accounts
        ):
            raise HTTPException(503, "fixed MT5 research source unavailable or busy")
        try:
            if timeframe == "M30" and position == 1:
                return capture.gateway.get_research_intraday_rates(account_id=account, count=count)
            return capture.gateway.get_research_intraday_rates(
                account_id=account,
                count=count,
                timeframe=timeframe,
                position=position,
            )
        except Exception as exc:
            raise HTTPException(
                503, f"MT5 intraday history unavailable: {type(exc).__name__}"
            ) from exc

    @router.get("/v1/market-data/status")
    def status():
        return capture.status()

    @router.get("/v1/market-data/events")
    def events(after: str | None = None, limit: int = Query(default=1000, ge=1, le=5000)):
        if capture.spool is None:
            return {
                "schemaVersion": "market-events.v1",
                "after": after,
                "nextCursor": after,
                "events": [],
                "capture": capture.status(),
            }
        try:
            batch = capture.spool.read(after, limit)
            batch["capture"] = capture.status()
            return batch
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/v1/market-data/archive-ack")
    def archive_ack(receipt: dict, request: Request):
        if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
            raise HTTPException(403, "archive acknowledgement requires local consumer")
        allowed = Path(__file__).resolve().parents[1] / "data" / "market-spool"
        if capture.spool and capture.spool.root.resolve() != allowed:
            raise HTTPException(409, "automatic reclaim is restricted to the active spool")
        if capture.spool is None:
            raise HTTPException(503, "research capture is not running")
        try:
            return capture.spool.acknowledge(receipt["cursor"], receipt["checksum"])
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("/v1/market-data/price-history")
    def price_history(
        symbol: str,
        category: str = "linear",
        priceType: str = "trade",
        startMs: int = Query(..., ge=0),
        endMs: int = Query(..., ge=0),
        limit: int = Query(default=5000, ge=1, le=5000),
    ):
        """Read a bounded closed-candle window through the capture owner.

        This is a read-through for consumers that must not wait behind the
        high-volume event replay.  The runtime still owns the Bybit client;
        the platform persists only its derived read model.
        """
        if category != "linear" or priceType not in {"trade", "mark"}:
            raise HTTPException(400, "only linear trade/mark history is supported")
        symbol = symbol.upper()
        if symbol not in {"BTCUSDT", "XAUTUSDT"} or startMs > endMs:
            raise HTTPException(400, "unsupported price-history window")
        if capture.spool is None:
            raise HTTPException(503, "research capture is not running")
        account = capture.settings.research_bybit_account_id
        try:
            client = capture.gateway.bybit._connections.client(account)
            method = client.get_mark_price_kline if priceType == "mark" else client.get_kline
            rows = []
            from app.research_price_history import CLOSE_GRACE_MS, exchange_time_ms

            last = (exchange_time_ms(client) - CLOSE_GRACE_MS) // SAMPLE_MS * SAMPLE_MS - SAMPLE_MS
            endMs = min(endMs, last)
            cursor = startMs
            while cursor <= endMs and len(rows) < limit:
                response = method(
                    category=category,
                    symbol=symbol,
                    interval="5",
                    start=cursor,
                    end=min(endMs, cursor + 999 * SAMPLE_MS),
                    limit=min(1000, limit - len(rows)),
                )
                if response.get("retCode") != 0:
                    raise RuntimeError("Bybit closed-candle read rejected")
                page = response.get("result", {}).get("list", [])
                if not page:
                    break
                rows.extend(page)
                newest = max(int(item[0]) for item in page if len(item) >= 5)
                next_cursor = newest + SAMPLE_MS
                if next_cursor <= cursor:
                    break
                cursor = next_cursor
            return {
                "symbol": symbol,
                "category": category,
                "priceType": priceType,
                "intervalMs": SAMPLE_MS,
                "rows": rows[:limit],
            }
        except Exception as exc:
            raise HTTPException(503, f"price-history unavailable: {type(exc).__name__}") from exc

    return router
