from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
from pydantic import Field, ValidationError, field_validator

from app.research_data_schemas import ResearchApiModel
from app.research_equity_catalog import US_EXTRA_SYMBOLS
from app.research_local_data import read_local_json
from app.research_market_close_sources import (
    CMC_CLOSE,
    ICE_CLOSE,
    ICE_PRODUCTS,
    cmc_day_close,
    fetch_bcom,
    ice_contract_close,
)
from app.research_provider_errors import ResearchProviderError

MarketDetailStatus = Literal["ready", "partial", "degraded", "stale", "no_data", "error"]
YAHOO_UTC_MINUTE_CLOSE = "yahoo_utc_2359_minute_close"


class MarketDetailRow(ResearchApiModel):
    id: str
    name: str
    symbol: str
    status: MarketDetailStatus
    unit: str
    change_unit: Literal["percent", "basis_points", "absolute"]
    frequency: str
    timezone: str
    observation_date: str | None = None
    as_of: str | None = None
    source: str
    source_url: str | None = None
    methodology_version: str
    quality_flags: list[str] = Field(default_factory=list)
    close: Decimal | None = None
    # Yahoo's daily volume is optional and is only populated for a matching
    # completed close candle. It is never an exchange-wide volume proxy.
    closed_volume: Decimal | None = None
    closed_volume_date: str | None = None
    volume_average20: Decimal | None = None
    volume_20_total: Decimal | None = None
    change_1d: Decimal | None = None
    change_1w: Decimal | None = None
    change_1m: Decimal | None = None
    change_qtd: Decimal | None = None
    change_ytd: Decimal | None = None
    change_1y: Decimal | None = None
    high_52w: Decimal | None = None
    distance_52w_high: Decimal | None = None
    spark_30d: list[Decimal] = Field(default_factory=list)
    spark_90d: list[Decimal] = Field(default_factory=list)
    spark_360d: list[Decimal] = Field(default_factory=list)
    signals: dict[str, str | None] = Field(default_factory=dict)
    sample_size: int | None = None
    expected_sample_size: int | None = None
    currency: str | None = None
    price_kind: Literal["intraday", "close", "observation"] = "observation"
    history: list[dict[str, str]] = Field(default_factory=list)


class MarketDetailResponse(ResearchApiModel):
    schema_version: Literal["1.0"] = "1.0"
    market_id: str
    status: MarketDetailStatus
    as_of: str | None = None
    retrieved_at: datetime | None = None
    rows: list[MarketDetailRow] = Field(default_factory=list)

    @classmethod
    def from_snapshot(cls, document: dict) -> MarketDetailResponse:
        """A discontinued Yahoo quote is not a temporarily missing quote."""
        snapshot = cls.model_validate(document)
        if snapshot.market_id == "crypto":
            snapshot.rows = [
                row
                for row in snapshot.rows
                if row.source != "Yahoo Finance"
                or row.id in CRYPTO_YAHOO_SYMBOLS
                or row.id in CRYPTO_DERIVED
            ]
        return snapshot

    def for_table(self) -> MarketDetailResponse:
        """Keep quotes, provenance and sparklines without unused full histories."""
        return self.model_copy(
            update={"rows": [row.model_copy(update={"history": []}) for row in self.rows]}
        )

    @field_validator("retrieved_at")
    @classmethod
    def require_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("market detail timestamps must include a timezone")
        return value


