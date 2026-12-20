from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app import data_audit as audit
from app import research_etf_native as native
from app import research_etf_tracking as tracking
from app.auth import AuthenticationAssurance, assurance_for_request, permission_for_request
from app.config import get_settings

NOW = datetime(2026, 12, 13, 5, tzinfo=UTC)


def test_cme_final_metal_bulletin_is_due_on_next_weekday_in_chicago():
    row = dict(
        seriesId="gold-options",
        timezone="America/Chicago",
        frequency="exchange_trading_day",
        observationDate="2026-12-17",
        status="ready",
    )

    def check(day, hour):
        now = datetime(2026, 12, day, hour, tzinfo=UTC)
        return audit.observation_freshness("gold", row, now, set())

    for day, hour in [(19, 6), (20, 21), (21, 15)]:
        assert check(day, hour)["evidence"]["expectedDate"] == "2026-12-17"
        assert check(day, hour)["status"] == "healthy"
    assert check(21, 16)["evidence"]["expectedDate"] == "2026-12-18"
    assert check(21, 16)["status"] == "warning"
    row.update(observationDate="2026-12-18", snapshot={"preliminary": True})
    assert check(21, 16)["evidence"]["reason"] == "preliminary_only"
    row["snapshot"]["preliminary"] = False
    assert check(21, 16)["status"] == "healthy"


def test_stale_ibit_file_is_one_cause_but_each_field_keeps_its_own_last_value():
    row = {
        "seriesId": "flowmonkey_ibit_close",
        "source": "FlowMonkey",
        "qualityFlags": ["vendor_model_eod"],
        "observationDate": "2026-12-01",
        "observations": [{"date": "2026-12-01", "value": "20"}],
        "frequency": "daily_business_day",
        "timezone": "America/New_York",
    }
    close = audit._series_check("close", row, NOW, [], None)
    row.update(
        seriesId="flowmonkey_ibit_gamma_flip",
        observationDate="2026-11-30",
        observations=[{"date": "2026-12-01", "value": None}],
    )
    flip = audit._series_check("flip", row, NOW, [], None)
    assert close["status"] == flip["status"] == "error"
    assert close["evidence"]["issueKey"] == flip["evidence"]["issueKey"]
    assert flip["evidence"]["sourceDate"] == "2026-11-30" and "空值" in flip["message"]
    row["observations"] = [{"date": "2026-12-11", "value": None}]
    missing = audit._series_check("flip", row, NOW, [], None)
    assert "issueKey" not in missing["evidence"] and missing["status"] == "error"


def test_halving_source_lag_and_failed_acquisition_are_distinct():
    row = {
        "seriesId": "btc_halving_2024",
        "source": "Blockchain.com",
        "qualityFlags": [
            "ongoing_cycle", "as_of_is_input_dataset_cutoff", "stale_latest_observation"
        ],
        "observationDate": "2026-12-01",
        "asOf": "2026-12-01",
        "retrievedAt": NOW.isoformat(),
        "frequency": "daily",
    }
    stale = audit._series_check("halving", row, NOW, [], None)
    assert stale["status"] == "error" and "原始日价" in stale["message"]
    assert stale["evidence"]["sourceCheckedAt"] == NOW.isoformat()
    row["qualityFlags"].append("upstream_refresh_failed")
    failed = audit._series_check("halving", row, NOW, [], None)
    assert "采集失败" in failed["message"] and "sourceCheckedAt" not in failed["evidence"]


def test_scoped_catalog_has_the_same_opaque_ids_as_full_catalog(tmp_path, monkeypatch):
    import json

    from app.research_chart_catalog import series_catalog, series_data

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    folder = tmp_path / "public/v1/commodity"
    folder.mkdir(parents=True)
    series = {
        "seriesId": "spread",
        "label": "spread",
        "frequency": "daily_business_day",
        "observations": [{"date": "2026-10-30", "value": "0.52"}],
    }
    (folder / "dashboard.json").write_text(json.dumps({"groups": {"spreads": [series]}}))
    scoped = series_catalog("commodity")
    assert len(scoped) == 1 and scoped[0] in series_catalog()
    assert series_data(scoped[0]["id"])["coverage"]["firstDate"] == "2026-10-30"
    with pytest.raises(HTTPException):
        series_catalog("../other")


