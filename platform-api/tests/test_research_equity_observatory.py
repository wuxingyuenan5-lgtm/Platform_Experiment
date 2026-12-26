import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx

from app.research_equity_observatory import _hk_common_close
from app.research_equity_metrics import (
    cn_structure,
    credit_impulse,
    distribution,
    hk_composite,
    month_shift,
    monthly_yoy,
    percentile,
    rolling_rank,
    theme_observations,
    trend,
)
from app.research_equity_sources import collect_one, parse_multpl, publish_artifact, read_artifact


def test_hk_common_close_uses_same_cutoff_without_compressing_missing_sessions():
    def series(key, values):
        return {"id": key, "history": [
            {"date": f"2026-12-{n:02d}", "value": v} for n, v in enumerate(values, 1)
        ]}

    a = series("a", [10, 10, 11, 10, 11, 12, 20])
    b = series("b", [10, None, 12, 13, 14, 15, None])
    aligned = _hk_common_close([a, b])
    assert aligned["date"] == "2026-12-06"
    from starlette.responses import JSONResponse

    assert JSONResponse(aligned).status_code == 200
    assert aligned["metrics"]["a"]["value"] == "12"
    assert Decimal(aligned["metrics"]["a"]["return5"]) == 20
    assert aligned["metrics"]["b"]["return5"] is None
    assert aligned["metrics"]["b"]["returnPct"] is not None
    assert a["history"][-1]["value"] == 20
    assert _hk_common_close([a, series("empty", [])]) is None
    assert _hk_common_close([]) is None


def test_missing_negative_book_and_pe_are_not_zero_or_cheap():
    result = distribution(
        [
            {"pb": "0.8", "peTtm": "10"},
            {"pb": "-1", "peTtm": "-3"},
            {"pb": None},
            {"pb": "2", "peTtm": "30"},
        ]
    )
    assert result["belowBookPct"] == 50
    assert result["pbCount"] == 2
    assert result["nonpositivePbCount"] == 1
    assert result["medianPe"] == 20
    assert distribution([{}])["belowBookPct"] is None


def test_percentiles_have_minimum_and_neutral_ties():
    assert percentile([1] * 59, 1) is None
    assert percentile([1] * 60, 1) == 50
    rows = [{"date": "2020-01-01", "pe": 1000}, {"date": "2026-01-01", "pe": 10}]
    assert rolling_rank(rows, "pe", 1) == {
        "value": Decimal(50),
        "count": 1,
        "start": "2026-01-01",
        "end": "2026-01-01",
    }


def test_close_top_five_percent_turnover_share():
    rows = [
        {"observedAt": "2026-11-20T07:00:00Z", "securityCode": str(index), "turnoverYuan": amount}
        for index, amount in enumerate([80, 10, *([1] * 19), 0])
    ]
    structure, _ = cn_structure(rows, [])
    assert structure["market"]["top5PctAmountShare"] == Decimal(80) / Decimal(109) * 100
    rows[-1]["turnoverYuan"] = None
    assert "top5PctAmountShare" not in cn_structure(rows, [])[0]["market"]


def test_mixed_date_and_hk_stocks_do_not_pollute_cn_distribution():
    rows = [
        {"securityCode": "000001", "observedAt": "2026-10-15T07:01:00Z", "pb": "0.8"},
        {"securityCode": "000002", "observedAt": "2026-10-14T07:00:00Z", "pb": "0.1"},
        {
            "securityCode": "00700",
            "observedAt": "2026-10-15T08:00:00Z",
            "currency": "HKD",
            "pb": "0.1",
        },
    ]
    result, aligned = cn_structure(rows, [])
    assert len(aligned) == 1 and result["market"]["count"] == 1
    assert result["closed"] is True
    rows[0]["observedAt"] = "2026-10-15T06:59:00Z"
    assert cn_structure(rows, [])[0]["closed"] is False