class MarketDetailProvider:
    """Read versioned market-detail artifacts without inventing missing values."""

    def __init__(self, *, timeout_seconds: float, user_agent: str) -> None:
        self._timeout_seconds = timeout_seconds
        self._user_agent = user_agent
        self._last_known_good: dict[str, MarketDetailResponse] = {}
        self._snapshot_revisions: dict[str, tuple] = {}
        self._snapshot_locks: dict[str, asyncio.Lock] = {}

    def _read_snapshot(self, market_id: str) -> MarketDetailResponse:
        from app.config import get_settings
        from app.research_a_share_repository import read_dataset, read_dataset_metadata

        dataset = f"market_detail_{market_id}"
        metadata = read_dataset_metadata(dataset)
        if metadata is None:
            self._snapshot_revisions.pop(market_id, None)
            self._last_known_good.pop(market_id, None)
            return MarketDetailResponse(market_id=market_id, status="no_data")
        revision = (str(get_settings().database_path), *metadata.values())
        contract = self._last_known_good.get(market_id)
        if contract is None or self._snapshot_revisions.get(market_id) != revision:
            document = read_dataset(dataset)
            if document is None:
                return MarketDetailResponse(market_id=market_id, status="no_data")
            try:
                contract = MarketDetailResponse.from_snapshot(document)
            except ValidationError as exc:
                raise ResearchProviderError("market_detail_invalid_snapshot") from exc
            if contract.market_id != market_id:
                raise ResearchProviderError("market_detail_schema_mismatch")
            self._last_known_good[market_id] = contract
            self._snapshot_revisions[market_id] = revision
        if contract.rows and (
            contract.retrieved_at is None
            or datetime.now(UTC) - contract.retrieved_at > timedelta(hours=1)
        ):
            contract.status = "stale"
            for row in contract.rows:
                if row.status not in {"no_data", "error"}:
                    row.status = "stale"
        return contract

    async def get(self, market_id: str) -> MarketDetailResponse:
        if market_id in MARKET_SYMBOLS:
            lock = self._snapshot_locks.setdefault(market_id, asyncio.Lock())
            async with lock:
                return await asyncio.to_thread(self._read_snapshot, market_id)
        if market_id != "macro":
            raise ResearchProviderError("market_detail_not_enabled")
        try:
            document = read_local_json(f"public/v1/{market_id}/market-detail.json")
            if document.get("schemaVersion") != "1.0" or document.get("marketId") != market_id:
                raise ResearchProviderError("market_detail_schema_mismatch")
            contract = MarketDetailResponse.model_validate(document)
            if contract.status == "ready" and not contract.rows:
                raise ResearchProviderError("market_detail_ready_without_rows")
            if contract.status in {"ready", "partial", "stale"} and contract.rows:
                self._last_known_good[market_id] = contract.model_copy(deep=True)
            return contract
        except Exception as exc:
            cached = self._last_known_good.get(market_id)
            if cached is not None:
                stale = cached.model_copy(deep=True)
                stale.status = "stale"
                return stale
            if isinstance(exc, ResearchProviderError):
                raise
            raise ResearchProviderError(f"market_detail_unavailable:{type(exc).__name__}") from exc

    async def _get_live_market_detail(
        self,
        market_id: str,
        *,
        previous: MarketDetailResponse | None = None,
        shared_charts: dict[str, dict | None] | None = None,
    ) -> MarketDetailResponse:
        yahoo_symbols = MARKET_SYMBOLS[market_id]
        previous_rows = {row.id: row for row in previous.rows} if previous else {}
        semaphore = asyncio.Semaphore(6)
        async with httpx.AsyncClient(timeout=self._timeout_seconds, trust_env=True) as client:

            async def fetch(row_id: str, symbol: str):
                async with semaphore:
                    if market_id == "gold" and symbol in {"AU0", "AG0", "LC0"}:
                        return await _fetch_sina_futures(client, row_id, symbol)
                    if market_id == "gold" and row_id == "gold-bcom-row":
                        return await fetch_bcom(
                            client, self._user_agent, previous_rows.get(row_id), datetime.now(UTC)
                        )
                    if market_id == "global" and row_id == "global-rsx":
                        from app.research_source_moex import fetch_imoex

                        return await fetch_imoex(client, self._user_agent)
                    return await self._fetch_yahoo_history(
                        client,
                        row_id,
                        symbol,
                        previous=previous_rows.get(row_id),
                        shared_charts=shared_charts,
                    )

            results = await asyncio.gather(
                *(fetch(row_id, symbol) for row_id, symbol in yahoo_symbols.items()),
                return_exceptions=True,
            )
        series: dict[str, list[tuple[str, Decimal]]] = {}
        timezones: dict[str, str] = {}
        quote_meta: dict[str, dict] = {}
        for result in results:
            if isinstance(result, BaseException):
                continue
            row_id, points, source_timezone, metadata = result
            timezones[row_id] = source_timezone
            quote_meta[row_id] = metadata
            if points:
                series[row_id] = points
        derived = (
            GOLD_DERIVED if market_id == "gold" else CRYPTO_DERIVED if market_id == "crypto" else {}
        )
        for row_id, (numerator, denominator) in derived.items():
            ratio = _ratio_series(series.get(numerator, []), series.get(denominator, []))
            if ratio:
                series[row_id] = ratio
                timezones[row_id] = timezones.get(numerator, "UTC")
        rows = [_market_row(row_id, points) for row_id, points in series.items() if points]
        for row in rows:
            row.timezone = timezones.get(row.id, "UTC")
            metadata = quote_meta.get(row.id, {})
            if market_id == "us" and row.name == row.id and metadata.get("name"):
                row.name = metadata["name"]
            row.quality_flags.extend(metadata.get("quote_quality_flags", []))
            row.currency = metadata.get("currency")
            row.price_kind = metadata.get("price_kind", "observation")
            row.closed_volume = metadata.get("closed_volume")
            row.closed_volume_date = metadata.get("closed_volume_date")
            row.volume_average20 = metadata.get("volume_average20")
            row.volume_20_total = metadata.get("volume_20_total")
            row.as_of = metadata.get("as_of") or row.as_of
            if ICE_CLOSE in row.quality_flags:
                contract = metadata["close_details"][row.observation_date]["contract"]
                row.source_url = f"https://finance.yahoo.com/quote/{contract}/history/"
            if metadata.get("source"):
                row.source = metadata["source"]
                row.source_url = metadata["source_url"]
                row.name = metadata["name"]
                row.unit = metadata["unit"]
                row.quality_flags.extend(metadata.get("quality_flags", []))
            if row.price_kind == "intraday":
                row.quality_flags.append("unfinished_daily_bar")
            # Date-labelled returns must not include an unfinished session.
            today = datetime.now(ZoneInfo(row.timezone)).date().isoformat()
            symbol = yahoo_symbols.get(row.id, "")
            history_limit = research_history_limit(market_id, row.id, symbol)
            if history_limit:
                recovered = metadata.get("minute_close_dates", ())
                close_details = metadata.get("close_details", {})
                closed = completed_market_history(series[row.id], today, metadata)
                row.history = [
                    {
                        "date": day,
                        "value": str(value),
                        **({"closeSource": YAHOO_UTC_MINUTE_CLOSE} if day in recovered else {}),
                        **close_details.get(day, {}),
                    }
                    for day, value in closed
                ][-history_limit:]
            if any(
                flag in row.quality_flags
                for flag in ("latest_utc_daily_close_missing", "native_futures_daily_close_missing")
            ):
                row.status = "partial"
            row.symbol = metadata.get("symbol") or yahoo_symbols.get(row.id, row.id).replace(
                "%5E", "^"
            )
            if row.symbol.startswith("^"):
                row.unit = "index"
            if row.id in GOLD_DERIVED or row.id in CRYPTO_DERIVED:
                row.unit = "ratio"
            futures_label = (
                FUTURES_LABELS.get(row.id)
                or COMMODITY_INDUSTRY_FUTURES.get(row.id, (None, None))[1]
            )
            if futures_label:
                row.name = futures_label
                row.quality_flags.append("continuous_futures_not_spot")
            if row.observation_date and date.fromisoformat(row.observation_date) < datetime.now(
                UTC
            ).date() - timedelta(days=7):
                row.status = "stale"
                row.quality_flags.append("old_source_observation")
        if market_id == "crypto":
            rows.extend(await asyncio.to_thread(_crypto_cap_rows))
        if market_id == "us":
            rows.extend(await asyncio.to_thread(_cboe_rows))
        rows.extend(_breadth_rows(market_id, series))
        if not rows:
            raise ResearchProviderError("market_detail_no_live_rows")
        now = datetime.now(UTC)
        return MarketDetailResponse(
            market_id=market_id,
            status="partial"
            if len(series) < len(yahoo_symbols) + len(derived)
            or (
                market_id == "us" and not {"us-dspx", "us-cor1m"}.issubset({row.id for row in rows})
            )
            or any(row.status != "ready" for row in rows)
            else "ready",
            as_of=max(row.observation_date or "" for row in rows),
            retrieved_at=now,
            rows=[row for row in rows if not row.id.endswith("-source")],
        )

    async def _fetch_yahoo_history(
        self,
        client: httpx.AsyncClient,
        row_id: str,
        symbol: str,
        *,
        full_history: bool = False,
        previous: MarketDetailRow | None = None,
        shared_charts: dict[str, dict | None] | None = None,
    ) -> tuple[str, list[tuple[str, Decimal]], str, dict]:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        batch = None if full_history else shared_charts
        result = batch.get(symbol) if batch else None
        if result is None:
            response = await client.get(
                url,
                params=(
                    {
                        "period1": 0,
                        "period2": int(datetime.now(UTC).timestamp()),
                        "interval": "1d",
                        "events": "history",
                    }
                    if full_history
                    else {"range": "2y", "interval": "1d", "events": "history"}
                ),
                headers={"User-Agent": self._user_agent},
            )
            response.raise_for_status()
            result = ((response.json().get("chart") or {}).get("result") or [None])[0] or {}
            if batch and symbol in batch and result.get("timestamp"):
                batch[symbol] = result
        timestamps = result.get("timestamp") or []
        quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []
        meta = result.get("meta") or {}
        timezone = ZoneInfo(meta.get("exchangeTimezoneName") or "UTC")
        points: dict[str, Decimal] = {}
        for timestamp, close in zip(timestamps, closes, strict=False):
            if close is None:
                continue
            value = Decimal(str(close))
            if not value.is_finite():
                continue
            points[datetime.fromtimestamp(timestamp, tz=timezone).date().isoformat()] = value
        volume_points: dict[str, Decimal] = {}
        for timestamp, volume in zip(timestamps, volumes, strict=False):
            if volume is None:
                continue
            try:
                value = Decimal(str(volume))
            except Exception:
                continue
            if value.is_finite() and value > 0:
                day = datetime.fromtimestamp(timestamp, tz=timezone).date().isoformat()
                volume_points[day] = value
        # Yahoo can publish the regular-session close quote before populating
        # its final daily candle. Admit that native quote only at the matching
        # completed session boundary, never a last intraday/after-hours price.
        quote_flags = []
        # Spot pairs can be rounded to zero by a daily feed. Leave an explicit gap
        # and keep the rejected source values in backfill provenance, never as returns.
        rejected_spot_closes = {}
        if symbol.endswith("-USD"):
            rejected_spot_closes = {day: str(value) for day, value in points.items() if value <= 0}
            for day in rejected_spot_closes:
                del points[day]
            if rejected_spot_closes:
                quote_flags.append("nonpositive_usd_spot_close")
        regular_end = ((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end")
        quote_time = meta.get("regularMarketTime")
        if (
            timestamps
            and quote_time
            and regular_end
            and meta.get("instrumentType") != "CRYPTOCURRENCY"
            and regular_end <= datetime.now(UTC).timestamp()
            and regular_end <= quote_time <= regular_end + 60
        ):
            quote_day = datetime.fromtimestamp(quote_time, tz=timezone).date().isoformat()
            candle_day = datetime.fromtimestamp(timestamps[-1], tz=timezone).date().isoformat()
            if quote_day == candle_day and quote_day not in points:
                close_quote = (
                    Decimal(str(meta.get("regularMarketPrice")))
                    if meta.get("regularMarketPrice") is not None
                    else None
                )
                if close_quote is not None and close_quote.is_finite() and close_quote > 0:
                    points[quote_day] = close_quote
                    quote_flags.append("daily_close_from_regular_session_close_quote")
        now = datetime.now(timezone)
        minute_close_dates: set[str] = set()
        close_details: dict[str, dict[str, str]] = {}
        prior = (
            previous.history
            if previous and previous.symbol == symbol and previous.source == "Yahoo Finance"
            else []
        )
        if (
            row_id in CRYPTO_YAHOO_SYMBOLS
            and meta.get("instrumentType") == "CRYPTOCURRENCY"
            and timezone.key == "UTC"
            and points
        ):
            midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
            latest_closed = (midnight.date() - timedelta(days=1)).isoformat()
            earliest = min(points)
            if latest_closed not in points:
                close = await self._fetch_yahoo_utc_day_end(client, url, symbol, midnight)
                if close is not None:
                    points[latest_closed] = close
                    minute_close_dates.add(latest_closed)
                else:
                    close = await cmc_day_close(
                        client, self._user_agent, symbol, meta, midnight, points
                    )
                    if close is not None:
                        points[latest_closed] = close
                        close_details[latest_closed] = {"closeSource": CMC_CLOSE}
            for point in prior:
                day = point["date"]
                if earliest <= day <= latest_closed and day not in points:
                    source = point.get("closeSource")
                    if source == YAHOO_UTC_MINUTE_CLOSE:
                        points[day] = Decimal(point["value"])
                        minute_close_dates.add(day)
                    elif source == CMC_CLOSE:
                        points[day] = Decimal(point["value"])
                        close_details[day] = {"closeSource": CMC_CLOSE}
            if latest_closed not in points:
                quote_flags.append("latest_utc_daily_close_missing")
            if close_details:
                quote_flags.append(CMC_CLOSE)
            if minute_close_dates:
                quote_flags.append(YAHOO_UTC_MINUTE_CLOSE)
        if symbol in ICE_PRODUCTS and points:
            if (
                meta.get("symbol") != symbol
                or meta.get("instrumentType") != "FUTURE"
                or meta.get("exchangeName") != "NYB"
                or meta.get("dataGranularity") != "1d"
                or meta.get("currency") != ICE_PRODUCTS[symbol][1]
                or timezone.key != "America/New_York"
            ):
                raise ResearchProviderError("ice_series_identity_mismatch")
            # A dated contract is evidence only for the day we saw it selected.
            last = max(points)
            for point in prior:
                day = point["date"]
                if (
                    day < last
                    and day not in points
                    and point.get("closeSource") == ICE_CLOSE
                    and point.get("contract")
                ):
                    points[day] = Decimal(point["value"])
                    close_details[day] = {"closeSource": ICE_CLOSE, "contract": point["contract"]}
        ordered = sorted(points.items())
        today = now.date().isoformat()
        latest_day = ordered[-1][0] if ordered else None
        regular_end = ((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("end")
        open_bar = latest_day == today and (
            meta.get("instrumentType") == "CRYPTOCURRENCY"
            or regular_end is None
            or datetime.now(UTC).timestamp() < regular_end
        )
        native_futures_close = None
        if (
            latest_day
            and symbol.endswith("=F")
            and (GOLD_YAHOO_SYMBOLS.get(row_id) == symbol or symbol in ICE_PRODUCTS)
            and meta.get("instrumentType") == "FUTURE"
            and meta.get("dataGranularity") == "1d"
            and timezone.key == "America/New_York"
        ):
            # Yahoo labels the native daily bar at NY midnight and can append
            # the next session's live quote with the same local calendar date.
            midnight = datetime.fromisoformat(latest_day).replace(tzinfo=timezone)
            daily_stamp = int(midnight.timestamp())
            has_live_tail = bool(
                timestamps
                and quote_time is not None
                and timestamps[-1] == quote_time
                and quote_time > daily_stamp
            )
            if symbol in ICE_PRODUCTS and timestamps and timestamps[-1] != daily_stamp:
                if timestamps[-1] != quote_time:
                    raise ResearchProviderError("ice_quote_time_mismatch")
            open_bar = open_bar or has_live_tail
            # 18:00 ET is after the regular close of the tracked US commodity
            # sessions. The chart's placeholder 23:59 ET is not a trading close.
            if latest_day < today or (now.weekday() < 5 and now.hour >= 18):
                if daily_stamp in timestamps:
                    index = timestamps.index(daily_stamp)
                    if index < len(closes) and closes[index] is not None:
                        close = Decimal(str(closes[index]))
                        if close.is_finite():
                            native_futures_close = (latest_day, close)
                            open_bar = has_live_tail
                            volume_points.pop(latest_day, None)
                            if index < len(volumes) and volumes[index] is not None:
                                volume = Decimal(str(volumes[index]))
                                if volume.is_finite() and volume > 0:
                                    volume_points[latest_day] = volume
                if native_futures_close is None and has_live_tail:
                    match = await ice_contract_close(
                        client, self._user_agent, symbol, meta, latest_day
                    )
                    if match is None:
                        quote_flags.append("native_futures_daily_close_missing")
                    else:
                        contract, close = match
                        native_futures_close = (latest_day, close)
                        ordered[-1] = native_futures_close
                        open_bar = False
                        quote_time = None
                        volume_points.pop(latest_day, None)
                        close_details[latest_day] = {"closeSource": ICE_CLOSE, "contract": contract}
                        quote_flags.append(ICE_CLOSE)
        as_of = datetime.fromtimestamp(quote_time, tz=timezone).isoformat() if quote_time else None
        if as_of and as_of[:10] != latest_day:
            as_of = None
        metadata = {
            "price_kind": "intraday" if open_bar else "close",
            "native_futures_close": native_futures_close,
        }
        completed = [day for day, _ in completed_market_history(ordered, today, metadata)]
        closed_volume = volume_points.get(completed[-1]) if completed else None
        # Use the twenty preceding closes. A missing volume cannot pull an older
        # trading day into the denominator or promote yesterday's volume to today.
        prior_volumes = [volume_points[day] for day in completed[-21:-1] if day in volume_points]
        volume_average20 = (
            sum(prior_volumes, Decimal("0")) / Decimal("20") if len(prior_volumes) == 20 else None
        )
        return (
            row_id,
            ordered,
            timezone.key,
            {
                "currency": meta.get("currency"),
                "name": meta.get("longName") or meta.get("shortName"),
                "as_of": as_of,
                **metadata,
                "quote_quality_flags": quote_flags,
                "rejected_spot_closes": rejected_spot_closes,
                "minute_close_dates": minute_close_dates,
                "close_details": close_details,
                "closed_volume": closed_volume,
                "closed_volume_date": completed[-1] if closed_volume is not None else None,
                "volume_average20": volume_average20,
                "volume_20_total": (
                    sum(prior_volumes, Decimal("0")) if len(prior_volumes) == 20 else None
                ),
            },
        )

    async def _fetch_yahoo_utc_day_end(
        self, client: httpx.AsyncClient, url: str, symbol: str, midnight: datetime
    ) -> Decimal | None:
        end = int(midnight.timestamp())
        final_minute = end - 60
        try:
            response = await client.get(
                url,
                params={
                    "period1": final_minute,
                    "period2": end,
                    "interval": "1m",
                    "events": "history",
                },
                headers={"User-Agent": self._user_agent},
            )
            response.raise_for_status()
            result = response.json()["chart"]["result"][0]
            meta = result["meta"]
            if (
                meta.get("symbol") != symbol
                or meta.get("exchangeTimezoneName") != "UTC"
                or meta.get("dataGranularity") != "1m"
            ):
                return None
            closes = result["indicators"]["quote"][0]["close"]
            for timestamp, close in zip(result["timestamp"], closes, strict=False):
                if timestamp == final_minute and close is not None:
                    value = Decimal(str(close))
                    if value.is_finite() and value > 0:
                        return value
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, ArithmeticError):
            # The day remains missing if the exact closing bar cannot be verified.
            return None
        return None


def completed_market_history(
    points: list[tuple[str, Decimal]], today: str, metadata: dict
) -> list[tuple[str, Decimal]]:
    if not points:
        return []
    history = [(day, value) for day, value in points[:-1] if day < today]
    day, value = points[-1]
    kind = metadata.get("price_kind")
    if native_close := metadata.get("native_futures_close"):
        history.append(native_close)
    elif kind != "intraday" and (day < today or (day == today and kind == "close")):
        history.append((day, value))
    return history


GOLD_YAHOO_SYMBOLS = {
    "gold-xau-row": "GC=F",
    "gold-gld-row": "GLD",
    "gold-slv-row": "SI=F",
    "gold-gdx-row": "GDX",
    "gold-gdxj-row": "GDXJ",
    "gold-copper-row": "HG=F",
    "gold-plat-row": "PL=F",
    "gold-pall-row": "PA=F",
    "gold-bcom-row": "BCOM",
    "gold-spgsci-row": "%5ESPGSCI",
    "gold-wti-row": "CL=F",
    "gold-brent-row": "BZ=F",
    "gold-gas-row": "NG=F",
}

GOLD_YAHOO_SYMBOLS.update(
    {
        "gold-au1": "AU0",
        "gold-ag1": "AG0",
        "gold-ltc1": "LC0",
        "gold-zijin": "601899.SS",
        "gold-luoyang": "603993.SS",
        "gold-tongling": "000630.SZ",
        "gold-spy-source": "SPY",
    }
)
GOLD_DERIVED = {
    "gold-ratio-xaucopper": ("gold-xau-row", "gold-copper-row"),
    "gold-ratio-xauoil": ("gold-xau-row", "gold-wti-row"),
    "gold-ratio-xauspy": ("gold-xau-row", "gold-spy-source"),
    "gold-ratio-gdxxau": ("gold-gdx-row", "gold-xau-row"),
    "gold-ratio-row": ("gold-xau-row", "gold-slv-row"),
}

FUTURES_LABELS = {
    "gold-xau-row": "黄金期货（连续合约）",
    "gold-slv-row": "白银期货（连续合约）",
    "gold-copper-row": "铜期货（连续合约）",
    "gold-plat-row": "铂金期货（连续合约）",
    "gold-pall-row": "钯金期货（连续合约）",
    "gold-wti-row": "WTI 期货（连续合约）",
    "gold-brent-row": "布伦特期货（连续合约）",
    "gold-gas-row": "天然气期货（连续合约）",
}

COMMODITY_INDUSTRY_FUTURES = {
    "gold-aluminum": ("ALI=F", "铝期货（连续合约）"),
    "gold-gasoline": ("RB=F", "RBOB 汽油期货（连续合约）"),
    "gold-corn": ("ZC=F", "玉米期货（连续合约）"),
    "gold-wheat": ("ZW=F", "小麦期货（连续合约）"),
    "gold-soybeans": ("ZS=F", "大豆期货（连续合约）"),
    "gold-coffee": ("KC=F", "咖啡期货（连续合约）"),
    "gold-sugar": ("SB=F", "原糖期货（连续合约）"),
    "gold-cocoa": ("CC=F", "可可期货（连续合约）"),
    "gold-cotton": ("CT=F", "棉花期货（连续合约）"),
}
GOLD_YAHOO_SYMBOLS.update({key: symbol for key, (symbol, _) in COMMODITY_INDUSTRY_FUTURES.items()})

CRYPTO_YAHOO_SYMBOLS = {
    "crypto-btc-row": "BTC-USD",
    "crypto-ibit-row": "IBIT",
    "crypto-eth-row": "ETH-USD",
    "crypto-sol-row": "SOL-USD",
    "crypto-bnb-row": "BNB-USD",
    "crypto-xrp-row": "XRP-USD",
    "crypto-doge-row": "DOGE-USD",
    "crypto-hype-row": "HYPE32196-USD",
    "crypto-mstr-row": "MSTR",
    "crypto-crcl-row": "CRCL",
    "crypto-coin-row": "COIN",
    "crypto-bmnr-row": "BMNR",
    "crypto-hood-row": "HOOD",
    "crypto-usdc-row": "USDC-USD",
}

CRYPTO_YAHOO_SYMBOLS.update(
    {
        f"crypto-{coin.lower()}usd": f"{coin}-USD"
        for coin in ["AAVE", "UNI", "HUMA", "ONDO", "PLUME", "SUI", "NEAR", "USDT"]
    }
)
CRYPTO_YAHOO_SYMBOLS.update(
    {
        "crypto-uniusd": "UNI7083-USD",
        "crypto-suiusd": "SUI20947-USD",
    }
)
CRYPTO_YAHOO_SYMBOLS.update({"crypto-xau-source": "GC=F", "crypto-spy-source": "SPY"})
CRYPTO_YAHOO_SYMBOLS.update(
    {
        "crypto-xlmusd": "XLM-USD",
        "crypto-avaxusd": "AVAX-USD",
        "crypto-adausd": "ADA-USD",
        "crypto-arbusd": "ARB11841-USD",
        "crypto-opusd": "OP-USD",
        "crypto-linkusd": "LINK-USD",
        "crypto-pythusd": "PYTH-USD",
        "crypto-morphousd": "MORPHO34104-USD",
        "crypto-shibusd": "SHIB-USD",
        "crypto-bonkusd": "BONK-USD",
        "crypto-wifusd": "WIF-USD",
    }
)


def research_history_limit(market_id: str, row_id: str, symbol: str) -> int:
    if market_id == "gold" and (row_id in FUTURES_LABELS or row_id in COMMODITY_INDUSTRY_FUTURES):
        return 520
    if market_id == "crypto" and symbol.endswith("-USD"):
        return 730
    if row_id == "gold-bcom-row":
        return 320
    if market_id == "us" or row_id in {"gold-gld-row", "global-rsx"}:
        return 260
    return 0


CRYPTO_DERIVED = {
    "crypto-ratio-mstrbtc": ("crypto-mstr-row", "crypto-btc-row"),
    "crypto-ratio-crclbtc": ("crypto-crcl-row", "crypto-btc-row"),
    "crypto-ratio-coinbtc": ("crypto-coin-row", "crypto-btc-row"),
    "crypto-ratio-ethbtc": ("crypto-eth-row", "crypto-btc-row"),
    "crypto-ratio-btcxau": ("crypto-btc-row", "crypto-xau-source"),
    "crypto-ratio-btcspy": ("crypto-btc-row", "crypto-spy-source"),
    "crypto-ratio-ethsol": ("crypto-eth-row", "crypto-sol-row"),
}


US_RETIRED_SYMBOLS = frozenset({"AVB", "EA", "EQR"})

US_YAHOO_SYMBOLS = {
    f"us-{symbol.lower()}": symbol
    for symbol in (
        "SPY DIA IWM MDY MAGS COST JNK MOAT VNQ XLB XLC XLE XLF XLI XLK XLP XLRE XLU XLV "
        "XLY SOXX ITA SCHD IBB ARKK BOTZ CLOU AAPL NVDA TSLA AMZN GOOGL META MSFT PLTR "
        "SNDK AMD BAC MU TSM QQQ GDX"
    ).split()
}
US_YAHOO_SYMBOLS.update({"us-ndx": "^NDX", "us-dji": "^DJI", "us-vix": "^VIX", "us-move": "^MOVE"})
for _symbol in US_EXTRA_SYMBOLS:
    if _symbol not in US_RETIRED_SYMBOLS and _symbol not in US_YAHOO_SYMBOLS.values():
        US_YAHOO_SYMBOLS[f"us-{_symbol.lower().lstrip('^')}"] = _symbol
GLOBAL_YAHOO_SYMBOLS = {
    f"global-{symbol.lower()}": symbol
    for symbol in (
        "EWA EWC EWQ EWG EWH EWI EWJ EWN EWS EWP EWL EWU ARGT EWZ ECH MCHI INDA EIDO "
        "EWM EWW EPHE EPOL EZA EWY EWT THD TUR VNM EFA EEM IEMG VEA VWO VIGI AIA"
    ).split()
}
MARKET_SYMBOLS = {
    "gold": GOLD_YAHOO_SYMBOLS,
    "crypto": CRYPTO_YAHOO_SYMBOLS,
    "us": US_YAHOO_SYMBOLS,
    # Retain the catalogue identity for saved user layouts; the instrument is IMOEX.
    "global": {**GLOBAL_YAHOO_SYMBOLS, "global-rsx": "IMOEX"},
}

# Fixed research pools; never presented as whole-market or S&P 500 breadth.
BREADTH_POOLS = {
    "gold": tuple(FUTURES_LABELS),
    "crypto": tuple(
        f"crypto-{symbol}-row" for symbol in ("btc", "eth", "sol", "bnb", "xrp", "doge", "hype")
    ),
}


def _cboe_rows() -> list[MarketDetailRow]:
    rows = []
    for symbol in ("DSPX", "COR1M"):
        try:
            document = read_local_json(f"public/v1/macro/series/{symbol.lower()}.json")
            if document.get("seriesId") != symbol.lower():
                raise ValueError("Cboe series identity mismatch")
            points = [
                (item["date"], Decimal(str(item["value"])))
                for item in document["observations"]
                if item["value"] is not None
            ]
            if not points or any(not value.is_finite() for _, value in points):
                raise ValueError("invalid Cboe values")
            if [day for day, _ in points] != sorted({day for day, _ in points}):
                raise ValueError("unordered or duplicate Cboe dates")
            row = _market_row(f"us-{symbol.lower()}", points)
            row.symbol, row.name, row.unit = symbol, f"Cboe {symbol}", "index"
            row.source, row.source_url = document["source"], document["sourceUrl"]
            row.timezone, row.frequency = document["timezone"], document["frequency"]
            row.status = document["status"]
            row.quality_flags = list(document.get("qualityFlags", []))
            retrieved = datetime.fromisoformat(document["retrievedAt"].replace("Z", "+00:00"))
            if retrieved.tzinfo is None:
                raise ValueError("Cboe retrieval timestamp lacks timezone")
            if datetime.now(UTC) - retrieved > timedelta(days=1) or date.fromisoformat(
                points[-1][0]
            ) < datetime.now(UTC).date() - timedelta(days=7):
                row.status = "stale"
                row.quality_flags.append("stale_source_artifact")
            rows.append(row)
        except (ResearchProviderError, ValueError, KeyError, TypeError, OSError):
            # The refresh layer preserves this symbol's last good row as stale.
            continue
    return rows


def _breadth_rows(
    market_id: str, series: dict[str, list[tuple[str, Decimal]]]
) -> list[MarketDetailRow]:
    pool = BREADTH_POOLS.get(market_id, ())
    timezone_name = "UTC" if market_id == "crypto" else "America/New_York"
    today = datetime.now(ZoneInfo(timezone_name)).date().isoformat()
    # A day must have ended in the source timezone. Do not mix an open daily
    # bar into participation while the research table still shows live quotes.
    available = [[point for point in series.get(key, []) if point[0] < today] for key in pool]
    available = [points for points in available if points]
    if not available:
        return []
    observed = max(points[-1][0] for points in available)
    rows = []
    for window in (20, 50, 200):
        eligible = [
            points for points in available if points[-1][0] == observed and len(points) >= window
        ]
        above = sum(
            points[-1][1] > sum((value for _, value in points[-window:]), Decimal(0)) / window
            for points in eligible
        )
        value = Decimal(above) * 100 / len(eligible) if eligible else None
        status = "ready" if len(eligible) == len(pool) else "partial" if eligible else "no_data"
        if eligible and date.fromisoformat(observed) < datetime.now(UTC).date() - timedelta(days=7):
            status = "stale"
        rows.append(
            MarketDetailRow(
                id=f"{market_id}-b{window}",
                name=f"{window}日参与度",
                symbol=f"BREADTH{window}",
                status=status,
                unit="percent",
                change_unit="absolute",
                frequency="daily",
                timezone=timezone_name,
                observation_date=observed,
                as_of=observed,
                source="Yahoo Finance / Platform research pool",
                source_url="https://finance.yahoo.com/",
                methodology_version="fixed-pool-same-date-sma-v1",
                close=value,
                sample_size=len(eligible),
                expected_sample_size=len(pool),
                quality_flags=[
                    "fixed_pool:" + ",".join(pool),
                    "strictly_above_sma",
                    "same_observation_date_only",
                    "completed_source_calendar_dates_only",
                ]
                + (["incomplete_sample"] if len(eligible) != len(pool) else []),
            )
        )
    return rows


def _ratio_series(
    numerator: list[tuple[str, Decimal]], denominator: list[tuple[str, Decimal]]
) -> list[tuple[str, Decimal]]:
    denominator_by_date = dict(denominator)
    return [
        (date, value / denominator_by_date[date])
        for date, value in numerator
        if date in denominator_by_date and denominator_by_date[date] != 0
    ]


def moving_average_signals(closes: list[Decimal]) -> dict[str, str | None]:
    latest = closes[-1] if closes else None
    averages = {
        days: sum(closes[-days:], Decimal(0)) / days if len(closes) >= days else None
        for days in (10, 20, 50, 200)
    }

    def direction(left: Decimal | None, right: Decimal | None) -> str | None:
        if left is None or right is None:
            return None
        return "▲" if left > right else "▼" if left < right else "—"

    signals = {f"d{days}": direction(latest, average) for days, average in averages.items()}
    signals.update(
        {
            "x2050": direction(averages[20], averages[50]),
            "x50200": direction(averages[50], averages[200]),
        }
    )
    return signals


def market_spark_360d(points: list[tuple[date, Decimal]]) -> list[Decimal]:
    if not points:
        return []
    cutoff = points[-1][0] - timedelta(days=359)
    if points[0][0] > cutoff:
        return []
    return [value for day, value in points if day >= cutoff]


def _market_row(row_id: str, points: list[tuple[str, Decimal]]) -> MarketDetailRow:
    latest_date, latest = points[-1]
    parsed_points = [(date.fromisoformat(point_date), value) for point_date, value in points]
    latest_day = parsed_points[-1][0]
    trailing_year = [
        value
        for point_date, value in parsed_points
        if point_date >= latest_day - timedelta(days=366)
    ]
    high = max(trailing_year) if parsed_points[0][0] <= latest_day - timedelta(days=365) else None
    quarter_month = ((latest_day.month - 1) // 3) * 3 + 1
    signals = moving_average_signals([value for _, value in points])
    return MarketDetailRow(
        id=row_id,
        name=row_id,
        symbol=row_id,
        status="ready",
        unit="price",
        change_unit="percent",
        frequency="daily",
        timezone="UTC",
        observation_date=latest_date,
        as_of=latest_date,
        source="Yahoo Finance",
        source_url="https://finance.yahoo.com/",
        methodology_version="market-detail-observation-v3",
        quality_flags=["price_return_excludes_distributions"],
        close=latest,
        change_1d=_change_from_previous(parsed_points),
        change_1w=_change_from_cutoff(parsed_points, latest_day - timedelta(days=7)),
        change_1m=_change_from_cutoff(parsed_points, latest_day - timedelta(days=30)),
        change_qtd=_change_from_period_start(
            parsed_points, date(latest_day.year, quarter_month, 1)
        ),
        change_ytd=_change_from_period_start(parsed_points, date(latest_day.year, 1, 1)),
        change_1y=_change_from_cutoff(parsed_points, latest_day - timedelta(days=365)),
        high_52w=high,
        distance_52w_high=(latest / high - 1) * Decimal("100") if high else None,
        spark_30d=[value for _, value in points[-30:]],
        spark_90d=[value for _, value in points[-90:]],
        spark_360d=market_spark_360d(parsed_points),
        signals=signals,
    )


def _percent_change(latest: Decimal, baseline: Decimal | None) -> Decimal | None:
    if baseline is None or baseline == 0:
        return None
    return (latest / baseline - 1) * Decimal("100")


def _change_from_previous(points: list[tuple[date, Decimal]]) -> Decimal | None:
    if len(points) < 2:
        return None
    return _percent_change(points[-1][1], points[-2][1])


def _change_from_cutoff(points: list[tuple[date, Decimal]], cutoff: date) -> Decimal | None:
    baseline = next((value for point_date, value in reversed(points) if point_date <= cutoff), None)
    return _percent_change(points[-1][1], baseline)


def _change_from_period_start(
    points: list[tuple[date, Decimal]], period_start: date
) -> Decimal | None:
    baseline = next(
        (value for point_date, value in reversed(points) if point_date < period_start), None
    )
    return _percent_change(points[-1][1], baseline)


def _crypto_cap_rows():
    """CoinGecko public global snapshot; preserve native update time and collected history."""
    import requests

    from app.research_a_share_repository import read_dataset

    try:
        response = requests.get("https://api.coingecko.com/api/v3/global", timeout=25)
        response.raise_for_status()
        data = response.json()["data"]
        total = Decimal(str(data["total_market_cap"]["usd"]))
        shares = data["market_cap_percentage"]
        btc = Decimal(str(shares["btc"]))
        eth = Decimal(str(shares["eth"]))
        metrics = {
            "crypto-total": total,
            "crypto-total2": total * (100 - btc) / 100,
            "crypto-total3": total * (100 - btc - eth) / 100,
            "crypto-btcd": btc,
            "crypto-usdtd": Decimal(str(shares["usdt"])),
            "crypto-othersd": 100
            - sum(Decimal(str(v)) for v in sorted(shares.values(), reverse=True)[:10]),
        }
        timestamp = datetime.fromtimestamp(data["updated_at"], UTC)
        day = timestamp.date().isoformat()
        prior = {
            row["id"]: row for row in (read_dataset("market_detail_crypto") or {}).get("rows", [])
        }
        result = []
        for sid, value in metrics.items():
            history = {
                r["date"]: Decimal(r["value"]) for r in prior.get(sid, {}).get("history", [])
            }
            history[day] = value
            row = _market_row(sid, sorted(history.items()))
            row.source = "CoinGecko"
            row.source_url = "https://www.coingecko.com/en/global-charts"
            row.symbol = sid.removeprefix("crypto-").upper()
            row.currency = "USD" if "total" in sid else None
            row.unit = "price" if "total" in sid else "percent"
            row.price_kind = "intraday"
            row.as_of = timestamp.isoformat()
            row.history = [{"date": d, "value": str(v)} for d, v in sorted(history.items())][-360:]
            row.quality_flags = [
                "coingecko_coverage_not_tradingview_index",
                "history_since_first_collection",
            ]
            result.append(row)
        return result
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Public crypto capitalization refresh failed")
        return []


async def _fetch_sina_futures(client, row_id, symbol):
    import json

    url = f"https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_{symbol}=/InnerFuturesNewService.getDailyKLine"
    response = await client.get(
        url, params={"symbol": symbol}, headers={"User-Agent": "Mozilla/5.0"}
    )
    response.raise_for_status()
    text = response.text
    rows = json.loads(text[text.index("[") : text.rindex("]") + 1])
    points = sorted(
        {
            str(r["d"]): Decimal(str(r["c"]))
            for r in rows
            if r.get("c") is not None
            and str(r["d"]) <= datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        }.items()
    )
    if not points or any(not v.is_finite() or v <= 0 for _, v in points):
        raise ValueError("invalid Sina futures history")
    name, unit, tv = {
        "AU0": ("沪金主力连续", "cny_per_gram", "AU1!"),
        "AG0": ("沪银主力连续", "cny_per_kg", "AG1!"),
        "LC0": ("碳酸锂主力连续", "cny_per_tonne", "LC1!"),
    }[symbol]
    return (
        row_id,
        points,
        "Asia/Shanghai",
        {
            "source": "Sina Finance",
            "source_url": str(response.url),
            "name": name,
            "unit": unit,
            "currency": "CNY",
            "symbol": tv,
            "price_kind": "close",
            "as_of": points[-1][0],
            "quality_flags": ["source_native_continuous_contract", "continuous_futures_not_spot"],
        },
    )