def test_catalog_distinguishes_native_windows_without_remapping_saved_ids(tmp_path, monkeypatch):
    import json

    from app.research_chart_catalog import series_catalog, series_data

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    folder = tmp_path / "public/v1/commodity"
    (folder / "series").mkdir(parents=True)
    latest = {"date": "2026-12-18", "value": "10.025"}
    recent = {"seriesId": "coffee", "label": "Coffee", "observations": [latest]}
    historical = {
        **recent,
        "observations": [
            {"date": "2025-02-30", "value": None},
            {"date": "2026-11-01", "value": "0"},
            {"date": "2026-01-10", "value": None},
            latest,
        ],
    }
    (folder / "dashboard.json").write_text(json.dumps({"groups": {"raw": [recent]}}))
    (folder / "series/coffee.json").write_text(json.dumps(historical))
    choices = {
        row["windowKind"]: row for row in series_catalog() if row.get("seriesId") == "coffee"
    }
    assert set(choices) == {"series", "dashboard"}
    assert choices["series"]["firstDate"] == "2026-01-10"
    assert choices["series"]["observationCount"] == 4
    assert choices["dashboard"]["firstDate"] == "2026-12-18"
    assert choices["dashboard"]["observationCount"] == 1
    assert all("observations" not in row for row in choices.values())
    for kind, expected in (("series", historical), ("dashboard", recent)):
        assert series_data(choices[kind]["id"])["observations"] == expected["observations"]
    scoped = series_catalog("commodity")[0]
    assert scoped["id"] == choices["series"]["id"]
    assert "firstDate" not in scoped


def test_catalog_prefers_only_exact_same_source_windows_and_keeps_saved_ids(tmp_path, monkeypatch):
    import json

    from app.research_chart_catalog import dashboard_chart_id, series_catalog, series_data

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    root = tmp_path / "public/v1/macro"
    (root / "series").mkdir(parents=True)
    points = [
        {"date": "2026-12-11", "value": 1},
        {"date": "2026-12-14", "value": None},
        {"date": "2026-12-15", "value": 0},
    ]
    row = dict(seriesId="cboe_vix_close", source="Cboe Global Indices", unit="index")
    full = root / "series/cboe_vix_close.json"
    full.write_text(json.dumps(dict(row, observations=points)))
    saved = dashboard_chart_id("macro", "vix")
    assert saved == dashboard_chart_id("macro", "cboe_vix_close")

    def publish(**overrides):
        excerpt = {**row, "observations": points[1:], **overrides}
        (root / "dashboard.json").write_text(json.dumps({"groups": {"vix": [excerpt]}}))
        return next(s for s in series_catalog() if s["id"] == saved)

    primary = publish()["preferredId"]
    assert series_data(primary)["observations"] == points
    assert series_data(saved)["observations"] == points[1:]
    assert "preferredId" not in publish(source="fred")
    assert "preferredId" not in publish(unit="percent")
    assert "preferredId" not in publish(observations=[{**points[1], "value": 0}, points[2]])
    assert "preferredId" not in publish(observations=points[:2])
    assert publish(observations=points)["preferredId"] == primary
    full.write_text(json.dumps(dict(row, observations=points[:-1])))
    assert not any(s.get("preferredId") for s in series_catalog())


def test_vix_reference_compares_common_days_only_and_never_downgrades_errors(monkeypatch):
    from app import research_local_data

    shared = {"date": "2026-12-17", "value": "20.38"}
    index = dict(seriesId="cboe_vix_close", source="Cboe Global Indices", unit="index")
    index["observations"] = [shared, {"date": "2026-12-18", "value": "17.39"}]
    fred = dict(seriesId="vix", source="fred", sourceSeriesId="VIXCLS", unit="index")
    fred["observations"] = [{"date": "1999-12-31", "value": "27"}, dict(shared)]
    monkeypatch.setattr(
        research_local_data,
        "read_local_json",
        lambda path: fred if path.endswith("/vix.json") else index,
    )
    item = {"status": "healthy", "evidence": {}}
    audit._compare_vix(item)
    assert item["status"] == "healthy" and item["evidence"]["comparedDays"] == 1
    fred["observations"][1]["value"] = "20.39"
    audit._compare_vix(item)
    assert item["status"] == "warning" and item["evidence"]["differentDays"] == 1
    assert index["observations"][0]["value"] == "20.38"
    item.update(status="error", message="stale")
    audit._compare_vix(item)
    assert item["status"] == "error" and item["message"] == "stale"


