"""Rebuild the six-cycle page from stored series and the report's numeric reference."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.research_local_data import hedge_board_data_root, read_local_json
from app.research_provider_errors import ResearchProviderError
from app.research_six_cycle_model import (
    ASSET_WEIGHTS,
    SECTOR_WEIGHTS,
    factor_history,
    fiscal_transition,
    implied_cycle_probabilities,
    portfolio_replay,
    stage_returns,
    stages,
    var_forecast,
)

WEB = Path(__file__).resolve().parents[2] / "platform-web/src/views/hedgeBoard/macro"
MACRO = "public/v1/macro/series"
ARCHIVE = "raw/research/huatai-timing/2026-11-27/model"
POLICY = {
    "逆回购": "cn_omo_7d",
    "SLF": "cn_slf_7d",
    "MLF": "cn_mlf_1y",
    "准备金率": "cn_rrr_small",
    "准备金利率": "cn_required_reserve_interest",
    "贷款利率": "cn_lpr_1y",
    "存款利率": "cn_bank_deposit_1y",
}
PMI = {
    "中采制造业": "cn_manufacturing_pmi",
    "中采非制造业": "cn_nonmanufacturing_pmi",
    "财新／标普中国制造业": "timing_cn_private_manufacturing_pmi",
}
SECTORS = {
    "TMT": ["电子", "通信", "计算机", "传媒"],
    "消费": [
        "家用电器",
        "食品饮料",
        "农林牧渔",
        "医药生物",
        "商贸零售",
        "社会服务",
        "轻工制造",
        "纺织服饰",
    ],
    "制造": ["汽车", "国防军工", "机械设备", "电力设备", "建筑材料", "基础化工"],
    "周期": ["有色金属", "石油石化", "煤炭", "钢铁"],
    "金融": ["非银金融", "银行", "房地产"],
    "稳定": ["交通运输", "公用事业", "建筑装饰"],
}
STAGE_NAMES = ["信用扩张", "经济复苏", "货币退潮", "信用退潮", "经济放缓", "货币扩张"]


def read(path):
    try:
        return read_local_json(path)
    except ResearchProviderError:
        return {}


def numeric(rows):
    if not rows:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    index, values = zip(*rows, strict=True)
    series = pd.Series(
        pd.to_numeric(values, errors="coerce"), index=pd.to_datetime(index), dtype=float
    )
    return series[~series.index.duplicated(keep="last")].dropna().sort_index()


def macro(name):
    return numeric(
        [
            (row["date"], row["value"])
            for row in read(f"{MACRO}/{name}.json").get("observations", [])
        ]
    )


def archive(name):
    rows = read(f"{ARCHIVE}/{name}.json").get("rows", [])
    return numeric(
        [(r["tradeDate"], r["close"]) if isinstance(r, dict) else (r[0], r[2]) for r in rows]
    )


def serial(values):
    return [round(float(v), 6) if pd.notna(v) and np.isfinite(v) else None for v in values]


def panel(data, unit="", kind="line", title=None):
    index = data.index
    labels = (
        index.strftime("%Y-%m-%d").tolist()
        if isinstance(index, pd.DatetimeIndex)
        else list(map(str, index))
    )
    result = {
        "type": kind,
        "labels": labels,
        "unit": unit,
        "series": [{"name": name, "values": serial(data[name])} for name in data],
    }
    if title:
        result["title"] = title
    return result


def stats(nav, periods):
    nav = nav.dropna()
    if len(nav) < 2:
        return [None] * 4
    returns = nav.pct_change(fill_method=None).dropna()
    total = (nav.iloc[-1] / nav.iloc[0]) ** (periods / len(returns)) - 1
    vol = returns.std(ddof=0) * np.sqrt(periods)
    drawdown = (1 - nav / nav.cummax()).max()
    return serial([100 * total, 100 * vol, 100 * drawdown, total / vol if vol else None])


def blended_price(component):
    # Equal-weight component returns with no substitution across missing rows.
    prices = pd.concat(component, axis=1).dropna()
    if prices.shape[0] < 2:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    returns = prices.pct_change(fill_method=None).mean(axis=1, skipna=False)
    return (1 + returns.fillna(0)).cumprod()


def industry_prices():
    equity = "public/v1/equity"
    catalog = read(f"{equity}/cn-industry-valuation.json").get("catalogue", {})
    sources = read(f"{equity}/cn-crowding-industry.json").get("data", [])
    weekly = {
        catalog.get(s["code"].replace(".SI", ".SWI")): numeric(
            [(row["date"], row["close"]) for row in s.get("history", [])]
        )
        .resample("W-FRI")
        .last()
        for s in sources
        if s.get("history")
    }
    if not all(name in weekly for names in SECTORS.values() for name in names):
        return pd.DataFrame()
    return pd.DataFrame(
        {group: blended_price([weekly[name] for name in names]) for group, names in SECTORS.items()}
    )


def numeric_document(path, field="value", collection="observations"):
    return numeric([(row["date"], row[field]) for row in read(path).get(collection, [])])


def native_future(symbol):
    relative = "raw/research/market_price_history"
    suffix = symbol.replace("=", "_")
    files = sorted((hedge_board_data_root() / relative).glob(f"*-{suffix}.json"), reverse=True)
    for path in files:
        data = read(f"{relative}/{path.name}")
        if data.get("symbol") == symbol:
            return numeric(data["rows"])
    return numeric([])


def monthly_feature_prices():
    levels = {
        "A股": numeric_document("public/v1/equity/series/timing_all_share_close.json"),
        "成长": archive("index-399006"),
        "价值": numeric_document(
            "public/v1/equity/sources/choice_index_000922.json", "close", "rows"
        ),
        "国债": macro("cn_treasury_10y"),
        "原油": native_future("BZ=F"),
        "铜": native_future("HG=F"),
        "黄金": numeric_document("public/v1/commodity/series/xauusd_daily_close.json"),
        "人民币汇率": macro("usdcny"),
    }
    monthly = pd.DataFrame(
        {name: level.groupby(level.index.to_period("M")).last() for name, level in levels.items()}
    )
    if monthly.empty:
        return monthly
    monthly = monthly.reindex(pd.period_range(monthly.index.min(), monthly.index.max(), freq="M"))
    # Constant-duration price proxy, and USD commodities translated to RMB.
    price = monthly[["A股", "成长", "价值"]].copy()
    price["国债"] = np.exp(-8 * monthly["国债"] / 100)
    price["商品"] = np.sqrt(monthly["原油"] * monthly["铜"]) * monthly["人民币汇率"]
    price["黄金"] = monthly["黄金"] * monthly["人民币汇率"]
    return price


def archive_models(reference):
    state = reference["24"]["panels"][0]
    periods = pd.PeriodIndex(state["labels"], freq="M")
    reference_labels = pd.Series(state["series"][0]["values"], index=periods, dtype=float)
    reference_labels = reference_labels.loc[:"2024-11"]
    forecasts = reference["55"]["panels"]
    factors = pd.DataFrame(
        {
            item["title"]: pd.Series(
                item["series"][0]["values"], index=pd.PeriodIndex(item["labels"], freq="M")
            )
            for item in forecasts
        }
    ).loc[:"2024-11"]
    result = {"var": {}, "probabilities": None}
    fiscal = reference["53"]["panels"][0]
    fiscal_z = pd.Series(
        fiscal["series"][-1]["values"], index=pd.PeriodIndex(fiscal["labels"], freq="M")
    )
    fiscal_z = fiscal_z.reindex(reference_labels.index)
    result["fiscal"] = {
        str(threshold): panel(
            pd.DataFrame(
                {
                    "中国广义赤字率": fiscal_z,
                    "阶段7": fiscal_z.where(
                        fiscal_transition(reference_labels, fiscal_z, threshold).eq(7)
                    ),
                }
            ),
            "标准差",
        )
        for threshold in (0, 1, 2)
    }
    for lag in (1, 3, 6):
        future = var_forecast(factors, lag=lag, horizon=24)
        combined = pd.concat([factors, future])
        directions = pd.DataFrame(
            {
                "货币": np.sign(combined.iloc[:, 0]),
                "信用": np.sign(combined.iloc[:, 1].diff(3)),
                "增长": np.sign(combined.iloc[:, 2].diff(3)),
            }
        )
        future_phase = stages(directions, previous=int(reference_labels.iloc[-1])).loc[future.index]
        view = []
        for name in combined:
            date = combined.index[-(24 + 36) :]
            view.append(
                panel(
                    pd.DataFrame(
                        {
                            "研报历史曲线": factors[name].reindex(date),
                            "VAR重新估计": future[name].reindex(date),
                        }
                    ),
                    title=name,
                )
            )
        view.append(panel(future_phase.rename("重新估计的阶段").to_frame(), "阶段", "phase"))
        result["var"][str(lag)] = view
    features = monthly_feature_prices().pct_change(3, fill_method=None).dropna()
    target_month = pd.Period("2024-11", freq="M")
    try:
        probability = implied_cycle_probabilities(
            features.loc[: target_month - 1], reference_labels, features.loc[target_month]
        )
    except (KeyError, ValueError):
        result["probabilities"] = None
    else:
        result["probabilities"] = panel(
            pd.DataFrame({"复算概率": probability * 100}, index=STAGE_NAMES), "%", "bar"
        )
        trained = features.loc[: target_month - 1].index.intersection(
            reference_labels.dropna().index
        )
        result["probabilityCoverage"] = {
            "first": str(trained.min()),
            "last": str(trained.max()),
            "samples": len(trained),
            "target": str(target_month),
        }
    return result, reference_labels


def strategies(assets, style, industries, phase):
    base = np.ones_like(ASSET_WEIGHTS)
    style_weights = np.array([[1, 0]] * 3 + [[0, 1]] * 3, dtype=float)
    choices = [
        ("asset", assets, ASSET_WEIGHTS, 252),
        ("style", style, style_weights, 252),
        ("sector", industries, SECTOR_WEIGHTS, 52),
    ]
    result = {}
    for key, prices, weights, periods in choices:
        prices = prices.dropna()
        if prices.empty:
            continue
        direct, _ = portfolio_replay(prices, phase, weights, annually=periods)
        benchmark, _ = portfolio_replay(
            prices, phase, np.full_like(weights, 1 / prices.shape[1]), annually=periods
        )
        nav = pd.DataFrame({"周期配置": direct, "等权基准": benchmark}).dropna()
        if nav.empty:
            continue
        holdings = None
        if key == "asset":
            budget = base.copy()
            budget[:, 0] = [1.5, 1.5, 1.5, 0.75, 0.5, 0.5]
            risk, allocations = portfolio_replay(prices, phase, budget, risk_target=0.03)
            nav["3%目标波动组合"] = risk.reindex(nav.index)
            holdings = allocations.dropna().resample("ME").last().dropna() * 100
            holdings["现金"] = np.maximum(0, 100 - holdings.sum(axis=1))
        perf = [[name, *stats(nav[name], periods)] for name in nav]
        sampled = nav.resample("W-FRI").last().dropna(how="all")
        sample_phase = phase.reindex(prices.index).reindex(
            prices.groupby(prices.index.to_period("M")).tail(1).index
        )
        stage_perf = stage_returns(prices.reindex(sample_phase.index), sample_phase)
        stage_perf.index = STAGE_NAMES
        result[key] = {
            "nav": panel(sampled, "净值"),
            "performance": {
                "type": "table",
                "labels": ["组合", "年化收益%", "年化波动%", "最大回撤%", "夏普"],
                "rows": perf,
            },
            "stageReturns": panel(stage_perf, "%", "bar"),
            "weights": panel(holdings, "%", "stack")
            if holdings is not None and not holdings.empty
            else None,
        }
    return result


def main():
    reference = json.loads((WEB / "china-six-cycle-reference.json").read_text(encoding="utf-8"))
    tools = {label: macro(name) for label, name in POLICY.items()}
    markets = [macro(name) for name in ("cn_dr007", "cn_shibor_1w", "cn_treasury_1m")]
    loan = macro("timing_cn_long_loans")
    survey = {label: macro(name) for label, name in PMI.items()}
    assets = pd.DataFrame(
        {
            "沪深300ETF": archive("etf-510300"),
            "十年国债ETF": archive("etf-511260"),
            "黄金ETF": archive("etf-518880"),
        }
    )
    style = pd.DataFrame(
        {"创业板指": archive("index-399006"), "红利低波ETF": archive("etf-512890")}
    )
    available = [s for s in [*tools.values(), *markets, loan, *survey.values()] if not s.empty]
    days = pd.date_range("2007-01-01", max(s.index[-1] for s in available), freq="D")
    money, credit, growth, directions, active = factor_history(days, tools, markets, loan, survey)
    samples = days.to_series().groupby(days.to_period("M")).tail(1).index
    monthly_status = pd.concat([directions, active.rename("阶段"), money["覆盖"]], axis=1).reindex(
        samples
    )
    derived, archived_stages = archive_models(reference)
    traded = days.to_period("M")
    # An approximate month-end stage from the report enters the next month.
    archive_pos = archived_stages.reindex(traded - 1)
    archive_pos.index = days
    industry = industry_prices()
    result = {
        "asOf": days[-1].strftime("%Y-%m-%d"),
        "creditRange": [loan.index[0].strftime("%Y-%m"), loan.index[-1].strftime("%Y-%m")]
        if not loan.empty
        else [],
        "monthly": panel(monthly_status.loc["2010":]),
        "factorPanels": [
            panel(money[["标准货币因子", "可得工具代理"]].reindex(samples), title="货币扩散指数"),
            panel(credit.rename("中长期贷款脉冲").to_frame(), "%", title="信用脉冲"),
            panel(growth, "%", title="三条 PMI 脉冲"),
            panel(
                active.rename("平台阶段").to_frame().reindex(samples), "阶段", "phase", "六阶段识别"
            ),
        ],
        "policies": {
            "type": "table",
            "labels": ["政策工具", "最早观察", "最近观察"],
            "rows": [
                [
                    name,
                    *(
                        s.index[[0, -1]].strftime("%Y-%m-%d").tolist()
                        if not s.empty
                        else ["—", "—"]
                    ),
                ]
                for name, s in tools.items()
            ],
        },
        "local": strategies(assets, style, industry, active),
        "archive": strategies(
            assets.loc[:"2024-11-30"],
            style.loc[:"2024-11-30"],
            industry.loc[:"2024-11-30"],
            archive_pos,
        ),
        **derived,
    }
    (WEB / "china-six-cycle-model.json").write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Six-cycle snapshot through {result['asOf']}. Models: {list(result['local'])}; "
        f"archive: {list(result['archive'])}; logistic: {result['probabilities'] is not None}."
    )


if __name__ == "__main__":
    main()