def test_monthly_yoy_requires_exact_prior_month_not_previous_record():
    assert monthly_yoy({"2025-01": Decimal(100), "2026-02": Decimal(150)}) == {}
    assert monthly_yoy({"2025-02": Decimal(100), "2026-02": Decimal(150)})["2026-02"] == 50


def test_credit_pulse_uses_nominal_rolling_gdp_and_no_partial_year_flow():
    tsf = {month_shift("2021-01", i): Decimal(10) for i in range(48)}
    gdp = {f"{y}-{m:02d}": Decimal(m * 100) for y in range(2020, 2025) for m in (3, 6, 9, 12)}
    values = credit_impulse(tsf, gdp)
    assert values and set(values.values()) == {0}
    del tsf["2024-11"]
    assert "2024-12" not in credit_impulse(tsf, gdp)


def test_hk_missing_component_never_reweights_remaining_three():
    base = {month_shift("2020-01", i): Decimal(i) for i in range(60)}
    assert hk_composite({"m2": base, "ppi": base, "retail": base}, "2025-02-01")["value"] is None
    result = hk_composite(dict.fromkeys(["m2", "ppi", "retail", "credit"], base), "2025-02-01")
    assert result["value"] is not None
    assert sum(result["history"][-1]["contributions"].values()) == result["value"]
    assert all(r["weight"] == 25 for r in result["components"])


def test_theme_cross_membership_is_explicit_and_old_quotes_excluded():
    result = theme_observations(
        "us",
        {"AMZN": {"name": "Amazon", "date": "2026-10-14", "status": "ready", "returnPct": 3}},
        "2026-10-15",
    )
    assert all(t["covered"] == 0 for t in result["items"])
    amazon = [r for t in result["items"] for r in t["members"] if r["code"] == "AMZN"]
    assert all(r["themeCount"] == 2 for r in amazon)


def test_trend_minimum_and_null_values():
    assert trend([{"date": "2026-01-01", "value": 10}])["above200"] is None
    assert trend([{"date": "2026-01-01", "value": None}])["count"] == 0


def test_multpl_estimates_are_retained_and_marked():
    rows = parse_multpl(
        '<table id="datatable"><tr><td>Oct 14, 2026</td><td><abbr>†</abbr>26.34</td></tr></table>'
    )
    assert rows == [{"date": "2026-10-14", "pe": Decimal("26.34"), "estimated": True}]


def test_pbc_months_units_and_blank_future_cells():
    import io

    import pandas as pd
    import pytest

    from app.research_equity_sources import parse_pbc_tsf

    def workbook(unit):
        buf = io.BytesIO()
        pd.DataFrame(
            [
                ["社会融资规模增量统计表", None],
                [unit, None],
                [2025.01, 100],
                [2025.1, -20],
                [2025.11, None],
            ]
        ).to_excel(buf, header=False, index=False)
        return buf.getvalue()

    assert parse_pbc_tsf(workbook("单位：亿元人民币")) == [
        {"date": "2025-01", "value": Decimal(100)},
        {"date": "2025-10", "value": Decimal(-20)},
    ]
    with pytest.raises(ValueError, match="schema"):
        parse_pbc_tsf(workbook("单位：万亿元人民币"))


def test_monthly_freshness_uses_period_end():
    from app.research_equity_observatory import source_state

    doc = {"status": "ready", "observationDate": "2026-06"}
    assert source_state(doc, "2026-10-16", True) == "ready"
    assert source_state(doc, "2026-10-20", True) == "stale"