def test_shared_dashboard_series_count_once_without_hiding_disagreements():
    from app.research_chart_catalog import dashboard_series

    current = {"seriesId": "x", "observationDate": "2026-11-01"}
    prior = {**current, "observationDate": "2026-10-01"}
    items, conflicts = dashboard_series({"panel1": [current], "panel2": [current]})
    assert items == {"x": current} and not conflicts
    items, conflicts = dashboard_series({"panel1": [current], "panel2": [prior]})
    assert items["x"] == current
    assert conflicts["x"] == {"panel1": "2026-11-01", "panel2": "2026-10-01"}


def test_dashboard_links_keep_sources_separate_and_receipts_do_not_change_status(
    tmp_path, monkeypatch
):
    import json

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))

    def save(name, value):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    row = dict(
        seriesId="us_nonfinancial_cp_3m",
        source="fred",
        sourceSeriesId="DCPN3M",
        status="ready",
        observationDate="2026-11-24",
        frequency="daily_business_day",
    )
    save("public/v1/macro/dashboard.json", {"groups": {"panel": [row], "rates": [row]}})
    save("public/v1/commodity/dashboard.json", {"groups": {"commodity": [row]}})
    save("public/v1/crypto/dashboard.json", {"groups": {"other": [dict(row, source="other")]}})
    save("logs/refresh-latest.json", {"steps": [{"command": "build-macro-dashboard"}]})
    save(
        "public/v1/research-refresh.json",
        {
            "sources": [
                {
                    "source": "liquidity_us_nonfinancial_cp_3m",
                    "status": "ready",
                    "error": "do not copy raw job logs",
                }
            ]
        },
    )
    items = {c["key"]: c for c in audit.inspect_artifacts(NOW)}
    item = items["artifact.macro.us_nonfinancial_cp_3m"]
    assert item["status"] == "error"
    evidence = item["evidence"]
    assert evidence["dashboardGroups"] == ["panel", "rates"]
    assert evidence["boards"] == ["macro", "commodity"]
    assert evidence["dashboardBuild"] == "build-macro-dashboard"
    assert evidence["collectionJob"] == "liquidity_us_nonfinancial_cp_3m"
    assert "do not copy" not in str(evidence)
    assert items["artifact.crypto.us_nonfinancial_cp_3m"]["evidence"]["boards"] == ["crypto"]
    assert items["etf.minutes"]["evidence"]["boards"] == ["a-share"]
    save("public/v1/research-refresh.json", {"sources": [None, "invalid"]})
    save("logs/refresh-latest.json", {"steps": None})
    after = {c["key"]: c for c in audit.inspect_artifacts(NOW)}[item["key"]]
    assert after["status"] == item["status"]
    assert "collectionJob" not in after["evidence"] and "dashboardBuild" not in after["evidence"]


def test_inactive_and_historical_series_do_not_inherit_current_collection_jobs():
    series = {"seriesId": "btc_treasury_coinstats_sample", "source": "CoinStats"}
    jobs = {"treasuries"}
    assert audit._collection_task("crypto", series, set(), jobs)["collectionJob"] == "treasuries"
    history = dict(series, seriesId=series["seriesId"] + "_history", source="CoinGecko")
    backfill = audit._collection_task("crypto", history, set(), jobs)
    assert backfill["importer"] == "crypto_treasuries.backfill_btc_treasury_history"
    assert "collector" not in backfill and "collectionJob" not in backfill
    assert not audit._collection_task("crypto", dict(history, seriesId="unknown"), set(), jobs)
    item = audit.check("artifact.crypto." + series["seriesId"], "disclosures", "crypto", "info")
    audit._link_dashboard_checks(
        [item], "crypto", {"events": [series]}, {series["seriesId"]: series}, set(), jobs, {}
    )
    assert item["evidence"]["collectionJob"] == "treasuries"
    item = audit.check(
        "artifact.crypto." + series["seriesId"], "old", "crypto", "info", reason="closed_cycle"
    )
    audit._link_dashboard_checks(
        [item], "crypto", {"old": [series]}, {series["seriesId"]: series}, set(), jobs, {}
    )
    assert "collector" not in item["evidence"] and item["evidence"]["boards"] == ["crypto"]


