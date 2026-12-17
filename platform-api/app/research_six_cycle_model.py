"""Research-only China six-cycle rules. Inputs must already be available at each signal date."""

from __future__ import annotations

import numpy as np
import pandas as pd

DIRECTIONS = {
    (1, 1, -1): 1,
    (1, 1, 1): 2,
    (-1, 1, 1): 3,
    (-1, -1, 1): 4,
    (-1, -1, -1): 5,
    (1, -1, -1): 6,
}
ASSET_WEIGHTS = np.array(
    [[0.5, 0, 0.5], [1, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0.5, 0.5], [0, 0.5, 0.5]]
)
SECTOR_WEIGHTS = np.array(
    [
        [0.5, 0.5, 0, 0, 0, 0],
        [1 / 3, 1 / 3, 1 / 3, 0, 0, 0],
        [1 / 3, 1 / 3, 1 / 3, 0, 0, 0],
        [0, 0, 0, 0.5, 0.5, 0],
        [0, 0, 0, 0, 0.5, 0.5],
        [0, 0, 0, 0, 0.5, 0.5],
    ]
)


def stages(directions: pd.DataFrame, previous: int | None = None) -> pd.Series:
    result = []
    for vector in directions.itertuples(index=False, name=None):
        if not all(np.isfinite(vector)):
            result.append(np.nan)
            continue
        previous = DIRECTIONS.get(tuple(np.sign(vector)), previous)
        result.append(previous)
    return pd.Series(result, index=directions.index, dtype=float)


def calendar_months(series: pd.Series) -> pd.Series:
    monthly = series.groupby(series.index.to_period("M")).last()
    if monthly.empty:
        return monthly
    return monthly.reindex(pd.period_range(monthly.index[0], monthly.index[-1], freq="M"))


def pulse(series: pd.Series, *, loans_balance: bool = False, loan_flows: bool = False) -> pd.Series:
    """Twelve-month credit flow or twelve-month mean PMI, followed by YoY growth."""
    monthly = calendar_months(series)
    if loans_balance:
        annual = monthly.diff(12)
    elif loan_flows:
        annual = monthly.rolling(12).sum()
    else:
        annual = monthly.rolling(12).mean()
    previous = annual.shift(12)
    return (annual / previous.where(previous > 0) - 1) * 100


