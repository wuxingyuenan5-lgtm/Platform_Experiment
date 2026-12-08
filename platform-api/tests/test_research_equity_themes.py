from datetime import date, timedelta
from decimal import Decimal

from app.research_equity_themes import build_themes, summarize, window_metrics


def history():
    return [
        {"date": (date(2026, 9, 1) + timedelta(days=i)).isoformat(), "value": 100 + i}
        for i in range(21)
    ]


def test_windows_require_every_benchmark_session_and_keep_null():
    points = history()
    days = [p["date"] for p in points]
    assert window_metrics(points, days, days[-1])["return20"] == 20
    assert window_metrics(points[1:], days, days[-1])["return20"] is None
    gap = [p for p in points if p != points[-3]]
    metrics = window_metrics(gap, days, days[-1])
    assert metrics["return1"] is not None
    assert metrics["return5"] is None and metrics["above20"] is None
    assert window_metrics(points[:-1], days, days[-1])["return1"] is None
    assert window_metrics(points, [], days[-1])["return20"] is None


def test_summary_deduplicates_members_and_ranks_each_window_by_coverage():
    rows = [{"code": str(i), "returnPct": i, "return20": i if i < 4 else None} for i in range(5)]
    result = summarize(rows + [rows[0]])
    assert result["expected"] == 5
    assert result["return20Count"] == 4 and result["return20Rankable"]
    assert result["return20"] == Decimal("1.5")
    assert not result["return5Rankable"] and result["return5"] is None
    rows[3]["return20"] = None
    assert not summarize(rows)["return20Rankable"]
    assert not summarize(rows[:2])["returnPctRankable"]


def test_etfs_are_separate_and_stale_stocks_do_not_enter_statistics(monkeypatch):
    import app.research_equity_themes as module

    monkeypatch.setattr(
        module, "US_THEMES", (("T", (("A", "ONE TWO"), ("B", "ONE THREE"))), ("Style", ()))
    )
    monkeypatch.setattr(module, "US_REFERENCES", {"T": [("ETF", "ETF", "partial", "scope", "url")]})
    points = history()
    end = points[-1]["date"]
    rows = {
        code: {"date": end, "status": "ready", "history": points}
        for code in ("ONE", "TWO", "THREE", "ETF")
    }
    rows["THREE"]["status"] = "stale"
    result = build_themes("us", rows, end, benchmark={"history": points})
    theme = result["items"][0]
    assert theme["expected"] == 3 and theme["return20Count"] == 2
    assert theme["relative20"] == 0
    assert theme["references"][0]["return20"] == 20
    assert all(m["code"] != "ETF" for m in theme["members"])
    assert result["items"][1]["expected"] == 0
    assert result["items"][1]["medianReturn"] is None


def test_us_projection_uses_retained_closed_history_but_rejects_missing_sessions(monkeypatch):
    from app import research_equity_observatory as module

    points = history()
    rows = [
        {
            "id": code,
            "symbol": code,
            "status": status,
            "asOf": "2026-09-22T13:00:00Z",
            "history": points,
            "name": code,
        }
        for code, status in (("SPY", "ready"), ("NVDA", "ready"), ("AMD", "stale"))
    ]
    rows.append({"id":"MSFT","symbol":"MSFT","status":"stale","history":points[:-1],"name":"MSFT"})
    monkeypatch.setattr(module, "read_dataset", lambda _: {"rows": rows, "status": "partial"})
    result = module.build_us("2026-09-22", {})
    assert result["date"] == points[-1]["date"]
    members = [m for t in result["themes"]["items"] for m in t["members"]]
    assert next(m for m in members if m["code"] == "NVDA")["return20"] == 20
    # A failed latest transport does not invalidate already stored, same-session closes.
    assert next(m for m in members if m["code"] == "AMD")["return20"] == 20
    assert next(m for m in members if m["code"] == "MSFT")["return20"] is None


def test_cn_catalog_merges_game_observation_and_drops_satellites():
    result = build_themes("cn", {}, "2026-11-28")
    assert len(result["items"]) == 13
    assert not any(item["kind"] == "satellite" for item in result["items"])
    ai = next(item for item in result["items"] if item["name"] == "AI／数字科技")
    games = {member["code"] for member in ai["members"] if member["segment"] == "游戏应用观察"}
    assert games == {"002555", "002558", "002624"}