@pytest.mark.parametrize(
    "domain,provider,sid,job",
    [
        ("commodity", "Shanghai Futures Exchange", "shfe_au_2701_settlement", "shfe_gold"),
        ("commodity", "Shanghai Futures Exchange", "shfe_au2701_iv", "shfe_gold_iv"),
        (
            "commodity",
            "Shanghai Futures Exchange",
            "shfe_gold_open_interest",
            "shfe_gold_open_interest",
        ),
        ("commodity", "World Gold Council", "wgc_china_etf_monthly_flow", "wgc_china_flows"),
        ("crypto", "DefiLlama", "stablecoin_market_cap", "stablecoins"),
        ("crypto", "DefiLlama", "stablecoin_cap_120", "stablecoin_composition"),
        ("crypto", "Bitview", "bitview_btc_address_balance_fish", "bitcoin_addresses_bitview"),
        (
            "crypto",
            "Strategy official Bitcoin Ledger / CoinStats",
            "strategy_btc_disclosures",
            "treasuries",
        ),
        ("macro", "Choice EDB", "jp_industrial_index", "article_choice"),
        ("macro", "Federal Reserve Bank of New York", "tgcr", "nyfed_secured_rates"),
        ("macro", "Federal Reserve Bank of New York", "soma_tbill_holdings", "soma_bills"),
    ],
)
def test_collection_job_needs_the_matching_series_provider_and_receipt(domain, provider, sid, job):
    row = {"seriesId": sid, "source": provider}
    assert audit._collection_task(domain, row, set(), {job})["collectionJob"] == job
    assert audit._collection_task(domain, row, set(), {"other"}) == {}
    assert audit._collection_task(domain, dict(row, source="different"), set(), {job}) == {}
    assert audit._collection_task(domain, dict(row, seriesId="new"), set(), {job}) == {}


def test_shared_providers_do_not_hide_unresolved_or_derived_series():
    steps = {"refresh-fred-macro-core", "refresh-china-macro", "refresh-yahoo-macro-market"}

    def find(source, sid, upstream=None):
        row = {"seriesId": sid, "source": source, "sourceSeriesId": upstream}
        return audit._collection_task("macro", row, steps, set())

    assert find("fred", "us_10y_breakeven", "T10YIE")["collector"] == "refresh-fred-macro-core"
    assert find("fred", "us_nonfinancial_cp_3m", "DCPN3M") == {}
    assert find("fred", "new", "new") == {}
    assert find("fred", "fed_on_rrp_million") == {"collectionTask": "看板计算，无独立采集"}
    assert find("Choice EDB", "ea_zew_expectations") == {}
    assert find("Choice EDB", "cn_core_cpi_yoy")["collector"] == "refresh-china-macro"
    assert find("yahoo_chart", "dxy", "wrong") == {}
    assert find("yahoo_chart", "dxy", "DX-Y.NYB")["collector"] == "refresh-yahoo-macro-market"


@pytest.mark.parametrize(
    "source,sid,tool",
    [
        ("Tardis · Deribit", "tardis_deribit_iv_1m", "backfill_deribit_monthly.py"),
        ("FlowMonkey", "flowmonkey_ibit_close", "import_ibit_gamma_csv.py"),
    ],
)
def test_historical_processing_is_not_a_scheduled_refresh(source, sid, tool):
    task = audit._collection_task(
        "crypto", {"source": source, "seriesId": sid}, {"refresh-deribit-options"}, {"deribit"}
    )
    assert task["importer"].endswith(tool)
    assert "collector" not in task and "collectionJob" not in task


