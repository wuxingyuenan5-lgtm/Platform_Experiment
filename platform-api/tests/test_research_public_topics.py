import hashlib
import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app import research_china_breakdown as breakdown
from app import research_index_composition as index
from app import research_macro_supplement as macro
from app import research_observation_basket as basket
from app import research_public_topics as topics


def test_only_exact_billboard_date_and_no_external_read(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(topics, "archived_limit_dates", lambda: ["2026-12-11", "2026-12-10"])
    topics._store("lhb/2026-12-11", {"date": "2026-12-11", "data": {"stocks": [{}]}})
    assert topics.read_topic("lhb")["date"] == "2026-12-11"
    result = topics.read_topic("lhb", "2026-12-10")
    assert result["data"] is None
    assert result["dates"] == ["2026-12-11"]
    for key in ("../other", "industry-pulse", "index-rebalance"):
        with pytest.raises(ValueError):
            topics.read_topic(key)


def test_failed_source_preserves_good_batch_and_new_session_overrides_backoff(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    days = ["2026-12-11"]
    calls = []

    def update(client):
        calls.append(days[0])
        if len(calls) == 2:
            raise ValueError("invalid upstream table")
        topics._store("lhb/" + days[0], {"date": days[0], "data": {"stocks": [{"name": "A"}]}})

    monkeypatch.setattr(topics, "archived_limit_dates", lambda: days)
    monkeypatch.setattr(topics, "JOBS", {"lhb": update})
    topics.refresh_due()
    good = topics._item("state/lhb")["successAt"]
    topics.refresh_due(force=True)
    topics.refresh_due()
    assert calls == ["2026-12-11"] * 2
    assert topics._item("state/lhb")["successAt"] == good
    assert topics.read_topic("lhb")["stale"]
    assert topics.read_topic("lhb")["data"]["stocks"][0]["name"] == "A"
    days.insert(0, "2026-12-14")
    topics.refresh_due()
    assert calls[-1] == "2026-12-14" and not topics.read_topic("lhb")["stale"]


def test_mixed_or_partial_billboard_is_rejected(monkeypatch):
    result = {"pages": 1, "count": 1, "data": [{"TRADE_DATE": "2026-12-10"}]}
    monkeypatch.setattr(topics, "_fetch", lambda *_: json.dumps({"result": result}))
    with pytest.raises(ValueError, match="partial or mixed"):
        topics._em_table(None, "report", "2026-12-11")
    result["count"] = 2
    with pytest.raises(ValueError, match="partial or mixed"):
        topics._em_table(None, "report", "2026-12-10")


def test_partial_index_never_implies_industry_weights_and_rotates_once(monkeypatch):
    monkeypatch.setattr(
        index, "read_dataset", lambda _: [{"securityCode": "000000", "swL1Name": "银行"}]
    )
    rows = [
        {
            "dateStr": "2026-12-11",
            "seccode": f"{i:06d}",
            "secname": "A",
            "weight": "2.15" if i < 10 else "--",
        }
        for i in range(50)
    ]

    def parse():
        return index.parse_weights(
            "399673", json.dumps({"code": 200, "data": {"rows": rows}}).encode()
        )

    latest = parse()
    previous = {**latest, "date": "2026-11-30"}
    item = index.composition("399673", latest, {"current": previous})
    assert index.composition("399673", latest, item)["previous"] == previous
    current = index.composition_view([item])[0]["current"]
    assert len(current["top"]) == 10 and current["industries"] == {}
    with pytest.raises(ValueError, match="regressed"):
        index.composition("399673", previous, item)
    rows[-1] = rows[0]
    with pytest.raises(ValueError, match="incomplete index"):
        parse()


def test_spread_matches_dates_and_deposit_changes_require_adjacent_months(monkeypatch):
    def read(path):
        code = path.split("/")[-1].split(".")[0]
        quotes = (
            [("2026-10-09", 1.5), ("2026-10-12", 1.52)]
            if code.startswith("cn")
            else [("2026-10-09", 4.9)]
        )
        return {
            "unit": "percent",
            "seriesId": code,
            "observations": [{"date": d, "value": v} for d, v in quotes],
        }

    monkeypatch.setattr(macro, "read_local_json", read)
    spread = macro.bond_spread()
    assert len(spread) == 1 and Decimal(spread[0]["spread"]) == Decimal("-340")
    records = {
        d: {"date": d, **dict.fromkeys(macro.DEPOSITS, str(i))}
        for i, d in enumerate(["2025-12-01", "2026-01-01", "2026-03-01"])
    }
    rows = macro.month_rows(records)
    assert rows[1]["termChange"] == "1" and "termChange" not in rows[2]


@pytest.mark.parametrize("width", [3, 4])
def test_home_price_tables_accept_january_and_regular_layouts(width):
    names = (
        "北京 上海 广州 深圳 天津 石家庄 太原 呼和浩特 沈阳 大连 长春 哈尔滨 "
        "南京 杭州 宁波 合肥 福州 厦门 南昌 济南 青岛 郑州 武汉 长沙 南宁 海口 "
        "重庆 成都 贵阳 昆明 西安 兰州 西宁 银川 乌鲁木齐"
    ).split() + [f"市{i}" for i in range(35)]

    def group(name, price):
        return "".join(f"<td>{v}</td>" for v in [name, price, *(["100"] * (width - 2))])

    rows = "".join(
        "<tr>" + group(names[i], "101") + group(names[i + 1], "99") + "</tr>"
        for i in range(0, 70, 2)
    )
    html = 2 * ("<table><tr><th>环比</th></tr>" + rows + "</table>")
    values = macro.parse_homes(html.encode())
    assert values["resaleDown"] == 35 and values["newUp"] == 35
    assert Decimal(values["newMean"]) == 0
    assert Decimal(values["resale2Yoy"]) == 0 and Decimal(values["new1Mom"]) == 0
    assert Decimal(values["new2Mom"]) == Decimal("0.0323")
    with pytest.raises(ValueError, match="incomplete"):
        macro.parse_homes(html.replace("上海", "北京").encode())


def test_basket_uses_common_days_only_and_does_not_drop_members(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))

    def stock(d, p):
        return SimpleNamespace(observed_at=f"2026-12-{d:02}", close=Decimal(p))

    def history(codes, limit_per_code):
        return {
            "600000": [stock(8, 10), stock(9, 11), stock(10, 12)],
            "000001": [stock(8, 5), stock(10, 4)],
        }

    monkeypatch.setattr(basket, "read_stored_stock_histories", history)
    monkeypatch.setattr(
        basket, "read_index_history", lambda code: [{"observedAt": "2026-12-08", "close": 3000}]
    )
    result = basket.observation_basket(["600000", "000001"])
    assert result["excludedDates"] == 1
    assert len(result["rows"]) == 2
    assert Decimal(result["rows"][-1]["basket"]) == 100
    assert result["rows"][-1]["benchmark"] is None
    missing = basket.observation_basket(["600000", "300001"])
    assert missing["missing"] == ["300001"] and not missing["rows"]
    for codes in [["600000"], ["600000", "600000"], ["600000", "01234"], ["600000", "../"]]:
        with pytest.raises(ValueError):
            basket.observation_basket(codes)


def test_existing_price_files_require_manifest_and_matching_hash(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    blob = json.dumps(
        {
            "code": 0,
            "data": {
                "sz000001": {"qfqday": [["2026-12-09", "10", "12"], ["2026-12-10", "11", "13"]]}
            },
        }
    ).encode()
    folder = tmp_path / "raw/equity/crowding_price_cache/2026-12-11"
    folder.mkdir(parents=True)
    (folder / "sz000001.json").write_bytes(blob)
    rows = {"000001": {}}
    for digest in ["bad", hashlib.sha256(blob).hexdigest()]:
        topics.write_local_json(
            "public/v1/equity/cn-crowding-price-breadth.json",
            {
                "universeDate": "2026-12-11",
                "manifest": [{"symbol": "sz000001", "provider": "tencent", "sha256": digest}],
            },
        )
        basket._include_archived_prices(rows)
        if digest == "bad":
            assert not rows["000001"]
    assert rows["000001"] == {"2026-12-09": Decimal("12"), "2026-12-10": Decimal("13")}


def test_china_prices_keep_yoy_and_mom_separate():
    rows = [
        ("", "环比涨跌幅", "同比涨跌幅"),
        ("居民消费价格", "-0.2", "0.6"),
        ("一、食品烟酒及在外餐饮", "-0.5", "1.5"),
        ("其中：猪肉", "-0.1", "-1.2"),
    ]
    content = (
        "<table>"
        + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
        + "</table>"
    )
    groups = breakdown.parse("cpi", "2026-11-01", content.encode())
    assert groups["总览"]["CPI"] == ["0.6", "-0.2"]
    assert groups["重点项"]["猪肉"] == ["-1.2", "-0.1"]
    with pytest.raises(ValueError):
        breakdown.parse("cpi", "2026-11-01", b"<html></html>")


def test_company_sizes_and_industry_commentary_exclude_monthly_changes():
    words = ["高技术制造业", "装备制造业", "消费品行业", "高耗能行业"]
    result = breakdown.listed_values(
        "高技术制造业和装备制造业PMI分别为50.9%和50.3%，上升1.1个百分点。", words
    )
    assert result == {"高技术制造业": ["50.9"], "装备制造业": ["50.3"]}
    assert breakdown.listed_values(
        "大、中、小型企业PMI分别为50.4%、48.8%和47.1%", ["大", "中", "小"]
    )["中"] == ["48.8"]