def test_defense_profile_uses_down_days_and_never_bridges_price_gaps():
    from app.research_equity_styles import downside_profile

    days = [(date(2026, 9, 1) + timedelta(days=i)).isoformat() for i in range(61)]
    benchmark = {day: Decimal(100 if i % 2 == 0 else 95) for i, day in enumerate(days)}
    prices = {day: Decimal(100 if i % 2 == 0 else 98) for i, day in enumerate(days)}
    assert downside_profile(prices, benchmark, days) == {
        "drawdown60": Decimal("-2"),
        "downsideExcessAvg": Decimal("3"),
        "downsideSamples": 30,
    }
    prices.pop(days[2])
    assert downside_profile(prices, benchmark, days) == {
        "drawdown60": None,
        "downsideExcessAvg": Decimal("3"),
        "downsideSamples": 29,
    }


def test_cn_cycle_and_defense_use_the_standard_stock_basket_and_crowding_catalog():
    from app.research_theme_crowding import build_theme_crowding

    points = history()
    end = points[-1]["date"]
    catalog = {item["name"]: item for item in build_themes("cn", {}, end)["items"]}
    cycle = catalog["周期主题"]
    assert cycle["segments"] == ["全球商品定价", "国内工业需求", "地产与基建投资", "外需与运价"]
    cycle_codes = {member["code"] for member in cycle["members"]}
    assert {"600031", "603162", "600428"} <= cycle_codes
    assert not {"600547", "001337"} & cycle_codes
    assert "603056" not in {m["code"] for t in catalog.values() for m in t["members"]}
    defense_codes = {member["code"] for member in catalog["红利与防御"]["members"]}
    observations = {
        code: {"date": end, "status": "ready", "history": points}
        for code in cycle_codes | defense_codes
    }
    result = build_themes("cn", observations, end, benchmark={"history": points})
    items = {item["name"]: item for item in result["items"]}
    crowding = {
        item["name"]: item for item in build_theme_crowding({}, [], [], end)["items"]
    }

    assert len(cycle_codes) == 16
    assert len(defense_codes) == 16
    for name, codes, groups, etfs in (
        ("周期主题", cycle_codes, 4, {"512400", "512200", "516950"}),
        ("红利与防御", defense_codes, 5, {"515180", "512890", "515910", "560700"}),
    ):
        item = items[name]
        assert item["kind"] == "theme"
        assert {member["code"] for member in item["members"]} == codes
        assert item["expected"] == item["return20Count"] == len(codes)
        assert item["return20Rankable"]
        assert len(item["segments"]) == groups
        assert [segment["name"] for segment in item["segmentMetrics"]] == item["segments"]
        assert {ref["code"] for ref in item["references"]} == etfs
        assert not codes & etfs
        assert crowding[name]["expected"] == len(codes)
        assert [segment["name"] for segment in crowding[name]["segments"]] == item["segments"]



def test_defense_cash_yield_uses_paid_date_and_the_unadjusted_close():
    from app.research_equity_defense import cash_yields

    def event(paid, amount, announcement="2026-07-01"):
        return {
            "SECUCODE": "600036.SH", "SECURITYTYPE": "A股", "REPORTDATE": "2025-12-31",
            "DIVPAYDATE": paid, "DIVCASHPSBFTAX": amount, "DIVIMPLANNCDATE": announcement,
        }

    implemented = event("07/10/2026", 2)
    rows = [
        implemented, implemented,
        event("10/27/2025", 9),
        event("10/28/2026", 8),
        {**implemented, "SECURITYTYPE": "B股"},
    ]
    assert cash_yields(rows, {"600036": Decimal(40)}, ("600036",), "2026-10-27") == {
        "600036": {"value": Decimal(5), "date": "2026-10-27"},
    }
    assert cash_yields(rows + [event("07/10/2026", 1)], {"600036": Decimal(40)}, ("600036",), "2026-10-27") == {}


def test_rebalanced_catalog_exposes_member_roles_and_defense_metrics():
    points = [{"date": (date(2026, 9, 1) + timedelta(days=day)).isoformat(),
               "value": 100 - day} for day in range(61)]
    end = points[-1]["date"]
    rows = {"600036": {
        "date": end, "status": "ready", "history": points,
        "cashYield": {"value": Decimal("4.5"), "date": "2026-09-30"},
    }}
    payload = build_themes("cn", rows, end, benchmark={"history": points})
    themes = {item["name"]: item for item in payload["items"]}
    member = next(m for m in themes["红利与防御"]["members"] if m["code"] == "600036")
    assert member["defense"] == {
        "cashYield12m": Decimal("4.5"), "cashYieldDate": "2026-09-30",
        "drawdown60": Decimal(-60), "downsideExcessAvg": Decimal(0), "downsideSamples": 60,
    }
    assert next(m for m in themes["金融"]["members"] if m["code"] == "002142")["role"] == "城市商业银行"
    power = themes["电力／公用事业"]
    assert not any(m["code"] == "000967" for m in power["members"])
    assert power["relatedStocks"][0]["code"] == "000967"
