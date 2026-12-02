"""Daily cross-sectional A-share style returns and relative index contributions."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Matrix = NDArray[np.float64]

STYLES = (
    ("SIZE", "市值"),
    ("BETA", "Beta"),
    ("MOM", "动量"),
    ("RESVOL", "残差波动率"),
    ("NLSIZE", "非线性市值"),
    ("BTOP", "价值"),
    ("LIQUIDITY", "流动性"),
    ("EARNINGS_YIELD", "盈利"),
    ("GROWTH", "成长"),
    ("LVRG", "杠杆"),
)
INDUSTRIES = (
    "石油石化",
    "煤炭",
    "有色金属",
    "电力及公用事业",
    "钢铁",
    "基础化工",
    "建筑",
    "建材",
    "轻工制造",
    "机械",
    "电力设备",
    "国防军工",
    "汽车",
    "商贸零售",
    "消费者服务",
    "家电",
    "纺织服装",
    "医药",
    "食品饮料",
    "农林牧渔",
    "银行",
    "房地产",
    "交通运输",
    "电子元器件",
    "通信",
    "计算机",
    "传媒",
    "综合",
    "证券",
    "保险",
    "多元金融",
)
INDICES = (
    ("000001", "上证指数"),
    ("000016", "上证50"),
    ("000300", "沪深300"),
    ("000905", "中证500"),
    ("399005", "中小板指"),
    ("399006", "创业板指"),
    ("399001", "深证成指"),
    ("881001.WI", "Wind 全A"),
)


@dataclass(frozen=True)
class IndexWeights:
    weights: Matrix
    source: str
    date: str
    total_weight: float


def standardize(values: Matrix, cap: Matrix) -> Matrix:
    median = np.median(values, axis=0)
    mad = np.median(np.abs(values - median), axis=0)
    # A zero MAD can occur in a discrete series and supplies no clipping bound.
    bound = np.where(mad > 0, 5 * mad, np.inf)
    clipped = np.clip(values, median - bound, median + bound)
    deviation = np.std(clipped, axis=0, ddof=1)
    if np.any(deviation <= 0):
        raise ValueError("constant style exposure")
    return (clipped - np.average(clipped, axis=0, weights=cap)) / deviation


def fit_factor_returns(
    exposure: Matrix, industry: NDArray[np.int64], cap: Matrix, stock_return: Matrix
) -> tuple[Matrix, Matrix]:
    """WLS with market intercept and a market-cap-weighted zero industry sum."""
    active, codes = np.unique(industry, return_inverse=True)
    one_hot = np.eye(len(active))[codes]
    industry_weight = np.average(one_hot, weights=cap, axis=0)
    contrasts = one_hot[:, :-1] - industry_weight[:-1]
    design = np.column_stack((np.ones(len(cap)), exposure, contrasts))
    row_scale = (cap / np.median(cap)) ** 0.25
    coefficients, _, rank, _ = np.linalg.lstsq(
        design * row_scale[:, None],
        stock_return * row_scale,
        rcond=None,
    )
    if rank != design.shape[1]:
        raise ValueError("style regression is rank deficient")
    styles_end = 1 + len(STYLES)
    relative = np.append(coefficients[styles_end:], 0)
    industry_return = np.full(len(INDUSTRIES), np.nan)
    industry_return[active] = relative - industry_weight @ relative
    return coefficients[1:styles_end], industry_return


def price_exposures(returns: Matrix, turnover: Matrix) -> tuple[Matrix, ...]:
    history = returns[-252:]
    observed = np.isfinite(history)
    decay = np.exp2(-np.arange(251, -1, -1) / 63)[:, None]
    weight = observed * decay
    weight /= np.where(weight.sum(axis=0) > 0, weight.sum(axis=0), np.nan)
    stock = np.where(observed, history, 0)
    # First column of returns is the aligned market portfolio.
    market = history[:, 0, None]
    delta_stock = stock - (stock * weight).sum(axis=0)
    delta_market = market - (market * weight).sum(axis=0)
    variance = (weight * delta_market**2).sum(axis=0)
    beta = (weight * delta_market * delta_stock).sum(axis=0) / np.where(
        variance > 0, variance, np.nan
    )
    hsigma = np.sqrt((weight * (delta_stock - beta * delta_market) ** 2).sum(axis=0))
    daily_weight = observed * np.exp2(-np.arange(251, -1, -1) / 42)[:, None]
    daily_total = daily_weight.sum(axis=0)
    daily_weight /= np.where(daily_total > 0, daily_total, np.nan)
    dastd = np.sqrt((daily_weight * (stock - (daily_weight * stock).sum(axis=0)) ** 2).sum(axis=0))
    months = np.log1p(history[::-1]).reshape(12, 21, -1)
    trailing = np.cumsum(np.nansum(months, axis=1), axis=0)
    cmra = np.ptp(trailing, axis=0)
    cmra[(np.isfinite(months).sum(axis=1) < 16).any(axis=0)] = np.nan
    beta[observed.sum(axis=0) < 200] = np.nan

    momentum_window = returns[-273:-21]
    log_return = np.log1p(momentum_window)
    momentum_weight = np.exp2(-np.arange(251, -1, -1) / 126)[:, None]
    momentum = np.nansum(log_return * momentum_weight, axis=0)
    momentum[np.isfinite(log_return).sum(axis=0) < 200] = np.nan

    horizons = []
    for n in (21, 63, 252):
        window = turnover[-n:]
        counts = np.isfinite(window).sum(axis=0)
        average = np.nansum(window, axis=0) / np.maximum(counts, 1)
        horizons.append(np.log(np.where((average > 0) & (counts >= n * 0.8), average, np.nan)))
    volatility = np.column_stack((dastd[1:], cmra[1:], hsigma[1:]))
    return beta[1:], momentum[1:], volatility, np.column_stack(horizons)


def orthogonalize(values: Matrix, controls: Matrix, cap: Matrix) -> Matrix:
    design = np.column_stack((np.ones(len(cap)), controls))
    scale = (cap / np.median(cap)) ** 0.25
    fit = np.linalg.lstsq(design * scale[:, None], values * scale, rcond=None)[0]
    return standardize(values - design @ fit, cap)


def _values(values: Matrix) -> list[float | None]:
    return [round(float(n), 10) if np.isfinite(n) else None for n in values]


def calculate_attribution(
    dates: list[str],
    prices: Matrix,
    volume: Matrix,
    anchor_cap: Matrix,
    price_anchor: Matrix,
    book: Matrix,
    earnings: Matrix,
    growth: Matrix,
    leverage: Matrix,
    announced: list[str],
    industry: NDArray[np.int64],
    index_weights: dict[str, IndexWeights],
) -> dict:
    if len(dates) < 294:
        raise ValueError("at least 294 aligned trading sessions are required")
    cap = prices / prices[-1] * anchor_cap
    turnover = volume / (anchor_cap / price_anchor)
    returns = np.full_like(prices, np.nan)
    returns[1:] = prices[1:] / prices[:-1] - 1
    active_cap = np.where(np.isfinite(returns[1:]), cap[:-1], np.nan)
    active_total = np.nansum(active_cap, axis=1)
    market_returns = np.r_[
        np.nan,
        np.nansum(active_cap * returns[1:], axis=1)
        / np.where(active_total > 0, active_total, np.nan),
    ]
    return_matrix = np.column_stack((market_returns, returns))
    estimates = []
    industry_estimates = []
    correlations = []
    contributions = {code: [] for code in index_weights}
    coverage = {code: [] for code in index_weights}
    samples = []
    known_dates = np.array(announced)
    anchors = {
        code: prices[dates.index(portfolio.date)] for code, portfolio in index_weights.items()
    }
    for target in range(len(dates) - 20, len(dates)):
        prior = target - 1
        daily_cap = cap[prior]
        beta, momentum, volatility, liquidity = price_exposures(
            return_matrix[:target],
            turnover[:target],
        )
        raw = np.column_stack(
            (
                np.log(daily_cap),
                beta,
                momentum,
                volatility,
                book / daily_cap,
                liquidity,
                earnings / daily_cap,
                growth,
                leverage,
            )
        )
        eligible = np.isfinite(raw).all(axis=1) & (industry >= 0) & (known_dates < dates[prior])
        if eligible.sum() < 250:
            raise ValueError(f"fewer than 250 stock exposures for {dates[target]}")
        exposure_cap = daily_cap[eligible]
        inputs = standardize(raw[eligible], exposure_cap)
        size, beta, momentum = inputs[:, :3].T
        residual = orthogonalize(inputs[:, 3:6] @ [0.74, 0.16, 0.10], inputs[:, :2], exposure_cap)
        nonlinear = orthogonalize(size**3, size, exposure_cap)
        liquidity_style = orthogonalize(inputs[:, 7:10] @ [0.35, 0.35, 0.30], size, exposure_cap)
        growth_style = standardize(inputs[:, 11:13].mean(axis=1), exposure_cap)
        exposure = np.column_stack(
            (
                size,
                beta,
                momentum,
                residual,
                nonlinear,
                inputs[:, 6],
                liquidity_style,
                inputs[:, 10],
                growth_style,
                inputs[:, 13],
            )
        )
        daily_return = returns[target, eligible]
        usable = np.isfinite(daily_return)
        if usable.sum() < 250:
            raise ValueError(f"fewer than 250 stock returns for {dates[target]}")
        sample_cap = daily_cap[eligible][usable]
        sample_exposure = exposure[usable]
        style, sectors = fit_factor_returns(
            sample_exposure,
            industry[eligible][usable],
            sample_cap,
            daily_return[usable],
        )
        estimates.append(style)
        industry_estimates.append(sectors)
        correlations.append(np.corrcoef(exposure, rowvar=False))
        samples.append(int(usable.sum()))

        if target < len(dates) - 5:
            continue
        benchmark = np.average(sample_exposure, weights=sample_cap, axis=0)
        for code, portfolio in index_weights.items():
            weights = portfolio.weights
            valid = eligible & (weights > 0) & np.isfinite(anchors[code])
            fraction = float(weights[valid].sum() / portfolio.total_weight)
            coverage[code].append(fraction)
            if fraction < 0.8:
                continue
            day_weights = weights[valid] * prices[prior, valid] / anchors[code][valid]
            active_exposure = (
                np.average(exposure[valid[eligible]], weights=day_weights, axis=0) - benchmark
            )
            contributions[code].append(active_exposure * style)

    styles = np.array(estimates)
    correlation = np.mean(correlations[-5:], axis=0)
    np.fill_diagonal(correlation, np.nan)
    return {
        "asOf": dates[-1],
        "weekStart": dates[-5],
        "samples": [min(samples[-5:]), max(samples[-5:])],
        "factors": [{"id": code, "name": name} for code, name in STYLES],
        "correlation": [_values(row) for row in correlation],
        "weekly": _values(np.prod(1 + styles[-5:], axis=0) - 1),
        "industries": [
            {"name": name, "value": value}
            for name, value in zip(
                INDUSTRIES,
                _values(np.prod(1 + np.array(industry_estimates[-5:]), axis=0) - 1),
                strict=True,
            )
        ],
        "trend": {
            "dates": dates[-21:],
            "values": [
                _values(line)
                for line in np.vstack(
                    (
                        np.ones(len(STYLES)),
                        np.cumprod(1 + styles, axis=0),
                    )
                ).T
            ],
        },
        "indices": [
            {
                "id": code,
                "name": name,
                "contribution": _values(np.sum(contributions[code], axis=0))
                if code in contributions and len(contributions[code]) == 5
                else None,
                "weightSource": index_weights[code].source if code in index_weights else None,
                "weightDate": index_weights[code].date if code in index_weights else None,
                "coverage": min(coverage[code]) if code in coverage else None,
            }
            for code, name in INDICES
        ],
    }
