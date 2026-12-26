from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.auth import Principal, require_permission
from app.config import get_settings
from app.research_a_share_refresh import refresh_a_share_research
from app.research_a_share_repository import (
    read_crowding_market_history,
    read_index_history,
    read_market_amount_page,
    read_refresh_status,
    read_stock_detail,
    read_stock_pool,
    update_stock_pool_membership,
)
from app.research_barker import read_campaigns
from app.research_cn_financing import ETF_GROUPS, broad_etfs, domestic_financing
from app.research_cross_asset import read_cross_asset
from app.research_cumulative_volatility import read_cumulative_volatility
from app.research_data_schemas import (
    AShareDashboardResponse,
    AShareLiveSectorFundFlowResponse,
    AShareMarketTurnoverResponse,
    StockSnapshotResponse,
)
from app.research_equity_observatory import read_equity_observatory
from app.research_etf_observation import (
    read_flow_observation as etf_flow_observation,
)
from app.research_etf_observation import (
    read_observation as etf_observation,
)
from app.research_etf_tracking import catalog as etf_catalog
from app.research_etf_tracking import detail as etf_detail
from app.research_etf_turnover import read_turnover
from app.research_gold import analyst_page, read_gold
from app.research_hk_share_refresh import refresh_hk_share_research
from app.research_macro_calendar import read_macro_calendar
from app.research_macro_narratives import read_macro_narratives
from app.research_mutual_funds import detail as mutual_fund_detail
from app.research_mutual_funds import overview as mutual_fund_overview
from app.research_overseas_refresh import refresh_overseas
from app.research_overseas_repository import (
    read_dataset_health,
    read_etf_flow,
    read_iv_snapshot_history,
    read_iv_snapshot_latest,
    read_latest_observed_at,
    read_latest_series,
)
from app.research_provider_commodity_dashboard import CommodityDashboardProvider
from app.research_provider_crypto_dashboard import CryptoDashboardProvider
from app.research_provider_errors import ResearchProviderError
from app.research_provider_macro import (
    MacroExpectationFeedResponse,
    MacroResearchProvider,
)
from app.research_provider_macro_dashboard import MacroDashboardProvider, MacroDashboardResponse
from app.research_provider_market_detail import MarketDetailProvider, MarketDetailResponse
from app.research_provider_overseas import fetch_deribit_dvol
from app.research_service import (
    ResearchServiceError,
    get_live_a_share_market_turnover,
    get_live_a_share_sector_fund_flow,
    get_persisted_a_share_dashboard,
    get_stock_snapshot,
)
from app.research_watchlist_schemas import ReplaceResearchWatchlistRequest, ResearchWatchlistItem
from app.research_watchlist_service import (
    ResearchWatchlistServiceError,
    get_research_watchlist,
    normalize_stock_code,
    replace_research_watchlist,
)


class StockPoolFocusRequest(BaseModel):
    codes: list[str] = Field(default_factory=list, max_length=200)
    expected_version: int = Field(alias="expectedVersion", ge=0)

    @field_validator("codes")
    @classmethod
    def normalize_codes(cls, values: list[str]) -> list[str]:
        codes = [normalize_stock_code(value) for value in values]
        if any(not code for code in codes):
            raise ValueError("请输入有效的6位A股或5位港股代码")
        return list(dict.fromkeys(codes))


class StockPoolBatchRequest(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=50)

    _normalize_codes = field_validator("codes")(StockPoolFocusRequest.normalize_codes.__func__)


settings = get_settings()
router = APIRouter(prefix=f"{settings.api_prefix}/research", tags=["research"])
ResearchPrincipal = Annotated[Principal, Depends(require_permission("research.read"))]
_macro_expectation_provider = MacroResearchProvider(
    timeout_seconds=20.0,
    user_agent="Platform-API macro-expectations",
)
_market_detail_provider = MarketDetailProvider(
    timeout_seconds=20.0,
    user_agent="Platform-API hedge-board-market-detail",
)
_macro_dashboard_provider = MacroDashboardProvider(
    timeout_seconds=12.0,
    user_agent="Platform-API hedge-board-macro-dashboard",
)
_commodity_dashboard_provider = CommodityDashboardProvider(
    timeout_seconds=12.0,
    user_agent="Platform-API hedge-board-commodity-dashboard",
)
_crypto_dashboard_provider = CryptoDashboardProvider(
    timeout_seconds=12.0,
    user_agent="Platform-API hedge-board-crypto-dashboard",
)


def _raise_service_error(exc: ResearchServiceError | ResearchWatchlistServiceError) -> NoReturn:
    raise HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.detail},
    ) from exc


def _cache_header(response: Response, seconds: int) -> None:
    response.headers["Cache-Control"] = f"private, max-age={seconds}, stale-if-error=3600"


@router.get("/us-market")
def us_market(_: ResearchPrincipal):
    from app.research_us_market import build_us_market_read_model

    return JSONResponse(build_us_market_read_model(), headers={"Cache-Control": "no-store"})


@router.get("/us-earnings")
def us_earnings(_: ResearchPrincipal):
    from app.research_us_earnings import read_us_earnings

    return JSONResponse(read_us_earnings(), headers={"Cache-Control": "no-store"})


@router.get("/us-leveraged-positioning")
def us_leveraged_positioning(
    _: ResearchPrincipal, source: Literal["cftc", "resolve"] = "cftc"
):
    from app.research_us_positioning import read_us_positioning

    return JSONResponse(read_us_positioning(source), headers={"Cache-Control": "no-store"})


