"""Stock research inputs shared with the published market and valuation boards."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.data_audit_calendar import cached_sessions
from app.research_a_share_repository import read_security_item
from app.research_data_schemas import (
    AShareTurnoverStock,
    ResearchModuleResult,
    ResearchSourceMeta,
    ShenwanMembership,
)
from app.research_hk_calendar import hk_last_session

CHINA = ZoneInfo("Asia/Shanghai")


def last_stock_close(hong_kong: bool) -> date | None:
    now = datetime.now(CHINA)
    end = now.date() - timedelta(days=int(now.hour < (16 if hong_kong else 15)))
    if hong_kong:
        return hk_last_session(end)
    days = cached_sessions(end.isoformat())
    return next((date.fromisoformat(d) for d in reversed(days) if d <= end.isoformat()), None)


def _meta(batch, observed: datetime | None, *, hong_kong: bool = False) -> ResearchSourceMeta:
    fetched = datetime.fromisoformat(batch["fetched_at"])
    expected = last_stock_close(hong_kong)
    stale = batch["status"] == "stale" or batch["item"].get("status") == "stale"
    if observed and expected:
        stale |= observed.astimezone(CHINA).date() < expected
    elif datetime.now(UTC) - fetched > timedelta(days=3):
        stale = True
    partial = batch["status"] != "ready" or batch["item"].get("status", "ready") != "ready"
    return ResearchSourceMeta(
        source="平台港股股票池" if hong_kong else batch["source"],
        fetched_at=fetched,
        source_timestamp=observed,
        status="stale" if stale else "partial" if partial or not observed else "ready",
        is_stale=stale,
    )


def stock_quote(code: str) -> ResearchModuleResult | None:
    """Keep the quote's observation time, native currency and percentage units."""
    hk = len(code) == 5
    batch = read_security_item("stock_pool" if hk else "stocks", code)
    if not batch or batch["status"] in {"error", "no_data"}:
        return None
    raw = batch["item"]
    if hk:
        if raw.get("currency") != "HKD" or raw.get("status") in {"error", "no_data"}:
            return None
        quote = {
            "name": raw.get("name"),
            "code": code,
            "currency": "HKD",
            "price": raw.get("price"),
            "changePct": raw["change"] * 100 if raw.get("change") is not None else None,
            "turnoverHkd": raw["amount_yi"] * 10**8 if raw.get("amount_yi") is not None else None,
            "marketCapHkd": raw["mcap_yi"] * 10**8 if raw.get("mcap_yi") is not None else None,
            "peTtm": raw.get("pe_ttm"),
            "pb": raw.get("pb"),
        }
        observed = datetime.fromisoformat(raw["observed_at"]) if raw.get("observed_at") else None
    else:
        item = AShareTurnoverStock.model_validate(raw)
        if item.currency != "CNY":
            return None
        quote = {
            "name": item.security_name,
            "code": code,
            "currency": item.currency,
            "price": item.price,
            "changePct": item.return_pct,
            "turnoverYuan": item.turnover_yuan,
            "turnoverPct": item.turnover_pct,
            "marketCapYuan": item.market_cap_yuan,
            "peTtm": item.pe_ttm,
            "pb": item.pb,
        }
        observed = item.observed_at
    price = Decimal(str(quote["price"])) if quote["price"] is not None else None
    if price is None or not price.is_finite() or price <= 0:
        return None
    quote["price"] = price
    return ResearchModuleResult(meta=_meta(batch, observed, hong_kong=hk), data=quote)


def stock_industry(code: str) -> ResearchModuleResult | None:
    batch = read_security_item("memberships", code)
    if not batch or batch["status"] in {"error", "no_data"}:
        return None
    row = ShenwanMembership.model_validate(batch["item"])
    day = batch["observed_at"]
    observed = datetime.fromisoformat(day[:10] + "T15:00:00+08:00") if day else None
    if observed and (
        row.effective_from > observed.date()
        or (row.effective_to and row.effective_to < observed.date())
    ):
        return None
    return ResearchModuleResult(meta=_meta(batch, observed), data=row.model_dump(by_alias=True))
