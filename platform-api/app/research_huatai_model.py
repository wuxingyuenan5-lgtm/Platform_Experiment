"""Offline Huatai-style timing, industry rotation, and asset allocation."""

from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd

DIMENSIONS = (
    ("估值", "股权风险溢价"),
    ("情绪", "期权偏度"),
    ("情绪", "期权活跃度PCR"),
    ("情绪", "期货会员持仓"),
    ("情绪", "ETF期权持仓PCR"),
    ("资金", "杠杆资金"),
    ("资金", "主力资金"),
    ("技术", "价格"),
    ("技术", "量能"),
    ("技术", "异动"),
    ("技术", "趋势强度"),
    ("技术", "期权隐波"),
)
MA_PAIRS = tuple(
    (short, long)
    for short, long in product((1, 5, 10, 15, 20), (5, 10, 15, 20, 30, 40, 60, 90, 120, 180, 250))
    if short < long
)
QUADRANTS = {
    "增长超预期": ("510300", "512100", "159980", "159981"),
    "增长低于预期": ("511260", "511090", "518880"),
    "通胀超预期": ("159980", "159981", "159985", "518880"),
    "通胀低于预期": ("511260", "511090", "512890"),
}


def stamps(index) -> list[str]:
    return index.strftime("%Y-%m-%d").tolist()


def values(series) -> list[float | None]:
    return [round(float(value), 8) if np.isfinite(value) else None for value in series]


def chart(series: pd.DataFrame) -> dict:
    return {
        "dates": stamps(series.index),
        "series": [{"name": str(name), "values": values(series[name])} for name in series],
    }


def signed(values: pd.Series, band=0) -> pd.Series:
    return pd.Series(
        np.where(values > band, 1.0, np.where(values < -band, -1.0, 0.0)), index=values.index
    ).where(values.notna())


def tail_vote(series: pd.Series, window=252, *, contrarian=True) -> pd.Series:
    rank = series.rolling(window, min_periods=int(window * 0.8)).rank(pct=True)
    vote = signed(rank - 0.5, 0.3)
    return -vote if contrarian else vote


def mean_vote(*votes: pd.Series) -> pd.Series:
    return signed(pd.concat(votes, axis=1).mean(axis=1))


def timing_votes(market: pd.DataFrame, observations: dict[str, pd.Series]) -> pd.DataFrame:
    close = market["close"]
    r = close.pct_change(fill_method=None)
    daily = {name: series.reindex(close.index) for name, series in observations.items()}
    erp = 100 / market["pe"].where(market["pe"] > 0) - daily["yield"]
    equity_value = tail_vote(erp, contrarian=False)
    dividend_value = tail_vote(daily["dividend"] - daily["yield"], contrarian=False)
    margin = daily["margin"]
    money = daily["money"]
    price_mean = close.rolling(20).mean()
    price_std = close.rolling(20).std(ddof=0)
    band = (close - price_mean) / price_std.replace(0, np.nan)
    turnover = daily["turnover"].where(daily["turnover"] > 0)
    volume = mean_vote(
        *[
            signed(r.rolling(5).sum() * (turnover / turnover.rolling(n).mean() - 1))
            for n in (20, 60)
        ]
    )
    daily_vol = turnover.rolling(60, min_periods=50).std()
    acceleration = signed((daily["limit"] - daily["limit"].rolling(20, min_periods=16).mean()) * r)
    high, low = market["high"], market["low"]
    up, down = high.diff(), -low.diff()
    direction_pos = up.where((up > down) & (up > 0), 0).where(up.notna())
    direction_neg = down.where((down > up) & (down > 0), 0).where(down.notna())
    average_range = (
        pd.concat(
            [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()],
            axis=1,
        )
        .max(axis=1)
        .ewm(alpha=1 / 20, min_periods=20, adjust=False)
        .mean()
    )
    di_pos = direction_pos.ewm(alpha=1 / 20, min_periods=20, adjust=False).mean() / average_range
    di_neg = direction_neg.ewm(alpha=1 / 20, min_periods=20, adjust=False).mean() / average_range
    dx = 100 * (di_pos - di_neg).abs() / (di_pos + di_neg).replace(0, np.nan)
    adx = dx.ewm(alpha=1 / 20, min_periods=20, adjust=False).mean()
    extreme_high = close.ge(close.rolling(20).max()).astype(float).where(price_mean.notna())
    trend = signed(di_pos - di_neg).where(adx >= 20, 0).where(adx.notna())
    columns = {
        "股权风险溢价": mean_vote(equity_value, dividend_value),
        "期权偏度": tail_vote(daily["skew"]),
        "期权活跃度PCR": np.nan,
        "期货会员持仓": np.nan,
        "ETF期权持仓PCR": np.nan,
        "杠杆资金": signed(
            margin.rolling(20, min_periods=16).mean() / margin.rolling(60, min_periods=50).mean()
            - 1,
            0.05,
        ),
        "主力资金": signed(money.rolling(5, min_periods=4).mean()),
        "价格": mean_vote(signed(band, 1), signed(close / price_mean - 1, 0.015)),
        "量能": volume,
        "异动": mean_vote(acceleration, tail_vote(daily_vol)),
        "趋势强度": mean_vote(trend, signed(extreme_high.rolling(20).mean() - 0.15, 0.08)),
        "期权隐波": tail_vote(daily["iv"]),
    }
    return pd.DataFrame(columns, index=close.index)


