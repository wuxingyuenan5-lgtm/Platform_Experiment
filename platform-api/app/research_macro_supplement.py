"""Additional source series for existing China macro charts."""

import io
import re
from datetime import date
from decimal import Decimal
from urllib.parse import urljoin

import openpyxl
from bs4 import BeautifulSoup

from app.research_local_data import read_local_json

PBC = "https://www.pbc.gov.cn/diaochatongjisi/116219/116319/index.html"
NBS = "https://www.stats.gov.cn/sj/zxfb/"
DEPOSITS = {
    "total": "各项存款",
    "household": "住户存款",
    "demand": "活期存款",
    "term": "定期及其他存款",
    "business": "非金融企业存款",
}


def _doc(content):
    return BeautifulSoup(content, "html.parser", from_encoding="utf-8")


def bank_years(content):
    links = [
        urljoin(PBC, a["href"])
        for a in _doc(content).select("a[href]")
        if a.get_text(strip=True) == "金融机构信贷收支统计"
    ]
    if not links:
        raise ValueError("no PBC years")
    return list(dict.fromkeys(links))


def bank_file(content):
    for link in _doc(content).select('a[href$=".xlsx"]'):
        if link.find_parent("tr").get_text(strip=True).startswith("金融机构人民币信贷收支表"):
            return urljoin(PBC, link["href"])
    raise ValueError("no RMB credit workbook")


def parse_bank(content):
    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        rows = list(workbook.active.iter_rows(max_row=24, values_only=True))
    finally:
        workbook.close()
    if "金融机构人民币信贷收支表" not in str(rows[0][0]):
        raise ValueError("invalid PBC workbook")
    labels = [str(row[0]).replace(" ", "") for row in rows]
    header = next(i for i, s in enumerate(labels) if "项目" in s)
    indices = {
        k: next(i for i, name in enumerate(labels) if v in name) for k, v in DEPOSITS.items()
    }
    if not indices["household"] < indices["demand"] < indices["term"] < indices["business"]:
        raise ValueError("incorrect household grouping")
    result = []
    for i, month in enumerate(rows[header][1:13], 1):
        if not rows[indices["total"]][i]:
            continue
        year = int(float(month))
        if round((float(month) - year) * 100) != i:
            raise ValueError("invalid month")
        values = {k: Decimal(str(rows[n][i])) for k, n in indices.items()}
        if min(values.values()) <= 0 or abs(
            values["household"] - values["demand"] - values["term"]
        ) > Decimal("0.05"):
            raise ValueError("invalid deposits")
        result.append(
            {"date": date(year, i, 1).isoformat(), **{k: str(v) for k, v in values.items()}}
        )
    if not result:
        raise ValueError("empty deposit series")
    return result


def month_rows(records):
    rows = []
    for period in sorted(records):
        year, m, _ = map(int, period.split("-"))
        prev = records.get(date(year if m > 1 else year - 1, m - 1 if m > 1 else 12, 1).isoformat())
        row = dict(records[period])
        if prev:
            for key in DEPOSITS:
                row[key + "Change"] = str(Decimal(row[key]) - Decimal(prev[key]))
        rows.append(row)
    return rows


def nbs_links(content):
    result = {}
    for a in _doc(content).select("a[href]"):
        title = re.sub(r"\s+", "", a.get_text(strip=True))
        if "70个大中城市商品住宅销售价格变动情况" in title:
            kind = "homes"
        elif re.search("全国房地产(市场|开发投资)基本情况", title):
            kind = "property"
        else:
            continue
        m = re.match(r"(\d{4})年(?:(?:1[—–\-至－])?(\d{1,2})月)?", title)
        if not m:
            continue
        period = date(int(m[1]), int(m[2] or 12), 1).isoformat()
        result[(kind, period)] = urljoin(NBS, a["href"])
    return result