def test_pbc_discovery_archives_documents_and_preserves_row_provenance(tmp_path, monkeypatch):
    import io

    import pandas as pd

    from app.research_equity_sources import PBC_URL

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    buf = io.BytesIO()
    pd.DataFrame(
        [["社会融资规模增量统计表", None], ["单位：亿元人民币", None], [2025.01, 100]]
    ).to_excel(buf, header=False, index=False)
    paths = []

    def respond(request):
        paths.append(request.url.path)
        content = {
            "/diaochatongjisi/116219/index.html": (
                f'<a href="/year">{datetime.now(UTC).year}年统计数据</a>'.encode()
            ),
            "/year": '<a href="/flow">社会融资规模</a>'.encode(),
            "/flow": b'<a href="/flow.xlsx">xls</a>',
            "/flow.xlsx": buf.getvalue(),
        }[request.url.path]
        return httpx.Response(200, content=content)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await collect_one(
                client,
                {"id": "cn_tsf_pbc", "name": "PBC", "url": PBC_URL, "kind": "pbc_tsf"},
                force=True,
            )

    result = asyncio.run(run())
    assert result["status"] == "ready" and len(paths) == 4
    assert len(result["rawDocuments"]) == 4
    assert result["rows"][0]["sourceUrl"] == "https://www.pbc.gov.cn/flow.xlsx"
    assert result["acquisitionMethod"] == "http"