@router.get("/us-price-history/{symbol}")
def us_price_history(symbol: str, _: ResearchPrincipal):
    from app.research_a_share_repository import read_us_price_history

    return JSONResponse(
        read_us_price_history(symbol.upper()), headers={"Cache-Control": "no-store"}
    )


@router.get("/equity/ai")
def ai_industry(_: ResearchPrincipal):
    from app.research_ai import read_ai

    return JSONResponse(content=read_ai(), headers={"Cache-Control": "no-store"})


@router.get("/a-share/market-monitor")
def cn_market_monitor(
    _: ResearchPrincipal,
    section: str | None = Query(default=None, pattern="^(risk|breadth|macroValue|valuation)$"),
    keys: str | None = Query(default=None, max_length=200, pattern="^[a-zA-Z0-9_,]+$"),
):
    from app.research_cn_context import read_context
    from app.research_cn_monitor import read_monitor

    try:
        result = (
            read_context(section) if section else read_monitor(keys.split(",") if keys else None)
        )
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return JSONResponse(
        content=jsonable_encoder(result, custom_encoder={Decimal: str}),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/topics/{topic}")
def research_topic(
    topic: str, _: ResearchPrincipal, response: Response,
    date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
):
    from app.research_public_topics import read_topic

    response.headers["Cache-Control"] = "no-store"
    try:
        return read_topic(topic, date)
    except ValueError as exc:
        raise HTTPException(422, "无效的研究主题") from exc
    except ResearchProviderError as exc:
        raise HTTPException(503, "研究数据暂不可用") from exc


@router.get("/a-share/limit-board")
def limit_board(
    _: ResearchPrincipal, date: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
):
    from app.research_limit_board import get_limit_board

    try:
        return get_limit_board(date)
    except ValueError as exc:
        raise HTTPException(422, "无效的复盘日期") from exc
    except ResearchProviderError as exc:
        raise HTTPException(503, "打板复盘归档暂不可用") from exc


@router.get("/a-share/limit-board/sectors")
def limit_board_sectors(
    _: ResearchPrincipal,
    date: str = Query(pattern=r"^\d{4}-\d{2}-\d{2}$"),
    kind: Literal["industry", "concept", "region"] = "industry",
):
    from app.research_limit_sector import get_limit_sectors

    try:
        return get_limit_sectors(date, kind)
    except ValueError as exc:
        raise HTTPException(422, "无效的复盘日期") from exc
    except ResearchProviderError as exc:
        raise HTTPException(503, "板块强度归档暂不可用") from exc


def _require_limit_stock(date: str, code: str) -> None:
    from app.research_limit_board import has_limit_stock

    try:
        if has_limit_stock(date, code):
            return
    except ResearchProviderError as exc:
        raise HTTPException(404, "未找到所选交易日的打板复盘") from exc
    raise HTTPException(404, "所选个股未列入当日复盘")


@router.get("/a-share/limit-board/stocks/{code}")
def limit_stock_prices(code: str, date: str, _: ResearchPrincipal):
    from app.research_limit_prices import get_limit_prices

    _require_limit_stock(date, code)
    try:
        return get_limit_prices(date, code)
    except ResearchProviderError as exc:
        raise HTTPException(503, "个股日线行情暂不可用") from exc


@router.get("/a-share/limit-board/stocks/{code}/minutes")
def limit_stock_minutes(code: str, date: str, _: ResearchPrincipal):
    from app.research_limit_intraday import get_limit_minutes

    _require_limit_stock(date, code)
    try:
        return get_limit_minutes(date, code)
    except ResearchProviderError as exc:
        raise HTTPException(503, "个股分时行情暂不可用") from exc


@router.get("/equity-styles/{market}")
def equity_styles(market: str, _: ResearchPrincipal):
    if market not in {"cn", "us"}:
        raise HTTPException(422, "Unsupported market")
    from app.research_equity_sources import read_artifact

    data = read_artifact(market)
    themes = data.get("themes") or {}
    return {"styles": themes.get("styles"), "benchmark": themes.get("benchmark")}


@router.get("/macro/liquidity-lens")
def macro_liquidity_lens(_: ResearchPrincipal):
    from app.research_liquidity_lens import read_liquidity_lens

    return JSONResponse(
        content=jsonable_encoder(read_liquidity_lens(), custom_encoder={Decimal: str}),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/chart-catalog")
def chart_catalog(
    _: ResearchPrincipal, domain: Literal["macro", "commodity", "crypto"] | None = None
):
    from app.research_chart_catalog import series_catalog

    return series_catalog(domain)


@router.get("/chart-series/{series_id}")
def chart_series(series_id: str, _: ResearchPrincipal):
    from app.research_chart_catalog import series_data

    return series_data(series_id)


@router.get("/crypto/rolling-correlation")
def crypto_rolling_correlation(
    _: ResearchPrincipal,
    n: int = Query(default=20, ge=10, le=252),
    benchmark: str = Query(default="ndx", pattern="^(ndx|xau)$"),
):
    from app.research_rolling_correlation import read_rolling

    return jsonable_encoder(read_rolling(n, benchmark), custom_encoder={Decimal: str})


@router.get("/equity/history-risk")
def equity_history_risk(
    _: ResearchPrincipal, instrument: str = Query(default="spy", pattern="^(spy|ndx|dow|soxx|xlk)$")
):
    from app.research_history_risk import read_history_risk

    return JSONResponse(
        content=jsonable_encoder(read_history_risk(instrument), custom_encoder={Decimal: str}),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/equity/ai/{ticker}")
def ai_company(ticker: str, _: ResearchPrincipal):
    from app.research_ai import read_ai

    try:
        return JSONResponse(content=read_ai(ticker.upper()), headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/cross-asset")
def cross_asset(_: ResearchPrincipal, days: int = Query(default=90, ge=30, le=180)):
    return jsonable_encoder(read_cross_asset(days), custom_encoder={Decimal: str})


@router.get("/macro/narratives")
def macro_narratives(_: ResearchPrincipal, response: Response):
    _cache_header(response, 60)
    return read_macro_narratives()


@router.get("/equity-observatory/{market}")
def equity_observatory(
    market: str,
    _: ResearchPrincipal,
    response: Response,
    theme: str | None = Query(None, max_length=100),
    view: str | None = Query(
        None, pattern="^(overview|themes|valuation|industry-valuation|crowding|structure|hk)$"
    ),
):
    if market not in {"cn", "us"} or (view == "industry-valuation" and market != "cn"):
        raise HTTPException(422, detail="Unsupported equity market")
    response.headers["Cache-Control"] = "no-store"
    # Published JSON already preserves financial Decimal values as text. Avoid
    # recursively encoding the large history tree a second time on every read.
    return JSONResponse(
        content=read_equity_observatory(market, view, theme), headers=dict(response.headers)
    )


@router.get("/a-share/financing")
def a_share_financing(
    _: ResearchPrincipal,
    response: Response,
    mode: str | None = Query(None, pattern="^(margin|derivatives)$"),
):
    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(content=domestic_financing(mode), headers=dict(response.headers))


@router.get("/a-share/crowding-research")
def a_share_crowding_research(_: ResearchPrincipal, include_market_history: bool = False):
    from app.data_audit_calendar import cached_sessions
    from app.research_cn_crowding import read_crowding

    data = read_crowding()
    # Raw response manifests stay in local storage, not the chart payload.
    sources = {
        key: {k: v for k, v in source.items() if k != "manifest"}
        for key, source in data.get("sources", {}).items()
    }
    for source in sources.values():
        source["data"] = [
            {k: v for k, v in row.items() if k != "manifest"} for row in source.get("data", [])
        ]
    calendar = cached_sessions(datetime.now(UTC).date().isoformat())
    history = read_crowding_market_history() if include_market_history else {}
    return JSONResponse(
        content={
            **data,
            "sources": sources,
            **history,
            "calendar": (
                calendar if include_market_history else [d for d in calendar if d >= "2018-01-01"]
            ),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/a-share/capital")
def a_share_capital(_: ResearchPrincipal):
    from app.research_cn_capital import read_capital

    return JSONResponse(content=read_capital(), headers={"Cache-Control": "no-store"})


@router.get("/a-share/broad-etfs/{key}")
def a_share_broad_etfs(
    key: str,
    _: ResearchPrincipal,
    response: Response,
    days: int = Query(0, ge=0, le=36500),
    include_history: bool = True,
):
    if key not in ETF_GROUPS and key not in {
        "hs300",
        "sse50",
        "sse180",
        "csi500",
        "csi800",
        "csi1000",
        "chinext",
        "star50",
        "sz100",
    }:
        raise HTTPException(422, detail="Unsupported broad index")
    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(
        content=broad_etfs(key, days=days, include_history=include_history),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/a-share/etf-observation")
def a_share_etf_observation(
    _: ResearchPrincipal,
    response: Response,
    mode: str | None = Query(None, pattern="^flow$"),
):
    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(
        content=etf_flow_observation() if mode == "flow" else etf_observation(),
        headers=dict(response.headers),
    )


@router.get("/a-share/turnover-forecast")
def a_share_turnover_forecast(_: ResearchPrincipal, response: Response):
    from app.research_all_a_turnover import read_forecast

    response.headers["Cache-Control"] = "no-store"
    return read_forecast()


@router.get("/a-share/etf-turnover")
def a_share_etf_turnover(_: ResearchPrincipal, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return read_turnover()


@router.get("/a-share/mutual-funds")
def a_share_mutual_funds(_: ResearchPrincipal, response: Response, period: str | None = None):
    response.headers["Cache-Control"] = "no-store"
    try:
        return mutual_fund_overview(period)
    except ValueError as exc:
        raise HTTPException(422, detail="Report period unavailable") from exc


@router.get("/a-share/mutual-funds/{code}")
def a_share_mutual_fund(code: str, _: ResearchPrincipal, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        return mutual_fund_detail(code)
    except ValueError as exc:
        raise HTTPException(422, detail="Invalid fund code") from exc
    except KeyError as exc:
        raise HTTPException(404, detail="Fund not collected") from exc


@router.get("/a-share/etf-flow-analysis")
def a_share_etf_flow_analysis(
    _: ResearchPrincipal, response: Response,
    start: str | None = None, end: str | None = None,
    previous_start: str | None = None, previous_end: str | None = None,
    days: int = Query(default=20, ge=1, le=1500),
):
    from app.research_etf_flows import flow_analysis

    response.headers["Cache-Control"] = "no-store"
    try:
        return flow_analysis(start, end, previous_start, previous_end, days)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get("/a-share/etf-tracking")
def a_share_etf_catalog(_: ResearchPrincipal, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return etf_catalog()


@router.get("/a-share/theme-etfs")
def a_share_theme_etfs(
    _: ResearchPrincipal,
    response: Response,
    include_series: bool = True,
    theme: str | None = Query(None, max_length=100),
    days: int = Query(0, ge=0, le=36500),
):
    from app.research_theme_etfs import panorama

    response.headers["Cache-Control"] = "no-store"
    return JSONResponse(
        content=panorama(include_series=include_series, theme=theme, days=days),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/a-share/etf-tracking/{code}")
def a_share_etf_detail(
    code: str, _: ResearchPrincipal, response: Response, include_group: bool = Query(True)
):
    response.headers["Cache-Control"] = "no-store"
    try:
        from app.research_theme_etfs import reference_detail, reference_funds

        try:
            detail = etf_detail(code, include_group=include_group)
        except KeyError:
            ref = reference_funds().get(code)
            if include_group or not ref:
                raise
            detail = reference_detail(code, ref)
        else:
            if not include_group and not detail["series"] and code in reference_funds():
                detail = {
                    **detail,
                    **reference_detail(code, detail["meta"]),
                    "disclosures": detail["disclosures"],
                }
        if not include_group:
            from app.data_audit_calendar import cached_sessions

            dates = [r["date"] for r in detail["series"] if r.get("date")]
            detail["sessions"] = []
            if dates:
                first, last = min(dates), max(dates)
                detail["sessions"] = [d for d in cached_sessions(last) if first <= d <= last]
        return JSONResponse(content=detail, headers={"Cache-Control": "no-store"})
    except ValueError as exc:
        raise HTTPException(422, detail="Invalid ETF code") from exc
    except KeyError as exc:
        raise HTTPException(404, detail="ETF not in tracking universe") from exc


@router.get("/a-share/dashboard", response_model=AShareDashboardResponse)
async def a_share_dashboard(
    response: Response,
    principal: ResearchPrincipal,
) -> AShareDashboardResponse:
    try:
        result = await get_persisted_a_share_dashboard()
    except ResearchServiceError as exc:
        _raise_service_error(exc)
    rows = result.market_detail.data or []
    def quote_code(row):
        return row["code"] if isinstance(row, dict) else row.code

    if any("." in quote_code(row) for row in rows):
        from app.research_cn_market_layout import resolve_layout_instrument
        from app.research_market_layout_repository import read_layout

        layout = await asyncio.to_thread(read_layout, principal.user_id, "aShare")
        requested = {
            instrument[0]
            for group in layout["groups"] or []
            for row in group["rows"]
            if (instrument := resolve_layout_instrument(row))
        }
        result.market_detail.data = [
            row for row in rows if "." not in quote_code(row) or quote_code(row) in requested
        ]
    _cache_header(response, 0)
    return result


@router.get("/a-share/market-history")
async def a_share_market_history(
    _: ResearchPrincipal,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
) -> dict[str, object]:
    return await asyncio.to_thread(read_market_amount_page, page, page_size)


@router.get("/a-share/stocks/{code}/snapshot", response_model=StockSnapshotResponse)
async def stock_snapshot(
    code: str,
    response: Response,
    _: ResearchPrincipal,
    scope: Literal["full", "news"] = "full",
) -> StockSnapshotResponse:
    try:
        result = await get_stock_snapshot(code, news_only=scope == "news")
    except ResearchServiceError as exc:
        _raise_service_error(exc)
    _cache_header(response, 300)
    return result


@router.get("/a-share/live-sector-flow", response_model=AShareLiveSectorFundFlowResponse)
async def a_share_live_sector_flow(
    response: Response,
    _: ResearchPrincipal,
) -> AShareLiveSectorFundFlowResponse:
    try:
        result = await get_live_a_share_sector_fund_flow()
    except ResearchServiceError as exc:
        _raise_service_error(exc)
    _cache_header(response, 300)
    return result


@router.get("/a-share/live-market-turnover", response_model=AShareMarketTurnoverResponse)
async def a_share_live_market_turnover(
    response: Response, _: ResearchPrincipal
) -> AShareMarketTurnoverResponse:
    try:
        result = await get_live_a_share_market_turnover()
    except ResearchServiceError as exc:
        _raise_service_error(exc)
    # Keep the five-minute last-known-good cache on the server.  Browser-side
    # max-age would otherwise preserve an older count across a user reload.
    _cache_header(response, 0)
    return result


@router.get("/a-share/directory")
def a_share_directory(response: Response, _: ResearchPrincipal):
    from app.research_observation_basket import stock_directory

    response.headers["Cache-Control"] = "no-store"
    return {"rows": stock_directory()}


@router.get("/a-share/observation-basket")
def a_share_basket(response: Response, _: ResearchPrincipal, codes: str = Query(max_length=349)):
    from app.research_observation_basket import observation_basket

    response.headers["Cache-Control"] = "no-store"
    try:
        return observation_basket(codes.split(","))
    except ValueError as exc:
        raise HTTPException(422, "请选择 2 至 50 只不同的 A 股") from exc


@router.get("/a-share/stock-pool", tags=["research"])
async def a_share_stock_pool(response: Response, principal: ResearchPrincipal) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    focus = await asyncio.to_thread(get_research_watchlist, principal.user_id)
    return {"data": await asyncio.to_thread(read_stock_pool, [item.code for item in focus.items])}


@router.get("/a-share/indices/{code}/history")
async def a_share_index_history(
    code: str, response: Response, _: ResearchPrincipal
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    return {"data": await asyncio.to_thread(read_index_history, code)}


@router.get("/a-share/stocks/{code}/history")
async def a_share_stock_history(
    code: str, response: Response, _: ResearchPrincipal
) -> dict[str, object]:
    normalized = normalize_stock_code(code)
    if not normalized:
        raise HTTPException(422, detail={"code": "invalid_stock_code", "message": "证券代码无效"})
    response.headers["Cache-Control"] = "no-store"
    return {"data": await asyncio.to_thread(read_stock_detail, normalized)}


@router.post("/etf-maintenance")
def maintain_etf_inputs(
    action: Literal["refresh", "backfill", "minutes"],
    _: Annotated[Principal, Depends(require_permission("research.write"))],
    _risk: Annotated[Principal, Depends(require_permission("risk.read"))],
):
    from app.research_etf_tracking import maintain_inputs

    if not settings.research_refresh_enabled:
        raise HTTPException(403, "本机未启用研究数据采集")
    return maintain_inputs(action)


@router.get("/a-share/refresh-status", tags=["research"])
async def a_share_refresh_status(_: ResearchPrincipal) -> dict[str, object]:
    return {"data": await asyncio.to_thread(read_refresh_status)}


@router.post("/a-share/refresh", tags=["research"])
async def trigger_a_share_refresh(
    _: Annotated[Principal, Depends(require_permission("research.write"))],
) -> dict[str, object]:
    status = await refresh_a_share_research(force=True)
    if status == "error":
        raise HTTPException(
            503,
            detail={"code": "research_refresh_failed", "message": "更新未完成，已保留上次有效数据"},
        )
    return {"data": {"status": status, "run": await asyncio.to_thread(read_refresh_status)}}


@router.get("/hk-share/refresh-status", tags=["research"])
async def hk_share_refresh_status(_: ResearchPrincipal) -> dict[str, object]:
    return {"data": await asyncio.to_thread(read_refresh_status, "HK")}


@router.post("/hk-share/refresh", tags=["research"])
async def trigger_hk_share_refresh(
    _: Annotated[Principal, Depends(require_permission("research.write"))],
) -> dict[str, object]:
    status = await refresh_hk_share_research(force=True)
    if status == "error":
        raise HTTPException(
            503,
            detail={
                "code": "hk_research_refresh_failed",
                "message": "港股更新未完成，已保留上次有效数据",
            },
        )
    return {"data": {"status": status, "run": await asyncio.to_thread(read_refresh_status, "HK")}}


@router.get("/a-share/stock-pool/focus", tags=["research"])
async def a_share_stock_pool_focus(
    response: Response, principal: ResearchPrincipal
) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    result = await asyncio.to_thread(get_research_watchlist, principal.user_id)
    return {
        "data": {"codes": [item.code for item in result.items], "rowVersion": result.row_version}
    }


@router.post("/a-share/stock-pool/focus", tags=["research"])
async def put_a_share_stock_pool_focus(
    request_body: StockPoolFocusRequest,
    principal: Annotated[Principal, Depends(require_permission("profile.update_self"))],
) -> dict[str, object]:
    try:
        result = await asyncio.to_thread(
            replace_research_watchlist,
            user_id=principal.user_id,
            request=ReplaceResearchWatchlistRequest(
                expectedVersion=request_body.expected_version,
                items=[
                    ResearchWatchlistItem(code=code, name=code, group="近期关注")
                    for code in request_body.codes
                ],
            ),
        )
    except ResearchWatchlistServiceError as exc:
        _raise_service_error(exc)
    return {
        "data": {"codes": [item.code for item in result.items], "rowVersion": result.row_version}
    }


@router.post("/a-share/stock-pool/add-batch", tags=["research"])
async def add_a_share_stock_pool_batch(
    request_body: StockPoolBatchRequest,
    _: Annotated[Principal, Depends(require_permission("research.write"))],
) -> dict[str, object]:
    codes = request_body.codes
    try:
        count = await asyncio.to_thread(update_stock_pool_membership, add_codes=codes)
    except ValueError as exc:
        raise HTTPException(422, detail={"code": "stock_pool_limit", "message": str(exc)}) from exc
    return {"data": {"ok": True, "added": codes, "failed": [], "count": count}}


@router.delete("/a-share/stock-pool/remove", tags=["research"])
async def remove_a_share_stock_pool(
    _: Annotated[Principal, Depends(require_permission("research.write"))],
    instrument_id: str = Query(...),
) -> dict[str, object]:
    code = normalize_stock_code(instrument_id)
    if not code:
        raise HTTPException(422, detail={"code": "invalid_stock_code", "message": "证券代码无效"})
    count = await asyncio.to_thread(update_stock_pool_membership, remove_code=code)
    return {"data": {"ok": True, "count": count}}


@router.get("/crypto/barker-campaigns")
async def crypto_campaigns(_: ResearchPrincipal, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    return await asyncio.to_thread(read_campaigns)


@router.get("/macro/expectations", response_model=MacroExpectationFeedResponse)
async def macro_expectations(
    response: Response,
    _: ResearchPrincipal,
    include_fomc: bool = True,
) -> Response:
    try:
        result = await _macro_expectation_provider.macro_expectation_contract(
            include_fomc=include_fomc
        )
    except ResearchProviderError:
        result = MacroExpectationFeedResponse(
            status="error",
            source="platform-data",
            updated_at=datetime.now(UTC),
            events=[],
        )
    # Absent meeting fields mean this view did not request the archive, not that it failed.
    body = await asyncio.to_thread(
        result.model_dump_json,
        by_alias=True,
        exclude=None if include_fomc else {"fomc_meetings", "fomc_status"},
    )
    _cache_header(response, 300)
    return Response(content=body, media_type="application/json", headers=dict(response.headers))


@router.get("/macro/calendar", tags=["research"])
async def macro_calendar(
    response: Response,
    _: ResearchPrincipal,
    start: date | None = Query(None),
    end: date | None = Query(None),
) -> dict[str, object]:
    """Return a bounded, structured economic-calendar window."""
    today = (datetime.now(UTC) + timedelta(hours=8)).date()
    try:
        window_start = start or (end - timedelta(days=6) if end else today)
        window_end = end or window_start + timedelta(days=6)
    except OverflowError as exc:
        raise HTTPException(status_code=422, detail="invalid_calendar_dates") from exc
    if window_end < window_start or (window_end - window_start).days + 1 > 7:
        raise HTTPException(status_code=422, detail="macro_calendar_window_too_large")
    result = await asyncio.to_thread(read_macro_calendar, window_start, window_end)
    response.headers["Cache-Control"] = "private, no-store"
    return result


@router.get("/market-detail/{market_id}", response_model=MarketDetailResponse)
async def market_detail(
    market_id: str,
    response: Response,
    _: ResearchPrincipal,
    include_history: bool = Query(True),
) -> MarketDetailResponse:
    try:
        result = await _market_detail_provider.get(market_id)
    except ResearchProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "market_detail_unavailable", "message": str(exc)},
        ) from exc
    _cache_header(response, 300)
    return result if include_history else result.for_table()


@router.get("/macro/dashboard-v1", response_model=MacroDashboardResponse)
async def macro_dashboard_v1(
    response: Response,
    _: ResearchPrincipal,
    groups: str | None = Query(None, max_length=1500, pattern="^[A-Za-z0-9_,]+$"),
) -> MacroDashboardResponse:
    try:
        result = await _macro_dashboard_provider.get(groups)
    except ResearchProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "macro_dashboard_unavailable", "message": str(exc)},
        ) from exc
    _cache_header(response, 300)
    return result.select_groups(groups)


@router.get("/macro/weekly-supplement")
async def weekly_report_supplement(
    response: Response,
    _: ResearchPrincipal,
    section: str = Query(..., max_length=40),
    indicator: str | None = Query(None, max_length=80),
):
    from app.research_weekly_indicators import read_supplement

    response.headers["Cache-Control"] = "no-store"
    try:
        return await asyncio.to_thread(read_supplement, section, indicator)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="unknown_weekly_indicator") from exc


@router.get("/commodity/dashboard-v1", response_model=MacroDashboardResponse)
async def commodity_dashboard_v1(
    response: Response,
    _: ResearchPrincipal,
    groups: str | None = Query(None, max_length=1500, pattern="^[A-Za-z0-9_,]+$"),
    series_ids: str | None = Query(None, max_length=1500, pattern="^[A-Za-z0-9_,]+$"),
) -> MacroDashboardResponse:
    try:
        result = await _commodity_dashboard_provider.get(groups)
    except ResearchProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "commodity_dashboard_unavailable", "message": str(exc)},
        ) from exc
    _cache_header(response, 300)
    return result.select_groups(groups, series_ids)


@router.get("/commodity/central-bank-monthly")
def central_bank_gold_monthly(_: ResearchPrincipal) -> JSONResponse:
    try:
        response = JSONResponse(read_gold("central-bank-monthly"))
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    _cache_header(response, 300)
    return response


@router.get("/commodity/gold-positioning")
def gold_positioning(_: ResearchPrincipal):
    try:
        return read_gold("gold-positioning")
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/commodity/gold-report")
def gold_report(_: ResearchPrincipal):
    try:
        return read_gold("gold-report")
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/commodity/gold-factor-model")
def gold_factor_model(_: ResearchPrincipal):
    try:
        return read_gold("gold-factor-model")
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/commodity/gold-options")
def gold_options(_: ResearchPrincipal):
    try:
        return read_gold("gold-options")
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/commodity/analyst-views")
def gold_analysts(
    _: ResearchPrincipal,
    author: str = Query("", max_length=80),
    stance: str = Query("", max_length=30),
    query: str = Query("", max_length=150),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
):
    try:
        return analyst_page(
            author=author, stance=stance, query=query, page=page, page_size=page_size
        )
    except ResearchProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/crypto/dashboard-v1", response_model=MacroDashboardResponse)
async def crypto_dashboard_v1(
    response: Response,
    _: ResearchPrincipal,
    groups: str | None = Query(None, max_length=1500, pattern="^[A-Za-z0-9_,]+$"),
    series_ids: str | None = Query(None, max_length=1500, pattern="^[A-Za-z0-9_,]+$"),
) -> MacroDashboardResponse:
    try:
        result = await _crypto_dashboard_provider.get(groups)
    except ResearchProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "crypto_dashboard_unavailable", "message": str(exc)},
        ) from exc
    _cache_header(response, 300)
    return result.select_groups(groups, series_ids)


@router.get("/macro/fedwatch", tags=["research"])
async def macro_fedwatch(response: Response, _: ResearchPrincipal) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    series = await asyncio.to_thread(read_latest_series, "macro_fedwatch")
    meta = series.pop("__meta__", {})
    meetings = [
        {
            "date": code,
            "probabilities": payload.get("probabilities", {}),
            "contract": payload.get("contract"),
        }
        for code, payload in sorted(series.items())
    ]
    health = await asyncio.to_thread(read_dataset_health, "macro_fedwatch")
    return {
        "data": {
            "effr": meta.get("effr"),
            "currentTarget": meta.get("currentTarget"),
            "observedAt": meta.get("observedAt")
            or await asyncio.to_thread(read_latest_observed_at, "macro_fedwatch"),
            "settlementSource": meta.get("settlementSource"),
            "zqPricing": meta.get("zqPricing", []),
            **{
                key: meta.get(key)
                for key in (
                    "methodology",
                    "probabilityUnit",
                    "quoteAsOf",
                    "contractQuoteTimes",
                    "effrInput",
                    "missingMeetings",
                )
            },
            "meetings": meetings,
            "status": health["status"],
            "lastError": health["lastError"],
        }
    }


@router.get("/crypto/etf-flow", tags=["research"])
async def crypto_etf_flow(response: Response, _: ResearchPrincipal) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    data = await asyncio.to_thread(read_etf_flow, 3650, "btc")
    health = await asyncio.to_thread(read_dataset_health, "crypto_etf_flow")
    return {"data": {**data, "status": health["status"], "lastError": health["lastError"]}}


@router.get("/crypto/eth-etf-flow", tags=["research"])
async def crypto_eth_etf_flow(response: Response, _: ResearchPrincipal) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    data = await asyncio.to_thread(read_etf_flow, 3650, "eth")
    health = await asyncio.to_thread(read_dataset_health, "crypto_eth_etf_flow")
    return {"data": {**data, "status": health["status"], "lastError": health["lastError"]}}


@router.get("/cumulative-volatility", tags=["research"])
async def cumulative_volatility(
    response: Response,
    _: ResearchPrincipal,
    asset: str = Query("btc", pattern="^(btc|gold)$"),
    days: int = Query(365, ge=0, le=365),
    interval: str = Query("15m", pattern="^(15m|1h|4h)$"),
    compact: bool = Query(False),
    start: datetime | None = Query(None),
    end: datetime | None = Query(None),
) -> Response:
    """读取共享 Bybit 行情经后端计算的 UTC 盘口累计波动与价格叠加。"""
    response.headers["Cache-Control"] = "no-store"
    try:

        def encoded_window():
            import json

            data = read_cumulative_volatility(asset, days, interval, start=start, end=end)
            if compact:
                data = {
                    **data,
                    "points": [
                        {
                            key: value
                            for key, value in point.items()
                            if key not in {"priceBaseline", "priceChangePct"}
                        }
                        for point in data["points"]
                    ],
                }
            return json.dumps(
                {"data": data}, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )

        body = await asyncio.to_thread(encoded_window)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=body, media_type="application/json", headers={"Cache-Control": "no-store"}
    )


@router.get("/crypto/iv-term", tags=["research"])
async def crypto_iv_term(response: Response, _: ResearchPrincipal) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    series = await asyncio.to_thread(read_latest_series, "crypto_iv_term")
    meta = series.pop("__meta__", {})
    term = [
        {**payload, "expiry": code}
        for code, payload in sorted(series.items(), key=lambda kv: kv[1].get("daysToExpiry", 0))
    ]
    health = await asyncio.to_thread(read_dataset_health, "crypto_iv_term")
    return {
        "data": {
            "index": meta.get("index"),
            "observedAt": await asyncio.to_thread(read_latest_observed_at, "crypto_iv_term"),
            "term": term,
            "status": health["status"],
            "lastError": health["lastError"],
        }
    }


@router.get("/crypto/option-snapshots/{kind}", tags=["research"])
def crypto_option_snapshots(
    kind: Literal["distribution", "deribit", "ibit"],
    response: Response,
    _: ResearchPrincipal,
    day: date | None = None,
    monthly: bool = False,
) -> dict:
    from app.research_option_exposure import read_option_snapshot

    response.headers["Cache-Control"] = "no-store"
    try:
        return read_option_snapshot(kind, day, monthly=monthly)
    except (ResearchProviderError, ValueError) as exc:
        raise HTTPException(
            status_code=503, detail={"code": "option_snapshot_unavailable"}
        ) from exc


@router.get("/crypto/iv-snapshot", tags=["research"])
async def crypto_iv_snapshot(response: Response, _: ResearchPrincipal) -> dict[str, object]:
    """1M/3M/6M/1Y 4 时段当前快照（BTC 指数价 + DVOL + 每时段 IV）。"""
    response.headers["Cache-Control"] = "no-store"
    data = await asyncio.to_thread(read_iv_snapshot_latest)
    health = await asyncio.to_thread(read_dataset_health, "crypto_iv_snapshot")
    return {
        "data": {
            **data,
            "status": health["status"],
            "lastError": health["lastError"],
            "fetchedAt": health["fetchedAt"],
        }
    }


@router.get("/crypto/iv-history", tags=["research"])
async def crypto_iv_history(
    response: Response,
    _: ResearchPrincipal,
    tenor: str = Query(..., pattern="^(1M|3M|6M|1Y)$"),
    days: int = Query(365, ge=1, le=730),
) -> dict[str, object]:
    """读单一时段累积历史快照（最多 2 年）。"""
    response.headers["Cache-Control"] = "no-store"
    history = await asyncio.to_thread(read_iv_snapshot_history, tenor, days)
    health = await asyncio.to_thread(read_dataset_health, "crypto_iv_snapshot")
    if history:
        ivs = [p["iv"] for p in history if p.get("iv") is not None]
        stats = {
            "current": ivs[-1] if ivs else None,
            "rangeLow": min(ivs) if ivs else None,
            "rangeHigh": max(ivs) if ivs else None,
            "historyLow": min(ivs) if ivs else None,
            "historyHigh": max(ivs) if ivs else None,
            "count": len(ivs),
        }
    else:
        stats = {
            "current": None,
            "rangeLow": None,
            "rangeHigh": None,
            "historyLow": None,
            "historyHigh": None,
            "count": 0,
        }
    return {
        "data": {
            "tenor": tenor,
            "history": history,
            "coverage": {
                "firstDate": history[0]["observedAt"] if history else None,
                "lastDate": history[-1]["observedAt"] if history else None,
                "missingDates": [
                    point["observedAt"] for point in history if point.get("iv") is None
                ],
                "historyType": "collected_snapshot",
            },
            "stats": stats,
            "status": health["status"],
            "lastError": health["lastError"],
        }
    }


@router.get("/crypto/iv-dvol", tags=["research"])
async def crypto_iv_dvol(
    response: Response,
    _: ResearchPrincipal,
    days: int = Query(90, ge=7, le=365),
) -> dict[str, object]:
    """Deribit BTC DVOL 历史走势（30日 IV 年化），用于 IV 面板「历史走势」图。

    不落库：实时拉取 Deribit 公开接口，命中限速时返回 stale 状态但仍尝试返回最新缓存。
    """
    response.headers["Cache-Control"] = "no-store"
    try:
        data = await asyncio.to_thread(fetch_deribit_dvol, days)
    except ResearchProviderError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "deribit_dvol_unavailable", "message": str(exc)},
        ) from exc
    return {"data": data}


@router.post("/overseas/refresh", tags=["research"])
async def trigger_overseas_refresh(
    _: Annotated[Principal, Depends(require_permission("research.write"))],
) -> dict[str, object]:
    """手动触发海外公开研究数据刷新（需 ``research.write``）。

    失败语义：刷新失败**保留最后一次有效数据**，不返回伪造值。整体失败时返回
    503 并携带各源状态；部分源失败时返回 200 但 ``status=partial``，由前端
    按源展示 stale 标记。
    """
    status = await refresh_overseas(force=True)
    health = {
        dataset: await asyncio.to_thread(read_dataset_health, dataset)
        for dataset in (
            "macro_fedwatch",
            "crypto_etf_flow",
            "crypto_eth_etf_flow",
            "crypto_iv_snapshot",
        )
    }
    if status == "error":
        raise HTTPException(
            503,
            detail={
                "code": "overseas_refresh_failed",
                "message": "更新未完成，已保留上次有效数据",
                "sources": health,
            },
        )
    return {"data": {"status": status, "sources": health}}


@router.get("/crypto/treasury-weekly-history")
async def treasury_weekly_history(_: ResearchPrincipal):
    from app.research_treasury_weekly import get_history

    return get_history()


@router.get("/crypto/treasury-weekly-snapshot")
async def treasury_weekly_snapshot(_: ResearchPrincipal):
    from app.research_treasury_weekly import get_snapshot

    return get_snapshot()


@router.get("/crypto/treasury-weekly-snapshot/image")
async def treasury_weekly_snapshot_image(_: ResearchPrincipal):
    from fastapi.responses import FileResponse

    from app.research_local_data import hedge_board_data_root, read_local_json

    try:
        manifest = read_local_json("public/v1/crypto/treasury-weekly-snapshot.json")
    except ResearchProviderError:
        manifest = {}
    mime = manifest.get("imageMimeType", "image/png")
    suffix = ".jpg" if mime == "image/jpeg" else ".png"
    mime = "image/jpeg" if suffix == ".jpg" else "image/png"
    target = hedge_board_data_root() / ("public/v1/crypto/treasury-weekly-latest" + suffix)
    if not target.is_file():
        raise HTTPException(404, detail="snapshot_not_available")
    return FileResponse(target, media_type=mime)


@router.get("/seasonality/{asset}", tags=["research"])
async def seasonality_history(asset: str, _: ResearchPrincipal) -> dict[str, object]:
    from app.research_seasonality import CN, LOCAL, US, read_seasonality

    if asset not in {*LOCAL, *US, *CN}:
        raise HTTPException(status_code=404, detail="Unknown seasonal asset")
    return await asyncio.to_thread(read_seasonality, asset)


@router.get("/cycles", tags=["research"])
async def research_cycles(_: ResearchPrincipal):
    from app.research_cycles import read_cycles

    return JSONResponse(
        content=await asyncio.to_thread(read_cycles), headers={"Cache-Control": "no-store"}
    )


@router.get("/us-options-stress")
def us_options_stress(_: ResearchPrincipal):
    from app.research_us_options_stress import read_options_stress

    return JSONResponse(read_options_stress(), headers={"Cache-Control": "private, no-store"})


@router.get("/us-options-stress/put-call-history")
def us_options_put_call_history(_: ResearchPrincipal):
    from app.research_us_options_stress import read_put_call_history

    return JSONResponse(read_put_call_history(), headers={"Cache-Control": "private, no-store"})


@router.get("/a-share/timing-radar")
def a_share_timing_radar(_: ResearchPrincipal):
    from app.research_timing_radar import read_timing_radar

    return JSONResponse(read_timing_radar(), headers={"Cache-Control": "private, no-store"})


@router.get("/a-share/style-attribution")
def a_share_style_attribution(_: ResearchPrincipal):
    from app.research_equity_sources import read_artifact

    return JSONResponse(
        read_artifact("cn-style-attribution") or None,
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/macro/cross-asset-screening", tags=["research"])
async def cross_asset_screening(principal: ResearchPrincipal):
    from app.research_cross_asset_screening import (
        read_screening_archive,
        read_screening_with_workbooks,
    )

    read = (
        read_screening_with_workbooks
        if principal.auth_method in {"session", "api_key"}
        else read_screening_archive
    )
    return JSONResponse(
        content=await asyncio.to_thread(read),
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/reference-boards/{board}")
def reference_board(board: str, _: ResearchPrincipal):
    if board not in {"liquidity", "stocks"}:
        raise HTTPException(422, "Unsupported reference board")
    from app.research_reference_boards import read_references

    return JSONResponse(
        content=jsonable_encoder(read_references(board), custom_encoder={Decimal: str}),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/a-share/national-etf/page")
def national_etf_page(_: ResearchPrincipal, view: Literal["etf", "futures"] = "etf"):
    from fastapi.responses import HTMLResponse

    from app.research_national_etf import page

    return HTMLResponse(
        page(view),
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": (
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                "img-src data:; connect-src 'none'; frame-ancestors 'self'"
            ),
        },
    )