def release_on_days(monthly: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    # The archived monthly observations carry reference periods. Use a common
    # conservative next-month cutoff when historical release timestamps are absent.
    if monthly.empty:
        return pd.Series(np.nan, index=days)
    anchors = (monthly.index + 1).to_timestamp() + pd.Timedelta(days=19)
    match = anchors.searchsorted(days, side="right") - 1
    return pd.Series(np.where(match >= 0, monthly.to_numpy()[match], np.nan), index=days)


def policy_vote(quotes: pd.Series, days: pd.DatetimeIndex, *, event_series=False) -> pd.Series:
    if quotes.empty:
        return pd.Series(np.nan, index=days)
    daily = quotes.reindex(quotes.index.union(days)).ffill().reindex(days)
    # The first observation establishes a level. Only subsequent changes create votes.
    event = -np.sign(daily.diff())
    last = event.where(event != 0).ffill(limit=89).fillna(0)
    end = quotes.index[-1] + pd.Timedelta(days=90 if event_series else 10)
    return last.where((days >= quotes.index[0] + pd.Timedelta(days=90)) & (days <= end))


def money_factor(
    tools: dict[str, pd.Series], market: list[pd.Series], days: pd.DatetimeIndex
) -> pd.DataFrame:
    votes = pd.DataFrame(
        {
            key: policy_vote(values, days, event_series=key in {"准备金率", "贷款利率", "存款利率"})
            for key, values in tools.items()
        },
        index=days,
    )
    market_vote = pd.Series(np.nan, index=days)
    for series in market:
        smoothed = series.reindex(days).ffill(limit=6).rolling(20, min_periods=16).mean()
        market_vote = market_vote.combine_first(-np.sign(smoothed.diff(90)))
    votes["市场利率"] = market_vote
    votes["覆盖"] = votes.notna().sum(axis=1)
    component = votes.drop(columns="覆盖")
    votes["标准货币因子"] = component.sum(axis=1).div(8).where(votes["覆盖"] == 8)
    votes["可得工具代理"] = component.mean(axis=1).where(votes["市场利率"].notna())
    return votes


def factor_history(days, tools, market, credit_balance, pmi):
    money = money_factor(tools, market, days)
    credit = pulse(credit_balance, loans_balance=True)
    growth = pd.DataFrame({name: pulse(series) for name, series in pmi.items()})
    # Keep per-series three-month directions and require all three PMI inputs.
    growth_votes = np.sign(growth.diff(3)).sum(axis=1, min_count=3)
    direction = pd.DataFrame(
        {
            "货币": np.sign(money["标准货币因子"].combine_first(money["可得工具代理"])),
            "信用": release_on_days(np.sign(credit.diff(3)), days),
            "增长": release_on_days(growth_votes, days).map(
                lambda a: np.nan if pd.isna(a) else 1 if a > 0 else -1
            ),
        }
    )
    return money, credit, growth, direction, stages(direction)


def target_risk_budget(covariance: np.ndarray, budgets: np.ndarray, target: float) -> np.ndarray:
    """Long-only risk contribution targets, scaled down with remaining weight in cash."""
    if covariance.shape != (len(budgets), len(budgets)) or not np.isfinite(covariance).all():
        raise ValueError("invalid covariance")
    if target <= 0 or np.any(budgets <= 0):
        raise ValueError("risk budgets and target volatility must be positive")
    budgets = budgets / budgets.sum()
    covariance = covariance + np.eye(len(budgets)) * 1e-10
    x = np.sqrt(budgets / covariance.diagonal())
    for _ in range(300):
        before = x.copy()
        for i in range(len(x)):
            variance = covariance[i, i]
            cross = covariance[i] @ x - variance * x[i]
            x[i] = 2 * budgets[i] / (np.sqrt(cross**2 + 4 * variance * budgets[i]) + cross)
        if np.max(np.abs(x - before)) < 1e-9:
            break
    weights = x / x.sum()
    volatility = np.sqrt(weights @ covariance @ weights)
    return weights * min(1, target / volatility)


def portfolio_replay(
    closes: pd.DataFrame,
    phase: pd.Series,
    weights: np.ndarray,
    *,
    risk_target: float | None = None,
    fee: float = 0,
    annually: int = 252,
) -> tuple[pd.Series, pd.DataFrame]:
    """Rebalance on each new signal or at month boundaries for risk budgets."""
    closes = closes.sort_index().where(closes > 0)
    returns = closes.pct_change(fill_method=None).dropna(how="any")
    signal = phase.reindex(closes.index).shift(1).reindex(returns.index)
    holdings = np.zeros(closes.shape[1])
    cash = 1.0
    nav = 1.0
    observed = []
    allocations = []
    previous = None
    previous_month = None
    for i, (day, row) in enumerate(returns.iterrows()):
        stage = signal.loc[day]
        if not np.isfinite(stage):
            holdings.fill(0)
            cash = 1.0
            previous = previous_month = None
            observed.append(np.nan)
            allocations.append(np.full(len(holdings), np.nan))
            continue
        index = int(stage) - 1
        month = day.to_period("M")
        rebalance = month != previous_month if risk_target is not None else index != previous
        if rebalance:
            target = weights[index].copy()
            if risk_target is not None:
                sample = returns.iloc[max(0, i - 126) : i]
                if len(sample) < 63:
                    observed.append(np.nan)
                    allocations.append(np.full(len(holdings), np.nan))
                    continue
                target = target_risk_budget(sample.cov().to_numpy() * annually, target, risk_target)
            nav *= 1 - fee * np.abs(holdings - target).sum()
            holdings = target
            cash = max(0.0, 1 - holdings.sum())
        previous, previous_month = index, month
        allocations.append(holdings.copy())
        gross = holdings * (1 + row.to_numpy())
        daily_value = gross.sum() + cash
        nav *= daily_value
        holdings, cash = gross / daily_value, cash / daily_value
        observed.append(nav)
    return pd.Series(observed, index=returns.index), pd.DataFrame(
        allocations, index=returns.index, columns=closes.columns
    )


def stage_returns(prices: pd.DataFrame, phase: pd.Series, annually=12) -> pd.DataFrame:
    """Compound returns only on dates with known start-of-period stages."""
    returns = prices.pct_change(fill_method=None)
    known = phase.reindex(prices.index).shift(1)
    return pd.DataFrame(
        {
            stage: returns.where(known.eq(stage)).apply(
                lambda r: (
                    ((1 + r.dropna()).prod() ** (annually / r.count()) - 1) * 100
                    if r.count()
                    else np.nan
                ),
            )
            for stage in range(1, 7)
        }
    ).T


def fiscal_transition(phase: pd.Series, fiscal_z: pd.Series, threshold: float) -> pd.Series:
    """Phase 7 is the fiscal overlay of phase 6, on observations with both inputs."""
    aligned = pd.concat([phase.rename("phase"), fiscal_z.rename("z")], axis=1)
    known = aligned.notna().all(axis=1)
    return (
        aligned["phase"].mask(aligned["phase"].eq(6) & aligned["z"].gt(threshold), 7).where(known)
    )


def var_forecast(factors: pd.DataFrame, *, lag=3, horizon=12) -> pd.DataFrame:
    """Estimate an intercept and lag matrices by OLS and forecast recursively."""
    if lag < 1 or not 1 <= horizon <= 60 or factors.empty:
        raise ValueError("invalid VAR inputs")
    values = factors.to_numpy(dtype=float)
    k = values.shape[1]
    predictors, responses = [], []
    for i in range(lag, len(values)):
        block = values[i - lag : i + 1]
        if np.isfinite(block).all():
            predictors.append(np.r_[1, block[:-1][::-1].ravel()])
            responses.append(block[-1])
    if len(predictors) < max(36, 4 * (k * lag + 1)) or not np.isfinite(values[-lag:]).all():
        raise ValueError("样本或末端连续月份不足")
    design = np.asarray(predictors)
    coefficients, _, rank, _ = np.linalg.lstsq(design, responses, rcond=None)
    if rank < design.shape[1]:
        raise ValueError("VAR 滞后项共线")
    history = list(values[-lag:])
    for _ in range(horizon):
        history.append(np.r_[1, np.asarray(history[-lag:][::-1]).ravel()] @ coefficients)
    future = pd.period_range(factors.index[-1] + 1, periods=horizon, freq="M")
    return pd.DataFrame(history[lag:], index=future, columns=factors.columns)


def implied_cycle_probabilities(
    features: pd.DataFrame, phases: pd.Series, target: pd.Series
) -> np.ndarray:
    """Six-class L2-regularized softmax regression on fully observed rows."""
    valid = features.notna().all(axis=1) & phases.reindex(features.index).isin(range(1, 7))
    x = features.loc[valid].to_numpy()
    y = phases.loc[features.index[valid]].to_numpy(dtype=int) - 1
    if len(x) < 36 or len(set(y)) != 6 or target.isna().any():
        raise ValueError("六阶段训练样本或最新资产收益不足")
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1.0
    x = np.column_stack([np.ones(len(x)), (x - mean) / scale])
    labels = np.eye(6)[y]
    parameters = np.zeros((x.shape[1], 6))
    learning = 1 / (np.linalg.norm(x, ord=2) ** 2 / len(x) + 0.03)
    for _ in range(1000):
        logits = x @ parameters
        prob = np.exp(logits - logits.max(axis=1, keepdims=True))
        prob /= prob.sum(axis=1, keepdims=True)
        penalty = 0.03 * parameters.copy()
        penalty[0] = 0
        gradient = x.T @ (prob - labels) / len(x) + penalty
        parameters -= learning * gradient
        if np.max(np.abs(gradient)) < 1e-8:
            break
    point = np.r_[1, (target.to_numpy() - mean) / scale] @ parameters
    probabilities = np.exp(point - point.max())
    return probabilities / probabilities.sum()