def parse_homes(content):
    tables = _doc(content).find_all("table")
    result = {}
    # Report the arithmetic city mean and diffusion separately, not a weighted NBS composite.
    for key, table in zip(("new", "resale"), tables[:2], strict=True):
        if "环比" not in table.get_text(strip=True)[:35]:
            raise ValueError("missing MoM")
        values = {}
        annual = {}
        for row in table.select("tr"):
            cells = [re.sub(r"\s+", "", c.get_text(strip=True)) for c in row.select("td")]
            # January has no separate year-to-date column.
            if len(cells) not in (6, 8):
                continue
            for pos in (0, len(cells) // 2):
                if not re.fullmatch(r"\d+(\.\d+)?", cells[pos + 1]):
                    continue
                values[cells[pos]] = Decimal(cells[pos + 1]) - 100
                annual[cells[pos]] = Decimal(cells[pos + 2]) - 100
        if len(values) != 70 or not {"北京", "上海", "广州", "深圳"}.issubset(values):
            raise ValueError("incomplete city table")
        first = {"北京", "上海", "广州", "深圳"}
        second = set(
            "天津 石家庄 太原 呼和浩特 沈阳 大连 长春 哈尔滨 南京 杭州 宁波 合肥 "
            "福州 厦门 南昌 济南 青岛 郑州 武汉 长沙 南宁 海口 重庆 "
            "成都 贵阳 昆明 西安 兰州 西宁 银川 乌鲁木齐".split()
        )
        if not second.issubset(values):
            raise ValueError("incomplete tier coverage")
        for tier, cities in enumerate([set(values), first, second, set(values) - first - second]):
            for suffix, data in [("Mom", values), ("Yoy", annual)]:
                result[f"{key}{tier}{suffix}"] = str(
                    round(sum(data[c] for c in cities) / len(cities), 4)
                )
        result[key + "Mean"] = str(round(sum(values.values()) / 70, 4))
        result[key + "Up"] = sum(v > 0 for v in values.values())
        result[key + "Down"] = sum(v < 0 for v in values.values())
    return result


def parse_property(content):
    fields = {
        "investment": "房地产开发投资",
        "start": "房屋新开工面积",
        "area": "新建商品房销售面积",
        "sales": "新建商品房销售额",
        "construction": "房屋施工面积",
        "completion": "房屋竣工面积",
        "inventory": "商品房待售面积",
        "funds": "房地产开发企业本年到位资金",
        "mortgage": "个人按揭贷款",
        "resaleArea": "二手房交易网签面积",
    }
    result = {}
    for row in _doc(content).select("table tr"):
        cells = [re.sub(r"\s+", "", c.get_text(strip=True)) for c in row.select("td")]
        if len(cells) != 3:
            continue
        for key, label in fields.items():
            if cells[0].startswith(label) and key not in result:
                result[key] = str(Decimal(cells[1].replace(",", "")))
                if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cells[2]):
                    result[key + "Yoy"] = str(Decimal(cells[2]))
    if not {"inventory", "completion", "construction", "funds", "mortgage"}.issubset(result):
        raise ValueError("missing property fields")
    return result


def bond_spread():
    def yields(code):
        series = read_local_json("public/v1/macro/series/" + code + ".json")
        if series.get("unit") != "percent" or series.get("seriesId") != code:
            raise ValueError("yield unit")
        return {
            r["date"]: Decimal(str(r["value"]))
            for r in series["observations"]
            if r["value"] is not None
        }

    cn, us = yields("cn_treasury_10y"), yields("us_treasury_10y")
    rows = [
        {"date": day, "spread": str((cn[day] - us[day]) * 100)}
        for day in sorted(cn.keys() & us.keys())
    ]
    if not rows:
        raise ValueError("no overlapping bond dates")
    return rows


def housing_credit():
    def series(key, unit):
        data = read_local_json(f"public/v1/macro/series/{key}.json")
        if data["unit"] != unit or data["seriesId"] != key:
            raise ValueError("unexpected series")
        return {r["date"]: r["value"] for r in data["observations"] if r.get("value") is not None}

    one = series("cn_lpr_1y", "percent")
    five = series("cn_lpr_5y", "percent")
    loans = series("cn_new_rmb_loans", "cny_100million")
    policies = [
        ("2015-08-26", "3.25"),
        ("2022-10-01", "3.10"),
        ("2024-05-18", "2.85"),
        ("2025-05-08", "2.60"),
    ]
    rates = []
    for d in sorted((one.keys() & five.keys()) | {day for day, _ in policies[1:]}):
        if d < "2019-08-20":
            continue
        start, rate = next(v for v in reversed(policies) if v[0] <= d)
        row = {
            "date": d,
            "fund": rate,
            "effective": start,
            "qualityNote": f"公积金自 {start} 执行 · 中国人民银行",
        }
        if d in one and d in five:
            row.update(one=one[d], five=five[d])
        rates.append(row)
    history = [
        {"date": d, "loans": loans[d], "qualityNote": "中国人民银行 · 金融统计数据"}
        for d in sorted(loans)[-36:]
    ]
    # Separately sourced monthly releases. No imputation between reports.
    cities = [
        {
            "date": "2026-10-01",
            "bj": 13081,
            "sh": 25100,
            "all": "-0.61",
            "first": "-0.53",
            "second": "-0.72",
            "third": "-0.54",
            "beijing": "https://www.bjnews.com.cn/detail/1793622958169926.html",
            "prices": "https://www.cih-index.com/newenergy/detail/131900.html",
        },
        {
            "date": "2026-11-01",
            "bj": 14945,
            "sh": 26499,
            "shYoy": 15,
            "shYtd": 269363,
            "shYtdYoy": 16,
            "area": 1678,
            "areaMom": "12.1",
            "areaYtd": 17498,
            "areaYtdYoy": "8.8",
            "all": "-0.59",
            "first": "-0.47",
            "second": "-0.71",
            "third": "-0.52",
            "beijing": "https://www.beijing.gov.cn/fuwu/lqfw/gggs/202612/t20261202_4963141.html",
            "prices": "https://www.cih-index.com/report/detail/132573.html",
            "market": "https://www.fangchan.com/data/13/2026-12-07/7535521160377995696.html",
        },
    ]
    for r in cities:
        r["shanghai"] = "https://www.fangchan.com/data/13/2026-12-02/7533710529677038107.html"
    return {
        "date": max(rates[-1]["date"], history[-1]["date"], cities[-1]["date"]),
        "data": {"rates": rates, "loans": history, "cities": cities},
    }