def test_csi_history_preserves_precision_and_updates_incrementally(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    queries = []

    def respond(request):
        queries.append(dict(request.url.params))
        return httpx.Response(
            200,
            content=b'{"success":true,"data":[{"indexCode":"000300","tradeDate":"20250102","peg":12.12345678,"close":4000}]}',
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            spec = {
                "id": "test",
                "name": "CSI",
                "url": "https://example.org",
                "kind": "csi_history",
                "code": "000300",
            }
            await collect_one(client, spec, force=True)
            return await collect_one(client, spec, force=True)

    result = asyncio.run(run())
    assert result["status"] == "ready" and len(result["rows"]) == 1
    assert str(result["rows"][0]["pe"]) == "12.12345678"
    assert queries[-1]["startDate"] == "20241226"


def test_csi_history_keeps_separate_valuation_samples():
    from app.research_equity_observatory import valuations

    result = valuations(
        {
            "csi_history_000300": {"rows": [{"date": "2026-10-15", "pe": "12.87"}]},
            "csi_000300": {"rows": [{"date": "2026-10-15", "pe": "14.16"}]},
        },
        "cn",
        "2026-10-16",
    )
    rows = {r["id"]: r for r in result}
    assert rows["csi_history_000300"]["pe"] == "12.87"
    assert rows["csi_000300"]["pe"] == "14.16"
    assert rows["csi_history_000300"]["peRank"]["count"] == 1


def test_official_tsf_revision_wins_without_mutating_archived_history(monkeypatch):
    from app import research_equity_observatory as module

    received = {}

    def capture(tsf, gdp):
        received.update(tsf)
        return {}

    monkeypatch.setattr(module, "credit_impulse", capture)
    history = {"rows": [{"date": "2026-04", "value": "6245"}]}
    official = {
        "rows": [{"date": "2026-04", "value": "6238"}, {"date": "2026-09", "value": "35476"}]
    }
    module.build_hk("2026-10-16", {"cn_tsf": history, "cn_tsf_pbc": official})
    assert received == {"2026-04": Decimal(6238), "2026-09": Decimal(35476)}
    assert history["rows"][0]["value"] == "6245"


def test_failed_collection_retains_source_date_and_last_success(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    old = {
        "rows": [{"date": "2026-01", "value": "1"}],
        "observationDate": "2026-01",
        "fetchedAt": "2026-02-01T00:00:00+00:00",
        "status": "ready",
    }
    publish_artifact("sources/test", old)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(503))
        ) as client:
            return await collect_one(
                client, {"id": "test", "name": "test", "url": "https://example.org"}, force=True
            )

    result = asyncio.run(run())
    assert result["status"] == "stale"
    assert result["rows"] == old["rows"] and result["fetchedAt"] == old["fetchedAt"]
    assert read_artifact("sources/test")["observationDate"] == "2026-01"


def test_collection_idempotence_and_annual_hkma_rows_excluded(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    payload = {
        "header": {"success": True},
        "result": {
            "records": [
                {"end_of_month": "2025-00", "m2_total": 20},
                {"end_of_month": "2025-12", "m2_total": 20},
            ]
        },
    }

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        ) as client:
            spec = {"id": "test", "name": "test", "url": "https://example.org", "kind": "hkma"}
            await collect_one(client, spec, force=True)
            return await collect_one(client, spec, force=True)

    result = asyncio.run(run())
    assert len(result["rows"]) == 1 and result["rows"][0]["date"] == "2025-12"
    assert len(list(tmp_path.rglob("*.bin"))) == 1


def test_reader_never_fetches_and_detects_producer_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    from app.research_equity_observatory import read_equity_observatory

    publish_artifact(
        "cn", {"market": "cn", "status": "ready", "generatedAt": datetime.now(UTC).isoformat()}
    )
    publish_artifact("health", {"markets": {"cn": {"status": "error"}}})
    assert read_equity_observatory("cn")["status"] == "stale"
    assert read_equity_observatory("us")["status"] == "no_data"


def test_source_regression_retains_last_success(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    old = {
        "rows": [{"date": "2026-06", "value": "2"}],
        "observationDate": "2026-06",
        "fetchedAt": "2026-07-01T00:00:00+00:00",
    }
    publish_artifact("sources/test", old)
    payload = {
        "header": {"success": True},
        "result": {"records": [{"end_of_month": "2026-05", "m2_total": 1}]},
    }

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
        ) as client:
            return await collect_one(
                client,
                {"id": "test", "name": "test", "url": "https://example.org", "kind": "hkma"},
                force=True,
            )

    result = asyncio.run(run())
    assert result["status"] == "stale"
    assert result["rows"] == old["rows"]
    assert result["fetchedAt"] == old["fetchedAt"]


def test_projection_failure_keeps_other_market_and_last_good(tmp_path, monkeypatch):
    from app import research_equity_observatory as module

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    old = {"market": "cn", "status": "ready", "date": "2026-01-01"}
    publish_artifact("cn", old)

    def broken(*args):
        raise ValueError("bad source")

    monkeypatch.setattr(module, "build_cn", broken)
    monkeypatch.setattr(module, "build_us", lambda *_: {"market": "us", "status": "ready"})
    result = module.produce_local({})
    assert result["cn"]["status"] == "partial" and result["us"]["status"] == "ready"
    kept = read_artifact("cn")
    assert kept["date"] == old["date"]
    assert kept["sectionStatus"]["market"] == "stale"


def test_missing_industry_amount_stays_null():
    rows = [{"securityCode": "000001", "observedAt": "2026-01-01T07:00:00Z"}]
    memberships = [{"securityCode": "000001", "swL1Code": "a", "swL1Name": "a"}]
    assert cn_structure(rows, memberships)[0]["industries"][0]["amountSharePct"] is None


def test_reader_handle_is_closed_before_atomic_publication(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from app import research_equity_sources as module

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    publish_artifact("test", {"value": Decimal("1.2300")})
    original = module.read_local_json
    opened, release = Event(), Event()

    def holding_reader(path):
        opened.set()
        assert release.wait(3)
        return original(path)

    monkeypatch.setattr(module, "read_local_json", holding_reader)
    with ThreadPoolExecutor(max_workers=2) as pool:
        read = pool.submit(read_artifact, "test")
        assert opened.wait(3)
        write = pool.submit(publish_artifact, "test", {"value": Decimal("2.3400")})
        try:
            assert not write.done()
        finally:
            release.set()
        assert read.result()["value"] == "1.2300"
        write.result()
    assert read_artifact("test")["value"] == "2.3400"


def test_persistent_publication_failure_is_not_silently_accepted(monkeypatch):
    import pytest

    from app import research_equity_sources as module

    calls = []

    def denied(*args):
        calls.append(1)
        raise PermissionError("access denied")

    monkeypatch.setattr(module, "write_local_json", denied)
    with pytest.raises(PermissionError):
        publish_artifact("test", {"value": 1})
    assert len(calls) == 1


def test_hk_composite_keeps_value_but_marks_failed_dependency_stale(monkeypatch):
    from app import research_equity_observatory as module

    monkeypatch.setattr(
        module,
        "hk_composite",
        lambda *_: {
            "status": "ready",
            "value": Decimal("1"),
            "components": [{"id": k} for k in ("m2", "ppi", "retail", "credit")],
        },
    )
    sources = {
        k: {"status": "ready", "observationDate": "2026-08"}
        for k in ("hk_m2", "cn_ppi", "cn_retail", "cn_tsf", "cn_gdp")
    }
    sources["cn_gdp"]["status"] = "stale"
    result = module.build_hk("2026-10-15", sources)
    assert result["value"] == 1 and result["status"] == "stale"
    assert result["components"][-1]["status"] == "stale"


def test_hkma_all_currency_table_year_carry_and_precision(monkeypatch):
    import pandas as pd

    from app.research_equity_sources import parse_hkma_money

    frame = pd.DataFrame([[None] * 15 for _ in range(23)])
    frame.iloc[3, 0] = "Table 2.3.3 : All currencies"
    frame.iloc[12, 11] = "M2"
    frame.iloc[21, 0] = 2026
    frame.iloc[21, 2] = "7月"
    frame.iloc[21, 11] = 21876782.192
    frame.iloc[22, 2] = "8月"
    frame.iloc[22, 11] = 22174394.152999997
    monkeypatch.setattr(pd, "read_excel", lambda *args, **kwargs: frame)
    assert parse_hkma_money(b"xls") == [
        {"date": "2026-07", "value": Decimal("21876782.192")},
        {"date": "2026-08", "value": Decimal("22174394.153")},
    ]


def test_monthly_estimate_updates_do_not_inflate_sample_count(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    publish_artifact(
        "sources/test",
        {
            "rows": [{"date": "2026-09-14", "pe": "20", "estimated": True}],
            "observationDate": "2026-09-14",
        },
    )
    body = '<table id="datatable"><tr><td>Sep 15, 2026</td><td>†21</td></tr></table>'

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text=body))
        ) as client:
            return await collect_one(
                client,
                {"id": "test", "name": "test", "url": "https://example.org", "kind": "multpl"},
                force=True,
            )

    result = asyncio.run(run())
    assert len(result["rows"]) == 1
    assert result["rows"][0]["date"] == "2026-09-15"
    assert result["rows"][0]["pe"] == 21