def timing_scores(votes: pd.DataFrame, close: pd.Series) -> tuple[pd.Series, pd.Series]:
    quality = votes.notna().sum(axis=1)
    a = votes.mean(axis=1).where(quality >= 5)
    returns = close.pct_change(fill_method=None)
    recent_up = close.pct_change(5, fill_method=None) >= 0
    legs = []
    for rising, sign in ((True, 1), (False, 1), (False, -1), (True, -1)):
        path = votes.eq(sign).mul(np.where(recent_up == rising, sign, 0), axis=0)
        outcome = path.shift(2).mul(returns, axis=0)
        mean = outcome.rolling(252, min_periods=126).mean()
        std = outcome.rolling(252, min_periods=126).std(ddof=0)
        # At t the most recent scored outcome is from t-1.
        sharpe = (mean / std.replace(0, np.nan)).shift(1).fillna(0).where(votes.notna())
        ranking = sharpe.rank(axis=1, method="first", ascending=False)
        limit = np.ceil(quality * 8 / 12).clip(upper=8).where(quality >= 5)
        selected = ranking.le(limit, axis=0)
        legs.append(
            path.where(selected).sum(axis=1, min_count=1).div(selected.sum(axis=1).clip(lower=1))
        )
    b = pd.concat(legs, axis=1).sum(axis=1, min_count=4).clip(-1, 1).where(quality >= 5)
    return a, b


def performance(returns: pd.Series, periods: int) -> dict:
    nav = (1 + returns).cumprod()
    drawdown = nav / nav.cummax().clip(lower=1) - 1
    annual = nav.iloc[-1] ** (periods / len(nav)) - 1
    volatility = returns.std(ddof=0) * np.sqrt(periods)
    maximum = drawdown.min()
    recent = returns[returns.index.year == returns.index[-1].year]
    weekly = returns.iloc[-(5 if periods == 252 else 1) :]
    keys = ("annual", "volatility", "drawdown", "sharpe", "calmar", "ytd", "week")
    metrics = values(
        (
            annual,
            volatility,
            maximum,
            returns.mean() * periods / volatility if volatility else np.nan,
            -annual / maximum if maximum < 0 else np.nan,
            (1 + recent).prod() - 1,
            (1 + weekly).prod() - 1,
        )
    )
    return dict(zip(keys, metrics, strict=True))


def backtest(returns: pd.DataFrame, periods=252) -> dict:
    frame = returns.dropna()
    if len(frame) < 20:
        raise ValueError("not enough common observations to publish a comparison")
    nav = (1 + frame).cumprod()
    pre_trade = returns.index[returns.index < frame.index[0]]
    if len(pre_trade):
        anchor = pd.DataFrame(1.0, index=pre_trade[-1:], columns=frame.columns)
        nav = pd.concat([anchor, nav])
    payload = chart(nav)
    payload["performance"] = [{"name": name, **performance(frame[name], periods)} for name in frame]
    return payload