def test_paper_receipt_must_be_recent_and_match_latest_valid_quote(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    directory = tmp_path / "raw/research/us_nonfinancial_cp_3m"
    directory.mkdir(parents=True)
    receipt = directory / "20261213T020000123456Z.csv"
    day = "2026-11-24"
    receipt.write_text("observation_date,DCPN3M\n2026-11-24,3.25\n2026-11-25,.\n")
    stamp = audit._paper_release(NOW, day)
    assert stamp and audit._paper_release(NOW, "2026-11-23") is None
    assert audit._paper_release(NOW + timedelta(days=2), day) is None
    for identifier in ("us_nonfinancial_cp_3m", "nonfinancial_cp_sofr_spread"):
        row = dict(
            seriesId=identifier, observationDate=day, frequency="daily_business_day", status="ready"
        )
        assert audit._series_check("test", row, NOW, [], None)["status"] == "error"
        result = audit._series_check("test", row, NOW, [], (day, stamp))
        assert result["status"] == "warning" and result["evidence"]["reason"] == "no_new_quote"
        row["qualityFlags"] = ["upstream_refresh_failed"]
        assert audit._series_check("test", row, NOW, [], (day, stamp))["status"] == "error"


def test_archive_exceptions_do_not_silence_the_current_feed_or_other_tenors():
    row = dict(
        seriesId="bykaranteli_deribit_call_oi",
        observationDate="2026-09-10",
        frequency="daily",
        status="ready",
        qualityFlags=["historical_archive"],
    )
    assert audit._series_check("history", row, NOW, [], None)["status"] == "info"
    row["seriesId"] = "deribit_call_oi"
    assert audit._series_check("live", row, NOW, [], None)["status"] == "error"
    row.update(seriesId="cn_omo_7d", observationDate="2026-10-30", sourceSeriesId="EMM00088132")
    assert audit._series_check("rate", row, NOW, [], None)["status"] == "info"
    row["observationDate"] = "2026-10-29"
    assert audit._series_check("rate", row, NOW, [], None)["status"] == "error"


def test_grouping_keeps_per_dataset_recovery_and_does_not_sum_attempts():
    from app.database import initialize_database

    initialize_database()
    audit.ensure_alert_schema()

    def issue(key):
        return audit.check(
            key, key, "ETF", "warning", "retry", issueKey="common", issueName="quotes"
        )

    now = datetime.now(UTC)
    audit.persist_report([issue("a"), issue("b")], now)
    report = audit.read_report()
    assert report["summary"]["warning"] == 2 and report["issueCount"] == 1
    assert all(c["triage"] == "action" and c["dataPriority"] == "P1" for c in report["checks"])
    assert len(report["alerts"]) == 1
    assert report["alerts"][0]["affected"] == 2 and report["alerts"][0]["occurrence_count"] == 1
    audit.persist_report(
        [issue("a"), audit.check("b", "b", "ETF", "healthy")], now + timedelta(seconds=5)
    )
    assert {a["status"] for a in audit.read_report()["alerts"]} == {"open", "closed"}


def test_etf_maintenance_is_session_only_rate_limited_and_shares_producer_lock(monkeypatch):
    from app import research_etf_observation

    url = "/api/v1/research/etf-maintenance"
    assert (
        assurance_for_request("POST", url, get_settings()) == AuthenticationAssurance.HUMAN_SESSION
    )
    assert permission_for_request("POST", url) == "research.write"
    monkeypatch.setattr(tracking, "_last_maintenance", {})
    monkeypatch.setattr(research_etf_observation, "refresh", lambda force: "partial")
    with tracking._REFRESH, pytest.raises(HTTPException) as busy:
        tracking.maintain_inputs("minutes")
    assert busy.value.status_code == 409
    assert "仍不完整" in tracking.maintain_inputs("minutes")["message"]
    with pytest.raises(HTTPException) as limited:
        tracking.maintain_inputs("minutes")
    assert limited.value.status_code == 429


def test_recheck_preserves_cache_on_bad_stamp_and_replaces_one_valid_close(monkeypatch):
    prior = [{"date": "2026-12-10", "amount": "1"}, {"date": "2026-12-11", "amount": "2"}]
    monkeypatch.setattr(native, "read", lambda key: {"rows": prior})
    saved = []
    monkeypatch.setattr(native, "write_local_json", lambda path, doc: saved.append(doc))
    fields = [""] * 38
    fields[2], fields[3], fields[30] = "510300", "2", "20261211145900"
    fields[35:38] = ["2/100/20000", "100", "2"]

    def quote(*args):
        return SimpleNamespace(
            url="https://example.invalid/",
            content=('v_sh510300="' + "~".join(fields) + '";').encode(),
        )

    monkeypatch.setattr(native, "get", quote)
    args = (None, ["sh510300"], "2026-12-11", NOW.isoformat())
    assert not native.repair_latest_market_quotes(*args, recheck=True) and not saved
    fields[30] = "20261211150000"
    assert native.repair_latest_market_quotes(*args, recheck=True) == {"sh510300"}
    assert len(saved[0]["rows"]) == 2
    assert saved[0]["rows"][0] == prior[0] and saved[0]["rows"][1]["amount"] == "20000"


def test_recent_backfill_uses_only_closed_missing_sessions(monkeypatch):
    prior = [{"date": "2026-12-09", "amount": "10"}]
    monkeypatch.setattr(native, "read", lambda key: {"rows": prior})
    saved = []
    monkeypatch.setattr(native, "write_local_json", lambda path, doc: saved.append(doc))
    sessions = [
        {"date": "20261209", "data": ["1500 1 2 999"]},
        {"date": "20261210", "data": ["1500 1 2 200", "1530 1.1 3 310"]},
        {"date": "20261211", "data": ["1459 1 2 300", "1530 1 4 400"]},
        {"date": "20261214", "data": ["1500 1 2 200", "1500 1 3 300"]},
    ]
    monkeypatch.setattr(
        native,
        "get",
        lambda *args, **kw: SimpleNamespace(
            url="https://example.invalid/", json=lambda: {"data": {"sh510300": {"data": sessions}}}
        ),
    )
    count = native.repair_recent_market_gaps(
        None, "sh510300", {"2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"}, NOW.isoformat()
    )
    assert count == 1 and [row["amount"] for row in saved[0]["rows"]] == ["10", "200"]
    assert saved[0]["rows"][1]["volume"] == "200"
    assert saved[0]["rows"][1]["close"] == "1"


def test_impact_never_turns_unverified_sources_into_recovery():
    from app.data_audit_quality import data_priority, triage

    def classify(key, **evidence):
        row = audit.check(key, key, "研究文件库", "warning", "retry", **evidence)
        priority = data_priority(row)
        return priority, triage(row, priority)

    assert classify("account.live", reviewPending=True) == ("P0", "action")
    assert classify("artifact.old", reason="source_discontinued", reviewPending=True) == (
        "P2",
        "archive",
    )
    assert classify("artifact.daily", dateConflict=True) == ("P1", "impact")
    session = dict(
        sourceDate="2026-12-11",
        auditExpectedDate="2026-12-11",
        expectedDate="2026-12-11",
        sourceError="timeout",
        flowReady=True,
        turnoverReady=True,
    )
    assert classify("etf.broad.member.01", **session) == ("P1", "watch")
    session["turnoverReady"] = False
    assert classify("etf.broad.member.01", **session) == ("P1", "impact")
    assert (
        classify("etf.minutes", retainedComplete=True, missingByFund={"a": ["09:40"]})[1]
        == "impact"
    )


def test_same_month_comparison_is_not_a_license_to_hide_stale_or_changed_values():
    from app.research_chart_catalog import dashboard_comparisons

    oct_day, nov_day = "2026-10-01", "2026-11-01"
    prior = {
        "seriesId": "existing",
        "unit": "%",
        "observationDate": oct_day,
        "latestValue": "2.0",
        "observations": [{"date": oct_day, "value": 2}],
    }
    new = dict(prior, seriesId="new")
    latest = dict(
        prior,
        observationDate=nov_day,
        latestValue=3,
        observations=[*prior["observations"], {"date": nov_day, "value": 3}],
    )
    groups = {"usHousingSales": [prior, new], "economicPulseUs": [latest]}
    selected = {"existing": latest, "new": new}
    assert dashboard_comparisons(groups, selected) == {
        "existing": {"comparisonThrough": {"usHousingSales": oct_day}}
    }
    selected["new"] = dict(latest, seriesId="new")
    assert dashboard_comparisons(groups, selected) == {}
    prior["latestValue"] = "2.1"
    assert (
        dashboard_comparisons(groups, selected)["existing"]["valueConflict"]["usHousingSales"][
            "reference"
        ]
        == "2"
    )
    prior.update(latestValue=2, unit="元")
    assert "valueConflict" in dashboard_comparisons(groups, selected)["existing"]


def test_cross_board_conflicts_keep_dates_and_original_units():
    from app.data_audit_quality import compare_boards

    a = audit.check("a", "fx", "研究", "healthy")
    b = audit.check("b", "fx", "研究", "healthy")
    row = dict(seriesId="usdcnh", unit="fx_rate", observationDate="2026-12-10", latestValue="6.700")
    other = dict(row, unit="cny_per_unit", latestValue="6.7")
    peers = [("macro", a, row), ("crypto", b, other)]
    compare_boards(peers)
    assert a["status"] == b["status"] == "healthy"
    other.update(latestValue="6.71")
    compare_boards(peers)
    assert a["status"] == b["status"] == "warning"
    assert a["evidence"]["valueConflict"]["crypto"]["reference"] == "6.71"
    b["status"] = "error"
    other.update(observationDate="2026-12-11")
    compare_boards(peers)
    assert b["status"] == "error" and b["evidence"]["dateConflict"]
    assert a["evidence"]["observationByBoard"]["crypto"] == "2026-12-11"


def test_macro_vintages_are_observed_never_inferred(tmp_path, monkeypatch):
    import json

    from app import data_audit_history as h
    from app import data_audit_quality as q

    monkeypatch.setattr(h, "audit_directory", lambda: tmp_path / "audit")
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    sid = "us_cpi_yoy"
    monkeypatch.setattr(q, "CORE_MACRO", {sid})
    source = tmp_path / "public/v1/macro/series" / f"{sid}.json"
    source.parent.mkdir(parents=True)
    archive = h.audit_directory() / "core-macro-vintages.json"
    day = "2026-11-01"
    evidence = {"source": "agency", "sourceDate": day}
    checks = [{"key": "artifact.macro." + sid, "evidence": evidence}]

    def run(value, release=None, when=2, latest=None):
        source.write_text(
            json.dumps(
                {
                    "seriesId": sid,
                    "source": "agency",
                    "unit": "%",
                    "observationDate": day,
                    "latestValue": latest or value,
                    "observations": [{"date": day, "value": value, "publishedAt": release}],
                    "retrievedAt": (NOW - timedelta(hours=when)).isoformat(),
                }
            )
        )
        return h.track_macro_versions(checks, NOW)

    assert not run("3.0", "2026-12-11")
    assert evidence["publishedAt"] is None and evidence["trackedSince"] == NOW.isoformat()
    assert not run("3.00")
    assert evidence["versionCount"] == 1
    released = "2026-12-12T12:01:00+00:00"
    assert not run("3.2", released, 1)
    assert evidence["versionCount"] == 2 and evidence["revisedPeriods"] == 1
    assert evidence["publishedAt"] == released and evidence["retrievedAt"] != released
    before = archive.read_bytes()
    assert run("3.0") == [sid]
    assert run("3.1", latest=5) == [sid]
    assert run("3.4", "2027-01-05T00:00:00+00:00") == [sid]
    assert archive.read_bytes() == before
    assert [row["value"] for row in json.loads(before)[sid][day]] == ["3.0", "3.2"]


def test_archive_precision_and_history_quality_are_explicit():
    import json

    from app.data_audit_quality import archive_differences

    def price(a, b, source="Choice"):
        fields = dict(quality_status="ready", definition_version="1")
        return {
            "natural_key": "key",
            "table_name": "price",
            "existing_payload_json": json.dumps(dict(fields, close=a, source_name="Choice")),
            "incoming_payload_json": json.dumps(dict(fields, close=b, source_name=source)),
        }

    aligned, examples = archive_differences(
        [price("10.125", "10.13"), price("10.124", "10.13"), price("10.125", "10.13", "unknown")]
    )
    assert aligned == 1 and len(examples) == 2
    assert examples[0]["values"]["close"] == ["10.124", "10.13"]
    assert audit.history_row_valid("theme_amount", "__market__", {"amountYuan": "0", "count": 1})
    assert not audit.history_row_valid(
        "theme_amount", "__market__", {"amountYuan": False, "count": 1}
    )
    row = dict(
        asset="btc", session="asia", interval="1h", value="-0.001", timestamp=NOW.isoformat()
    )
    assert audit.history_row_valid("cumulative_volatility", "btc:asia:1h", row)
    for change in (
        dict(value="NaN"),
        dict(interval="4h"),
        dict(timestamp="2026-12-10"),
        dict(price=0),
    ):
        assert not audit.history_row_valid(
            "cumulative_volatility", "btc:asia:1h", {**row, **change}
        )


def test_signed_native_history_and_nullable_measurements():
    import json

    from app.data_audit_history import RULE_DATASETS, validate_record

    def valid(dataset, entity, **fields):
        assert dataset in RULE_DATASETS
        return validate_record(dataset, entity, json.dumps(fields)) is None

    assert valid(
        "market_price", "Yahoo Finance:CL=F", source="Yahoo Finance", symbol="CL=F", close="-37.63"
    )
    for close in ("NaN", 0, -1, None, False):
        assert not valid(
            "market_price",
            "Yahoo Finance:ABC-USD",
            source="Yahoo Finance",
            symbol="ABC-USD",
            close=close,
        )
    assert not valid("market_price", "Yahoo Finance:ABC", source="other", symbol="ABC", close=1)
    assert valid("stock_choice_qfq", "abc", symbol="abc", adjustment="forward", close="-2.1")
    fields = dict(symbol="abc", adjustmentAsOf="date", close="-2")
    assert valid("stock_tencent_qfq_native", "abc:date", sourceField="qfqday", **fields)
    assert not valid("stock_tencent_day_native", "abc:date", sourceField="day", **fields)
    assert not valid("stock_tencent_qfq_native", "abc:other", sourceField="qfqday", **fields)
    assert valid("hot_stocks", "abc", stock_code="abc", amount_100m="30", close=2)
    assert valid("shenwan_history", "abc", 指数代码="abc", 收盘指数="200.1")
    assert not valid("theme_amount_public", "abc", amountYuan=-2)
    for ds in ("crypto_etf_flow", "crypto_eth_etf_flow"):
        assert valid(ds, "abc", flow=None, coinFlow=None)
        assert valid(ds, "Total", flow=-15.3, coinFlow=-123)
        assert not valid(ds, "abc", coinFlow=None)
        assert not valid(ds, "Total", flow=None)
        assert not valid(ds, "__meta__", tickers=["a"], unit="元")
    for ds in ("crypto_iv_term", "crypto_iv_snapshot"):
        assert valid(ds, "1M", daysToExpiry=10, iv="43", strike=None)
        assert not valid(ds, "1M", daysToExpiry=-1, iv=20)
        assert not valid(ds, "__meta__", index=0)


def test_complete_minute_session_only_survives_a_matching_same_day_quote():
    from app import research_etf_observation as etf
    from app.research_etf_cumulative import MINUTES

    symbol = "sh512050"
    rows = [dict(day=f"2026-12-11 {m}:00", close="1.25", amount="5000") for m in MINUTES]
    old = {
        "minuteCoverage": {symbol: {**etf.minute_coverage(rows), "sourceUrl": "original"}},
        "data": {"klines": {symbol: rows}},
    }
    minutes = {symbol: rows[1:]}
    checks = {symbol: etf.minute_coverage(minutes[symbol])}
    quote = dict(observedAt="2026-12-12T15:00:00+08:00", f2="1.25", f6="1200000")
    etf._keep_complete_session(symbol, old, minutes, checks, quote)
    assert checks[symbol]["missingTimes"] == ["09:31"]
    quote.update(observedAt="2026-12-11T15:00:00+08:00")
    with pytest.raises(ValueError, match="close disagrees"):
        etf._keep_complete_session(symbol, old, minutes, checks, dict(quote, f2="1.33"))
    etf._keep_complete_session(symbol, old, minutes, checks, quote)
    assert minutes[symbol] == rows and checks[symbol]["primaryMissingTimes"] == ["09:31"]
    etf._verify_minute_total(symbol, minutes[symbol], checks[symbol], quote)
    with pytest.raises(ValueError, match="total disagrees"):
        etf._verify_minute_total(symbol, minutes[symbol], checks[symbol], dict(quote, f6="100"))