def test_decoder_failure_keeps_last_success(tmp_path, monkeypatch):
    from app import research_equity_sources as module

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    old = {
        "rows": [{"date": "2026-01-01", "value": "100"}],
        "observationDate": "2026-01-01",
        "fetchedAt": "2026-01-02T00:00:00+00:00",
    }
    publish_artifact("sources/test", old)

    def broken(*args):
        raise RuntimeError("decoder library error")

    monkeypatch.setattr(module, "parse_sina_hk", broken)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text="bad data"))
        ) as client:
            return await collect_one(
                client,
                {"id": "test", "name": "test", "url": "https://example.org", "kind": "sina_hk"},
                force=True,
            )

    result = asyncio.run(run())
    assert result["status"] == "stale"
    assert result["rows"] == old["rows"] and result["fetchedAt"] == old["fetchedAt"]


def test_equity_route_authentication_and_market_validation(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.auth import Principal, require_principal
    from app.research_routes import router

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)
    url = "/api/v1/research/equity-observatory/cn"
    assert client.get(url).status_code == 401
    app.dependency_overrides[require_principal] = lambda: Principal("test", ("admin",), "session")
    response = client.get(url)
    assert response.status_code == 200 and response.json()["status"] == "no_data"
    assert response.headers["cache-control"] == "no-store"
    assert client.get(url.replace("/cn", "/invalid")).status_code == 422
    app.dependency_overrides[require_principal] = lambda: Principal("test", (), "session")
    assert client.get(url).status_code == 403