def ma_share(series: pd.Series, *, inverse=False) -> pd.Series:
    means = {
        n: series.rolling(n).mean() for n in sorted({key for pair in MA_PAIRS for key in pair})
    }
    comparisons = [means[a] < means[b] if inverse else means[a] > means[b] for a, b in MA_PAIRS]
    return pd.concat(comparisons, axis=1).mean(axis=1).where(means[250].notna())


def threshold_vote(share: pd.Series) -> pd.Series:
    vote = pd.Series(
        np.select([share >= 0.55, share <= 0.45], [1.0, -1.0], default=0), index=share.index
    )
    return vote.where(share.notna())


def dividend_timing(
    dividend: pd.Series, market: pd.Series, term: pd.Series, repo: pd.Series
) -> dict:
    dates = dividend.index.intersection(market.index)
    dividend, market, term, repo = (
        series.reindex(dates) for series in (dividend, market, term, repo)
    )
    relative = dividend / market
    votes = pd.DataFrame(
        {
            "相对动量": threshold_vote(ma_share(relative)),
            "期限利差": threshold_vote(ma_share(term, inverse=True)),
            "回购成交量": threshold_vote(ma_share(repo)),
        }
    )
    total = votes.sum(axis=1, min_count=2)
    position = np.sign(total).replace(0, np.nan).ffill()
    position = position.where(total.notna())
    held = position.shift(2)
    r1, r2 = dividend.pct_change(fill_method=None), market.pct_change(fill_method=None)
    strategy = r1.where(held > 0, r2).where(held.notna())
    return {
        "curve": backtest(
            pd.DataFrame({"中证红利／中证全指择时": strategy, "50%红利＋50%全指": (r1 + r2) / 2})
        ),
        "votes": chart(votes.assign(模型方向=position).tail(10)),
        "repoAvailable": bool(votes["回购成交量"].notna().iloc[-1]),
    }


def size_timing(large: pd.DataFrame, small: pd.DataFrame) -> dict:
    dates = large.index.intersection(small.index)
    large, small = large.reindex(dates), small.reindex(dates)
    relative = small["close"] / large["close"]
    momentum_ranks, amount_ranks = [], []
    for n in (10, 20, 30, 40, 50, 60):
        momentum = small["close"].pct_change(n, fill_method=None) - large["close"].pct_change(
            n, fill_method=None
        )
        amount = small["amount"].rolling(n).sum() / large["amount"].rolling(n).sum()
        for frames, series in ((momentum_ranks, momentum), (amount_ranks, amount)):
            ranks = [series.rolling(w).rank(pct=True) for w in (756, 882, 1008, 1134, 1260)]
            frames.append(pd.concat(ranks, axis=1).mean(axis=1, skipna=False))

    def tails(frames):
        table = pd.concat(frames, axis=1)
        ranks = np.sort(table.to_numpy(), axis=1)
        return (
            pd.Series(ranks[:, :3].mean(axis=1), index=dates),
            pd.Series(ranks[:, -3:].mean(axis=1), index=dates),
        )

    large_mom, small_mom = tails(momentum_ranks)
    large_vol, small_vol = tails(amount_ranks)
    large_crowd, small_crowd = (large_mom + large_vol) / 2, (small_mom + small_vol) / 2
    crowded = ((large_crowd < 0.1) | (small_crowd > 0.9)).astype(float)
    crowded = crowded.where(large_crowd.notna() & small_crowd.notna()).rolling(20).max()
    fast = signed(relative.rolling(5).mean() / relative.rolling(20).mean() - 1, 0.003)
    slow = signed(relative.rolling(20).mean() / relative.rolling(60).mean() - 1, 0.003)
    signal = fast.where(crowded == 1, slow).where(crowded.notna())
    w = (1 + signal.shift(2)) / 2
    r1, r2 = (
        large["close"].pct_change(fill_method=None),
        small["close"].pct_change(fill_method=None),
    )
    return {
        "crowding": chart(
            pd.DataFrame({"大盘拥挤度": large_crowd, "小盘拥挤度": small_crowd}).dropna()
        ),
        "votes": chart(pd.DataFrame({"拥挤区间": crowded, "模型方向": signal}).tail(10)),
        "curve": backtest(
            pd.DataFrame(
                {"大小盘择时": r1 * (1 - w) + r2 * w, "50%沪深300＋50%中证2000": (r1 + r2) / 2}
            )
        ),
    }


