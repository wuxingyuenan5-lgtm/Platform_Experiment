"""US monthly BLS Table 1 and ISM releases, keyed by observation month."""

import re
from datetime import date
from decimal import Decimal
from urllib.parse import urljoin

from bs4 import BeautifulSoup

BLS = "https://www.bls.gov/news.release/"
PR = "https://www.prnewswire.com/news/institute-for-supply-management/"
REPORTS = "https://www.prnewswire.com/news-releases/"
MONTHS = (
    "january february march april may june july august september october november december".split()
)
CPI = {
    "总览": {
        "All items": "CPI",
        "All items less food and energy": "核心 CPI",
        "Food": "食品",
        "Energy": "能源",
        "Commodities less food and energy commodities": "核心商品",
        "Services less energy services": "非能源服务",
        "Shelter": "住房",
    },
    "食品与能源": {
        "Food at home": "家庭食品",
        "Food away from home": "外出就餐",
        "Cereals and bakery products": "谷物与烘焙食品",
        "Meats, poultry, fish, and eggs": "肉禽鱼蛋",
        "Dairy and related products": "乳制品",
        "Fruits and vegetables": "果蔬",
        "Nonalcoholic beverages and beverage materials": "非酒精饮料",
        "Other food at home": "其他家庭食品",
        "Energy commodities": "能源商品",
        "Fuel oil": "燃料油",
        "Motor fuel": "车用燃料",
        "Gasoline (all types)": "汽油",
        "Energy services": "能源服务",
        "Electricity": "电力",
        "Utility (piped) gas service": "管道燃气",
    },
    "核心商品": {
        "Commodities less food and energy commodities": "核心商品",
        "Apparel": "服装",
        "New vehicles": "新车",
        "Used cars and trucks": "二手车",
        "Medical care commodities": "医疗商品",
        "Alcoholic beverages": "酒精饮料",
        "Tobacco and smoking products": "烟草制品",
    },
    "住房与服务": {
        "Shelter": "住房",
        "Rent of primary residence": "主要居所租金",
        "Owners' equivalent rent of residences": "业主等价租金",
        "Medical care services": "医疗服务",
        "Physicians' services": "医生服务",
        "Hospital services": "医院服务",
        "Transportation services": "交通服务",
        "Motor vehicle maintenance and repair": "汽车维修保养",
        "Motor vehicle insurance": "汽车保险",
        "Airline fares": "机票",
    },
}
PPI = {
    "总览": {
        "FD4": "PPI",
        "FD49104": "核心 PPI",
        "FD49116": "剔除食品、能源和贸易服务",
        "FD41": "最终需求商品",
        "FD42": "最终需求服务",
        "FD43": "最终需求建筑",
    },
    "最终需求": {
        "FD411": "食品",
        "FD412": "能源",
        "FD413": "剔除食品和能源的商品",
        "FD423": "贸易服务",
        "FD422": "运输与仓储服务",
        "FD421": "其他最终需求服务",
        "FD431": "私人资本投资建筑",
        "FD432": "政府建筑",
    },
    "中间需求": {
        "ID61": "加工品",
        "ID611": "制造业原料及零部件",
        "ID612": "建筑材料及部件",
        "ID613": "加工燃料与润滑油",
        "ID62": "未加工品",
        "ID621": "未加工食品与饲料",
        "ID622": "未加工非食品原料",
        "ID6222": "未加工燃料",
        "ID63": "服务",
        "ID633": "贸易服务",
        "ID632": "运输仓储服务",
        "ID64": "建筑",
    },
    "生产阶段": {f"ID5{i}": f"第{i}阶段中间需求" for i in range(1, 5)},
}
ISM = {
    "production": "生产",
    "business activity": "商业活动",
    "new orders": "新订单",
    "employment": "就业",
    "supplier deliveries": "供应商交付",
    "inventories": "库存",
    "customers' inventories": "客户库存",
    "prices": "价格",
    "backlog of orders": "积压订单",
    "new export orders": "新出口订单",
    "imports": "进口",
    "inventory sentiment": "库存情绪",
}


def month(text):
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(20\d\d)\b", text.lower())
    if not m:
        raise ValueError("unknown release month")
    return date(int(m[2]), MONTHS.index(m[1]) + 1, 1).isoformat()


def clean(node):
    return " ".join(node.get_text(" ", strip=True).replace("’", "'").split())


def number(s):
    s = s.replace("−", "-")
    return str(Decimal(s)) if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", s) else None


def prices(key, raw):
    cpi = key == "us-cpi"
    token = b"cpipress1" if cpi else b"ppi_nrtable1"
    start = raw.find(b'id="' + token + b'"')
    if start < 0:
        raise ValueError("missing BLS table")
    table = BeautifulSoup(
        raw[raw.rfind(b"<table", 0, start) : raw.find(b"</table>", start) + 8],
        "html.parser",
        from_encoding="utf-8",
    ).table
    day = month(clean(table.caption))
    header = clean(table).lower()[:520]
    if "unadjusted" not in header or "seasonally adjusted" not in header:
        raise ValueError("unrecognized BLS units")
    data = {}
    for tr in table.select("tr"):
        row = [clean(c) for c in tr.select("th,td")]
        if len(row) != 10:
            continue
        code = re.sub(r"\s*\(\s*\d+\s*\)", "", row[0]).strip() if cpi else row[1] + row[2]
        data[code] = [number(row[5 if cpi else 4]), number(row[-1])]
    groups = {
        g: {name: data[k] for k, name in keys.items() if k in data}
        for g, keys in (CPI if cpi else PPI).items()
    }
    if (
        not all(groups.values())
        or not any(groups["总览"].get(key[3:].upper(), []))
        or len(groups["总览"]) < 5
    ):
        raise ValueError("incomplete BLS table")
    return {"date": day, "groups": groups}


def ism_links(raw):
    doc = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    result = {}
    for a in doc.select("a[href]"):
        url = urljoin(PR, a["href"])
        if not url.startswith(REPORTS):
            continue
        m = re.match(r"(manufacturing|services)-pmi-at-.*?-(\w+)-(20\d\d)-", url[len(REPORTS) :])
        if m and m[2] in MONTHS:
            result[(month(m[2] + " " + m[3]), m[1])] = url
    return result


def ism(raw, day, sector):
    doc = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    table = next((t for t in doc.select("table") if "AT A GLANCE" in clean(t)[:130].upper()), None)
    if not table or month(clean(table)[:210]) != day or sector not in clean(table)[:90].lower():
        raise ValueError("ISM date or sector mismatch")
    result = {}
    headline = "制造业 PMI" if sector == "manufacturing" else "服务业 PMI"
    for tr in table.select("tr"):
        cells = tr.select("td,th")
        if len(cells) < 3:
            continue
        k = clean(cells[0]).lower().replace("®", "").strip()
        if k.startswith("business activity"):
            k = "business activity"
        label = headline if k == sector + " pmi" else ISM.get(k)
        val = number(clean(cells[1]))
        if label and val is not None and 0 <= Decimal(val) <= 100:
            result[label] = [val]
    if len(result) < 10 or not {headline, "就业", "新订单", "价格"}.issubset(result):
        raise ValueError("partial ISM release")
    return result


def price_links(kind, raw):
    doc = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    links = list(
        dict.fromkeys(
            urljoin(BLS, a["href"])
            for a in doc.select("a[href]")
            if re.fullmatch(r"/news.release/archives/" + kind + r"_\d{8}\.htm", a["href"])
        )
    )
    if not links:
        raise ValueError("BLS archive unavailable")
    return links[:46]