def test_valuation_projection_failure_does_not_block_market_update(monkeypatch):
    import app.research_equity_observatory as module
    import app.research_equity_valuation as valuation

    published = {}
    old = {"valuationCharts": [{"id": "old-spx"}], "date": "2026-10-23"}
    monkeypatch.setattr(module, "read_artifact", lambda key: old if key == "us" else {})
    monkeypatch.setattr(module, "publish_artifact", lambda key, data: published.update({key: data}))

    def market(name):
        return {
            "market": name,
            "status": "ready",
            "date": "2026-10-26",
            "themes": {"date": "2026-10-26", "items": []},
            "valuations": [],
            "ratios": [],
        }

    monkeypatch.setattr(module, "build_cn", lambda *_: market("cn"))
    monkeypatch.setattr(module, "build_us", lambda *_: market("us"))
    monkeypatch.setattr(module, "build_hk", lambda *_: {"status": "ready"})

    def build(_sources, name):
        if name == "us":
            raise ValueError("injected single section failure")
        return []

    monkeypatch.setattr(valuation, "build_valuation_charts", build)
    result = module.produce_local({})
    assert result["us"]["status"] == "partial"
    assert published["us"]["themes"]["date"] == "2026-10-26"
    assert published["us"]["valuationCharts"] == old["valuationCharts"]
    assert published["us"]["sectionStatus"]["valuation"] == "stale"


def test_market_projection_failure_still_publishes_independent_valuation(monkeypatch):
    import app.research_equity_observatory as module
    import app.research_equity_valuation as valuation

    published = {}
    monkeypatch.setattr(module, "read_artifact", lambda _: {})
    monkeypatch.setattr(module, "publish_artifact", lambda key, data: published.update({key: data}))
    monkeypatch.setattr(module, "build_cn", lambda *_: {"market": "cn", "status": "ready"})
    monkeypatch.setattr(module, "build_hk", lambda *_: {"status": "ready"})

    def broken(*_):
        raise ValueError("injected theme/market failure")

    monkeypatch.setattr(module, "build_us", broken)
    monkeypatch.setattr(valuation, "build_valuation_charts", lambda *_: [{"id": "fresh-spx"}])
    module.produce_local({})
    assert published["us"]["themes"] is None
    assert published["us"]["valuationCharts"] == [{"id": "fresh-spx"}]
    assert published["us"]["sectionStatus"]["market"] == "error"
    assert published["us"]["sectionStatus"]["valuation"] == "ready"
    assert published["cn"]["status"] == "ready"


def test_theme_calculation_failure_keeps_us_market_structure(monkeypatch):
    import app.research_equity_observatory as module

    rows = [
        {
            "symbol": symbol,
            "status": "ready",
            "history": [
                {"date": "2026-10-23", "value": str(value)},
                {"date": "2026-10-26", "value": str(value + 1)},
            ],
        }
        for symbol, value in [("SPY", 100), ("RSP", 50), ("IWM", 80), ("QQQ", 90)]
    ]
    monkeypatch.setattr(module, "read_dataset", lambda _: {"status": "ready", "rows": rows})

    def broken(*_args, **_kwargs):
        raise ValueError("injected theme calculation failure")

    monkeypatch.setattr(module, "theme_observations", broken)
    payload = module.build_us("2026-10-27", {})
    assert payload["themes"] is None
    assert payload["date"] == "2026-10-26"
    assert payload["ratios"][0]["close"] is not None
    assert len(payload["participation"]) > 0