def rotation_features(close: pd.DataFrame, amount: pd.DataFrame, pb: pd.DataFrame) -> dict:
    """Express the disclosed daily lookbacks on the common weekly input grid."""
    t = np.arange(11)
    fitted = 1 / 11 + (t - t.mean()) * (t[-1] - t.mean()) / ((t - t.mean()) ** 2).sum()
    trend_pb = pb.rolling(11).apply(lambda window: window @ fitted, raw=True)
    residual = pb - trend_pb
    z = (residual - residual.rolling(2).mean()) / residual.rolling(2).std(ddof=0).replace(0, np.nan)
    relative_price = (close / close.rolling(12).mean()).rolling(3).mean()
    beta = z.rolling(11).cov(relative_price) / relative_price.rolling(11).var().replace(0, np.nan)
    recent = close.pct_change(4, fill_method=None)
    long = close.pct_change(12, fill_method=None)
    volume = amount / amount.rolling(12).mean()
    features = {
        "估值与标准化价格回归": beta,
        "4周动量": recent,
        "12周动量": long,
        "动量加速度": recent - long / 3,
        "成交额活跃度": volume,
        "量价共振": volume * recent,
        "低估值": -pb,
        "风险调整动量": recent / close.pct_change(fill_method=None).rolling(12).std(),
        "弱势反转": -close.pct_change(fill_method=None),
    }
    return {
        name: data.replace([np.inf, -np.inf], np.nan).rank(axis=1, pct=True)
        for name, data in features.items()
    }


def rotation_objectives(factors: dict, outcomes: pd.DataFrame) -> pd.DataFrame:
    records = []
    truth = outcomes.rank(axis=1, pct=True)
    discount = 1 / np.log2(np.arange(2, 7))
    truth_matrix = truth.to_numpy()
    best = np.sort(truth_matrix, axis=1)[:, -5:][:, ::-1] @ discount
    for name, scores in factors.items():
        sample = scores.reindex(outcomes.index)
        corr = sample.corrwith(truth, axis=1).dropna()
        if len(corr) < 26:
            continue
        direction = 1 if corr.mean() >= 0 else -1
        matrix = (sample * direction).to_numpy()
        good = np.isfinite(matrix).sum(axis=1) >= 15
        order = np.argsort(np.where(np.isfinite(matrix), -matrix, np.inf), axis=1)[:, :5]
        top = np.take_along_axis(truth_matrix, order, axis=1) @ discount
        ndcg = (top[good] / best[good]).mean()
        records.append(
            {
                "name": name,
                "direction": direction,
                "ic": abs(corr.mean()),
                "win": (corr * direction > 0).mean(),
                "ndcg": ndcg,
            }
        )
    if not records:
        return pd.DataFrame()
    metrics = pd.DataFrame(records).set_index("name")
    metrics["quality"] = metrics[["ic", "win", "ndcg"]].rank(pct=True).mean(axis=1)
    return metrics.sort_values("quality", ascending=False)


