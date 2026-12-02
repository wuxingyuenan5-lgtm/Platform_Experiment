"""Build one Huatai-style research snapshot from archived market observations."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.data_audit_calendar import cached_sessions
from app.research_a_share_repository import read_dashboard
from app.research_huatai_model import (
    DIMENSIONS,
    backtest,
    chart,
    dividend_timing,
    etf_allocation,
    industry_rotation,
    size_timing,
    timing_scores,
    timing_votes,
)
from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError

AS_OF = "2026-11-27"
ROOT = f"raw/research/huatai-timing/{AS_OF}/model"
EQUITY = "public/v1/equity"
MACRO = "public/v1/macro/series"
INDICES = {
    "000985": "中证全指",
    "000300": "沪深300",
    "000016": "上证50",
    "000905": "中证500",
    "000906": "中证800",
    "000852": "中证1000",
    "932000": "中证2000",
    "000001": "上证指数",
    "399001": "深证成指",
    "000688": "科创50",
    "399006": "创业板指",
}
FUNDS = {
    "510300": "沪深300ETF",
    "512100": "中证1000ETF",
    "159980": "有色ETF",
    "159981": "能源化工ETF",
    "159985": "豆粕ETF",
    "518880": "黄金ETF",
    "511260": "十年国债ETF",
    "511090": "三十年国债ETF",
    "512890": "红利低波ETF",
    "513500": "标普500ETF",
}


def number_series(rows, value: str, day="date") -> pd.Series:
    if not rows:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    frame = pd.DataFrame(rows)
    index = pd.to_datetime(frame[day]).dt.normalize()
    values = pd.to_numeric(frame[value], errors="coerce").to_numpy()
    series = pd.Series(values, index=index, dtype=float)
    if series.index.has_duplicates:
        raise ValueError(f"duplicate observations for {value}")
    return series.sort_index().loc[:AS_OF]


def macro(name: str) -> pd.Series:
    return number_series(read_local_json(f"{MACRO}/{name}.json")["observations"], "value")


def market(kind: str, code: str, sessions) -> pd.DataFrame:
    rows = read_local_json(f"{ROOT}/{kind}-{code}.json")["rows"]
    if not rows:
        raise ValueError(f"missing price archive for {code}")
    if isinstance(rows[0], dict):
        frame = pd.DataFrame(rows).rename(columns={"peg": "pe", "tradingValue": "amount"})
        frame.index = pd.to_datetime(frame["tradeDate"], format="%Y%m%d")
    else:
        frame = pd.DataFrame(rows, columns=["date", "open", "close", "high", "low", "amount"])
        frame.index = pd.to_datetime(frame["date"])
        frame["pe"] = np.nan
    columns = ["close", "open", "high", "low", "amount", "pe"]
    frame = frame[columns].apply(pd.to_numeric, errors="coerce").sort_index()
    if frame.index.has_duplicates:
        raise ValueError(f"duplicate archived sessions for {code}")
    frame = frame.loc[:AS_OF].reindex(sessions)
    if code == "000688":
        frame = frame.loc["2019-12-31":]
    if frame["close"].iloc[-1] <= 0 or not np.isfinite(frame["close"].iloc[-1]):
        raise ValueError(f"missing selected close for {code}")
    frame[columns] = frame[columns].where(frame[columns] > 0)
    return frame


def timing_observations() -> dict:
    data = read_local_json(f"{EQUITY}/cn-crowding-research.json")["sources"]
    options = read_local_json("public/v1/a-share/etf-option-iv.json")["rows"]
    first = {}
    for row in sorted(options, key=lambda r: (r["date"], r["month"])):
        if row["underlying"] == "510050":
            first.setdefault(row["date"], row)
    dashboard = read_dashboard()
    history = dashboard.model_dump(by_alias=True)["marketHistory"] if dashboard else []
    limit = []
    for row in history:
        fields = [row.get(key) for key in ("up", "down", "flat", "limitUp")]
        if all(value is not None for value in fields) and sum(fields[:3]) > 0:
            limit.append({"date": row["observedAt"], "value": fields[3] / sum(fields[:3])})
    return {
        "yield": macro("cn_treasury_10y"),
        "margin": macro("cn_margin_financing_buy"),
        "money": number_series(data["fundflow"]["data"], "value"),
        "turnover": number_series(data["turnover"]["data"], "value"),
        "limit": number_series(limit, "value"),
        "skew": macro("timing_50etf_skew"),
        "iv": number_series(list(first.values()), "value"),
    }


def timing(indices: dict, observed: dict, sessions) -> dict:
    recent = sessions[-11:]
    scores_a, scores_b, count = {}, {}, {}
    reference = {}
    for code, name in INDICES.items():
        price = indices[code].copy()
        try:
            records = read_local_json(f"{EQUITY}/sources/choice_index_{code}.json")["rows"]
        except ResearchProviderError as exc:
            if "local_data_not_found:" not in str(exc):
                raise
            records = []
        dividend = {"dividend": number_series(records, "dividend")}
        if records and price["pe"].notna().sum() == 0:
            price["pe"] = number_series(records, "pe").reindex(price.index)
        votes = timing_votes(price, {**observed, **dividend})
        a, b = timing_scores(votes, price["close"])
        scores_a[name], scores_b[name] = a.reindex(recent), b.reindex(recent)
        count[name] = int(votes.notna().sum(axis=1).iloc[-1])
        if code == "000985":
            changes = price["close"].pct_change(fill_method=None)
            reference = backtest(
                pd.DataFrame(
                    {
                        "中证全指": changes,
                        "多维打分模型 A": changes * np.sign(a.shift(2)),
                        "多维打分模型 B": changes * np.sign(b.shift(2)),
                    }
                )
            )
    return {
        "a": chart(pd.DataFrame(scores_a).iloc[::-1]),
        "b": chart(pd.DataFrame(scores_b).iloc[::-1]),
        "curve": reference,
        "coverage": count,
        "dimensions": [{"group": group, "name": name} for group, name in DIMENSIONS],
    }


def industries(as_of_session) -> dict:
    weekly = read_local_json(f"{EQUITY}/cn-crowding-industry.json")["data"]
    valuation = read_local_json(f"{EQUITY}/cn-industry-valuation.json")
    last_closes = read_local_json(f"{EQUITY}/cn-industry-strength.json")["closes"]
    prices, amounts, books = {}, {}, {}
    for source in weekly:
        code = source["code"].replace(".SI", ".SWI")
        name = valuation["catalogue"][code]
        history = source["history"]
        closes = number_series(history, "close").dropna()
        final_close = last_closes.get(code, {}).get(AS_OF)
        if final_close is not None:
            closes.loc[as_of_session] = float(final_close)
        prices[name] = closes.resample("W-FRI").last()
        amounts[name] = number_series(history, "amount").resample("W-FRI").last()
        pb = number_series(valuation["histories"][code], "pb")
        valuation_close = number_series(valuation["histories"][code], "close")
        book_value_index = valuation_close / pb.where(pb > 0)
        aligned = book_value_index.reindex(book_value_index.index.union(prices[name].index)).ffill()
        books[name] = prices[name] / aligned.reindex(prices[name].index)
    close = pd.DataFrame(prices).loc[:AS_OF].dropna()
    amount = pd.DataFrame(amounts).reindex(close.index)
    pb = pd.DataFrame(books).reindex(close.index)
    return industry_rotation(close, amount, pb)


def build() -> dict:
    sessions = pd.to_datetime(
        [day for day in cached_sessions(AS_OF) if "2016-01-01" <= day <= AS_OF]
    )
    if sessions.empty or sessions[-1].strftime("%Y-%m-%d") != AS_OF:
        raise ValueError("trading calendar does not include the requested session")
    indices = {code: market("index", code, sessions) for code in set(INDICES) | {"000922"}}
    observed = timing_observations()
    treasuries = [
        r
        for r in read_local_json(f"{ROOT}/treasury-1y.json")["rows"]
        if r["qxmc"] == "ChinaBond Government Bond Yield Curve"
    ]
    spread = observed["yield"].reindex(sessions) - number_series(
        treasuries, "oneYear", "workTime"
    ).reindex(sessions)
    tx = [market("etf", code, sessions)["close"].rename(code) for code in FUNDS]
    etfs = pd.concat(tx, axis=1).dropna()
    return {
        "asOf": AS_OF,
        "reportDate": "2026-11-29",
        "timing": timing(indices, observed, sessions),
        "dividend": dividend_timing(
            indices["000922"]["close"],
            indices["000985"]["close"],
            spread,
            pd.Series(np.nan, index=sessions),
        ),
        "size": size_timing(indices["000300"], indices["932000"]),
        "industry": industries(sessions[-1]),
        "etf": etf_allocation(
            etfs,
            macro("cn_manufacturing_pmi").to_period("M"),
            macro("cn_cpi_yoy").to_period("M"),
            FUNDS,
        ),
    }


if __name__ == "__main__":
    target = (
        Path(__file__).resolve().parents[2]
        / "platform-web/src/views/hedgeBoard/aShare/assets/huatai-timing.json"
    )
    snapshot = build()
    target.write_text(
        json.dumps(snapshot, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    for section in ("timing", "dividend", "size", "industry", "etf"):
        dates = snapshot[section]["curve"]["dates"]
        print(section, len(dates), dates[0], dates[-1])