def test_us_retained_closed_histories_survive_failed_quote_refresh(monkeypatch):
    from datetime import date, timedelta

    from app import research_equity_observatory as module
    from app.research_equity_catalog import US_THEMES

    days = [(date(2026, 9, 29) + timedelta(days=i)).isoformat() for i in range(22)]
    symbols = {"SPY"} | {s for _, parts in US_THEMES for _, codes in parts for s in codes.split()}
    rows = [
        {
            "symbol": s,
            "id": s,
            "name": s,
            "status": "stale",
            "history": [{"date": d, "value": str(100 + i)} for i, d in enumerate(days)],
        }
        for s in symbols
    ]
    monkeypatch.setattr(module, "read_dataset", lambda _: {"rows": rows, "status": "partial"})
    monkeypatch.setattr(module, "valuations", lambda *_: [])
    result = module.build_us(days[-1], {})
    assert result["status"] == "partial"  # latest source failure remains visible
    assert all(t["return20Rankable"] and t["returnPctRankable"] for t in result["themes"]["items"])
    # An actually missing session still excludes that stock, irrespective of status.
    row = next(r for r in rows if r["symbol"] == "NVDA")
    row["history"].pop(-2)
    result = module.build_us(days[-1], {})
    member = next(m for t in result["themes"]["items"] for m in t["members"] if m["code"] == "NVDA")
    assert member["return20"] is None and member["returnPct"] is None


def test_cn_new_snapshot_retains_last_closed_theme_until_benchmark_catches_up(monkeypatch):
    from contextlib import nullcontext

    from app import research_a_share_repository as repository
    from app import research_equity_observatory as module

    old_themes = {"date": "2026-10-28", "items": [{"name": "retained", "return20": "2"}]}
    stocks = [
        {
            "securityCode": "600519",
            "securityName": "fixture",
            "observedAt": "2026-10-29T06:59:59Z",
            "returnPct": "1",
            "turnoverYuan": "100",
        }
    ]
    monkeypatch.setattr(module, "read_dataset", lambda name: stocks if name == "stocks" else [])
    monkeypatch.setattr(module, "read_dataset_metadata", lambda _: {"status": "ready"})
    monkeypatch.setattr(
        module, "read_artifact", lambda name: {"themes": old_themes} if name == "cn" else {}
    )
    monkeypatch.setattr(module, "read_only_connection", lambda: nullcontext(None))
    monkeypatch.setattr(
        module, "calendar_snapshot", lambda *_: {"days": ["2026-10-28", "2026-10-29"]}
    )
    monkeypatch.setattr(module, "valuations", lambda *_: [])
    monkeypatch.setattr(
        repository, "read_index_history", lambda _: [{"observedAt": "2026-10-28", "close": "4000"}]
    )
    monkeypatch.setattr(repository, "read_stored_stock_histories", lambda _, *, limit_per_code: {})
    monkeypatch.setattr(repository, "read_theme_amount_history", lambda: [])
    monkeypatch.setattr(repository, "read_theme_market_amounts", lambda: [])
    result = module.build_cn("2026-10-29", {})
    assert result["date"] == "2026-10-29" and result["themes"] == old_themes
    assert result["breadth"]["valid"] == 0
    stocks[0]["observedAt"] = "2026-10-29T07:01:00Z"
    result = module.build_cn("2026-10-29", {})
    assert result["themes"] == old_themes