def industry_rotation(close: pd.DataFrame, amount: pd.DataFrame, pb: pd.DataFrame) -> dict:
    factors = rotation_features(close, amount, pb)
    weekly_returns = close.pct_change(fill_method=None)
    future = weekly_returns.shift(-1)
    predictions = pd.Series(index=close.index, dtype=float)
    holdings = []
    evaluated = pd.DataFrame()
    active_quarter = None
    for i, day in enumerate(close.index):
        if i < 62:
            continue
        quarter = day.to_period("Q")
        if quarter != active_quarter:
            evaluated = rotation_objectives(factors, future.iloc[max(0, i - 52) : i]).head(5)
            active_quarter = quarter
        if evaluated.empty:
            continue
        rows = pd.concat(
            {name: factors[name].loc[day] * row["direction"] for name, row in evaluated.iterrows()},
            axis=1,
        )
        weights = evaluated["quality"] / evaluated["quality"].sum()
        score = rows.mul(weights, axis=1).sum(axis=1, min_count=len(evaluated))
        chosen = score.dropna().nlargest(5)
        if len(chosen) != 5:
            continue
        holdings.append({"date": day.strftime("%Y-%m-%d"), "names": chosen.index.tolist()})
        if i + 1 < len(close):
            predictions.iloc[i + 1] = weekly_returns.loc[close.index[i + 1], chosen.index].mean(
                skipna=False
            )
    weight = evaluated["quality"] / evaluated["quality"].sum()
    table = [
        {
            "name": name,
            "direction": int(row["direction"]),
            "ic": round(row["ic"], 4),
            "win": round(row["win"], 4),
            "ndcg": round(row["ndcg"], 4),
            "weight": round(weight[name], 6),
        }
        for name, row in evaluated.iterrows()
    ]
    return {
        "curve": backtest(
            pd.DataFrame({"行业轮动": predictions, "行业等权基准": weekly_returns.mean(axis=1)}), 52
        ),
        "holdings": holdings[-8:],
        "factors": table,
        "universe": len(close.columns),
    }


def etf_allocation(prices: pd.DataFrame, pmi: pd.Series, cpi: pd.Series, names: dict) -> dict:
    returns = prices.pct_change(fill_method=None)
    assets = list(prices.columns)
    strategy = pd.Series(index=prices.index, dtype=float)
    months = prices.groupby(prices.index.to_period("M")).tail(1).index[:-1]
    now = None
    fee = 0.0
    last_view = {}
    for day in prices.index:
        if now is not None:
            gross = now * (1 + returns.loc[day])
            current_value = gross.sum()
            strategy.loc[day] = current_value - 1 - fee
            now = gross / current_value
            fee = 0
        if day not in months:
            continue
        through = day.to_period("M") - 1
        pmi_slice, cpi_slice = pmi[pmi.index <= through].tail(4), cpi[cpi.index <= through].tail(4)
        history = returns.loc[:day].tail(63)
        if len(history.dropna()) < 63 or len(pmi_slice) != 4 or len(cpi_slice) != 4:
            continue
        growth = pmi_slice.iloc[-1] - pmi_slice.iloc[:-1].mean()
        inflation = cpi_slice.iloc[-1] - cpi_slice.iloc[:-1].mean()
        quadrant_budget = {}
        for label, symbols in QUADRANTS.items():
            sleeve = history[list(symbols)].mean(axis=1)
            downside = np.sqrt((sleeve.clip(upper=0) ** 2).mean()).clip(0.001)
            favored = (
                growth >= 0
                if label == "增长超预期"
                else growth < 0
                if label == "增长低于预期"
                else inflation >= 0
                if label == "通胀超预期"
                else inflation < 0
            )
            quadrant_budget[label] = (1.5 if favored else 1) / downside
        macro = pd.Series(0.0, index=assets)
        for label, symbols in QUADRANTS.items():
            macro.loc[list(symbols)] += (
                quadrant_budget[label] / sum(quadrant_budget.values()) / len(symbols)
            )
        momentum = (1 + history).prod() - 1
        risk = history.std().clip(lower=0.001)
        risk_budget = (1 + momentum.rank(pct=True)) / risk
        risk_budget /= risk_budget.sum()
        barbell = pd.Series(0.0, index=assets)
        barbell.loc[["510300", "513500"]] = 0.25
        barbell.loc[["511260", "511090", "518880"]] = 1 / 6
        target = (macro + risk_budget + barbell) / 3
        fee = (target if now is None else target - now).abs().sum() * 0.001
        now = target
        last_view = {
            "rebalance": day.strftime("%Y-%m-%d"),
            "macroPeriod": str(through),
            "growth": float(growth),
            "inflation": float(inflation),
            "allocations": [
                {"code": code, "name": names[code], "weight": round(w, 8)}
                for code, w in now.sort_values(ascending=False).items()
            ],
        }
    return {
        "curve": backtest(
            pd.DataFrame({"多资产ETF组合": strategy, "ETF等权基准": returns.mean(axis=1)})
        ),
        "view": last_view,
        "quadrants": [
            {"name": label, "assets": [names[code] for code in symbols]}
            for label, symbols in QUADRANTS.items()
        ],
    }
