"""Read monthly National Bureau of Statistics releases and their accompanying analyses."""

import re
from datetime import date
from decimal import Decimal
from urllib.parse import urljoin

from app.research_macro_supplement import NBS, _doc

JD = "https://www.stats.gov.cn/sj/sjjd/"
KINDS = ("居民消费价格", "工业生产者", "中国采购经理指数")
KEYS = ("cpi", "ppi", "pmi")


def links(content, comment=False):
    result = {}
    for a in _doc(content).select("a[href]"):
        title = re.sub(r"\s+", "", a.get_text())
        m = re.search(
            r"(\d{4})年(\d{1,2})月份?(居民消费价格|工业生产者|中国采购经理指数|CPI)", title
        )
        if not m or (not comment and m.start() != 0):
            continue
        kind = "cpi" if m[3] == "CPI" else KEYS[KINDS.index(m[3])]
        if comment and kind == "ppi":
            continue
        key = (kind, date(int(m[1]), int(m[2]), 1).isoformat())
        result[key] = urljoin(JD if comment else NBS, a["href"])
    return result


def cells(table):
    return [
        [re.sub(r"\s+", "", td.get_text()) for td in row.select("td,th")]
        for row in table.select("tr")
    ]


def number(text):
    text = text.replace("－", "-").replace("−", "-")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
        return None
    return str(Decimal(text))


def prices(doc, kind):
    groups = {}
    section = "总览"
    rows = cells(doc.select_one("table"))
    if not any("环比" in "".join(row) and "同比" in "".join(row) for row in rows[:3]):
        raise ValueError("price table headers")
    for row in rows:
        if not row:
            continue
        label = row[0]
        if kind == "ppi" and "购进价格" in label:
            section = "购进价格"
        if kind == "ppi" and "主要行业" in label:
            section = "主要行业"
        if len(row) < 3 or number(row[2]) is None:
            continue
        if kind == "cpi" and "、" in label[:3]:
            section = "八大类"
        group = section
        if kind == "cpi" and section == "八大类" and "、" not in label[:3]:
            group = "重点项"
        name = re.sub(r"^(?:[一二三四五六七八]、|其中[：:])", "", label)
        name = {
            "居民消费价格": "CPI",
            "不包括食品和能源": "核心 CPI",
            "扣除食品和能源": "核心 CPI",
            "工业生产者出厂价格": "PPI",
            "工业生产者购进价格": "PPIRM",
        }.get(name, name)
        groups.setdefault(group, {})[name] = [number(row[2]), number(row[1])]
    if kind.upper() not in groups.get("总览", {}) or len(groups) < 3:
        raise ValueError("incomplete price release")
    if kind == "ppi":
        groups["总览"]["PPIRM"] = groups["购进价格"]["PPIRM"]
    return groups


def listed_values(text, words):
    result = {}
    names = "(?:" + "|".join(words) + ")"
    for m in re.finditer(
        r"("
        + names
        + r"(?:[、和及]"
        + names
        + r")*)(?:型企业|企业)?PMI(?:指数)?(?:分别|均)?为((?:\d+(?:\.\d+)?%[、和及]?)+)",
        text,
    ):
        labels = re.findall(names, m[1])
        values = re.findall(r"([\d.]+)%", m[2])
        if len(values) == len(labels):
            for name, value in zip(labels, values, strict=True):
                result[name] = [value]
    return result


def pmi(doc, day):
    text = re.sub(r"\s+", "", doc.get_text())
    target = date.fromisoformat(day)
    values = [{}, {}]
    for i, table in enumerate(doc.select("table")[:4]):
        rows = cells(table)
        header = next(r for r in rows if len(r) >= 5)
        labels = ["制造业 PMI", *header] if i == 0 else header[1:]
        row = next(r for r in rows if r and r[0] == f"{target.year}年{target.month}月")
        for name, value in zip(labels, row[1:], strict=True):
            if number(value) is None or not 0 <= Decimal(value) <= 100:
                raise ValueError("invalid PMI")
            values[i // 2][name] = [number(value)]
    if len(values[0]) != 14 or len(values[1]) != 10:
        raise ValueError("missing PMI series")
    sizes = listed_values(text, ["大", "中", "小", "大型", "中型", "小型"])
    sizes = {k[0] + "型企业": [v[0]] for k, v in sizes.items()}
    for k in ["建筑业", "服务业"]:
        m = re.search(k + r"商务活动指数为([\d.]+)%", text)
        if m:
            values[1][k] = [m[1]]
    composite = re.search(r"综合PMI产出指数为([\d.]+)%", text)
    if not composite:
        raise ValueError("missing composite")
    return {
        "制造业分项": values[0],
        "企业规模": sizes,
        "重点行业": {},
        "非制造业": values[1],
        "综合": {
            "综合 PMI 产出指数": [composite[1]],
            "制造业生产": values[0]["生产"],
            "非制造业商务活动": values[1]["商务活动"],
        },
    }


def interpret(groups, kind, content):
    text = re.sub(r"\s+", "", _doc(content).get_text())
    if kind == "pmi":
        groups["重点行业"] = listed_values(
            text, ["高技术制造业", "装备制造业", "消费品行业", "高耗能行业"]
        )
    if kind == "cpi":
        for i, match in enumerate(["同比", "环比"]):
            part = re.split("从" + match + "看", text)
            if len(part) < 2:
                continue
            block = re.split("从[同环]比看|二、", part[1])[0]
            for label in ("汽油", "能源"):
                m = re.search(
                    r"(?<!和)" + label + r"价格(?:由上月[^，。；]{1,14}转为)?(上涨|下降)([\d.]+)%",
                    block,
                )
                if m:
                    groups["重点项"].setdefault(label, [None, None])[i] = (
                        "-" if m[1] == "下降" else ""
                    ) + m[2]


def parse(kind, day, content):
    doc = _doc(content)
    if kind == "pmi":
        return pmi(doc, day)
    if not doc.select_one("table"):
        raise ValueError("missing price release")
    return prices(doc, kind)