def test_equity_views_keep_their_data_without_unrelated_histories(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    from app.research_equity_observatory import read_equity_observatory
    payload = {"market": "cn", "status": "ready", "generatedAt": datetime.now(UTC).isoformat(),
        "sources": [{"name": "fixture"}], "themes": {"items": []}, "structure": {"industries": []},
        "valuationCharts": [{"history": [{"date": "2026-11-02", "pe": "1.234500", "pb": None}]}],
        "themeCrowding": {"items": []}, "hongKong": {"history": []}, "breadth": {"valid": 42}}
    publish_artifact("cn", payload)
    for view, wanted in [("themes", "themes"), ("valuation", "valuationCharts"), ("crowding", "themeCrowding"), ("hk", "hongKong"), ("overview", "breadth")]:
        scoped = read_equity_observatory("cn", view)
        assert scoped[wanted] == payload[wanted] and scoped["sources"] == payload["sources"]
        if view != "valuation": assert "valuationCharts" not in scoped
        if view != "crowding": assert "themeCrowding" not in scoped
    assert read_equity_observatory("cn", "valuation")["valuationCharts"][0]["history"][0]["pb"] is None
    assert read_equity_observatory("cn")["themeCrowding"] == payload["themeCrowding"]


def test_crowding_selected_history_does_not_truncate_stored_snapshot(monkeypatch):
    from app import research_equity_observatory as m
    import copy
    doc={"generatedAt":datetime.now(UTC).isoformat(),"themeCrowding":{"items":[{"name":"A","history":[1,2,3],"segments":[]},{"name":"B","history":[4,5,6],"segments":[]}]}}
    monkeypatch.setattr(m,"read_artifact",lambda name:copy.deepcopy(doc) if name=="cn" else {})
    result=m.read_equity_observatory("cn","crowding","A")
    assert result["themeCrowding"]["items"][0]["history"]==[1,2,3]
    assert result["themeCrowding"]["items"][1]["history"]==[6]
    assert doc["themeCrowding"]["items"][1]["history"]==[4,5,6]


def test_theme_industry_join_respects_codes_dates_conflicts_and_source_immutability(monkeypatch):
    import copy
    from app import research_equity_observatory as module

    themes = {"date": "2026-11-06", "items": [{"name": "AI", "members": [
        {"code": code, "industry": "半导体", "returnPct": None}
        for code in ["688981", "000001", "000002", "000003", "000004"]
    ]}]}
    original = copy.deepcopy(themes)
    def row(code, industry="801080", start="2026-01-01", end=None):
        return {"securityCode": code, "swL1Code": industry, "swL1Name": "电子",
                "effectiveFrom": start, "effectiveTo": end}
    monkeypatch.setattr(module, "read_dataset", lambda _: [
        row("688981"), row("000001", start="2026-11-07"),
        row("000002", end="2026-11-06"), row("000003"), row("000003", industry="801750"),
        row("000004", end="2026-11-07"),
    ])
    result = module._themes_with_industry_memberships(themes)
    members = result["items"][0]["members"]
    assert members[0]["industryCode"] == "801080"
    assert members[0]["industryName"] == "电子"
    assert members[0]["industry"] == "半导体"
    assert members[0]["industryAsOf"] == "2026-11-06"
    assert all(m["industryCode"] is None for m in members[1:4])
    assert members[4]["industryCode"] == "801080"
    assert all(m["returnPct"] is None for m in members)
    assert themes == original


def test_theme_industry_join_is_in_read_projection_and_not_other_views(monkeypatch):
    from app import research_equity_observatory as module
    doc = {"generatedAt": datetime.now(UTC).isoformat(), "themes": {
        "date": "2026-11-06", "items": [{"name": "AI", "members": [{"code": "688981"}]}]
    }}
    monkeypatch.setattr(module, "local_json_revision", lambda _: None)
    monkeypatch.setattr(module, "read_artifact", lambda name: doc if name == "cn" else {})
    reads = []
    def memberships(name):
        reads.append(name)
        return [{"securityCode": "688981", "swL1Code": "801080", "swL1Name": "电子",
                 "effectiveFrom": "2026-01-01"}]
    monkeypatch.setattr(module, "read_dataset", memberships)
    result = module.read_equity_observatory("cn", "themes")
    assert result["themes"]["items"][0]["members"][0]["industryCode"] == "801080"
    assert "industryCode" not in doc["themes"]["items"][0]["members"][0]
    module.read_equity_observatory("cn", "valuation")
    assert reads == ["memberships"]
