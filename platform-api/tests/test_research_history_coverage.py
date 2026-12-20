from app.research_history_coverage import series_coverage


def test_daily_holes_and_invalid_values_are_distinct_from_explicit_nulls():
    result = series_coverage(dict(frequency="daily", observations=[
        dict(date="2026-11-01", value="1"), dict(date="2026-11-03", value=None),
        dict(date="2026-11-03", value="NaN"), dict(date="not-a-date", value="3")]),
        calendar_days=True)
    assert result["missingDates"] == ["2026-11-02"]
    assert result["explicitNullDates"] == ["2026-11-03"]
    assert result["duplicateDates"] == 1
    assert result["invalidDates"] == ["2026-11-03", "not-a-date"]


def test_business_weekends_and_disclosure_schedules_are_not_missing_days():
    for frequency in ("daily", "daily_business_day", "monthly", "event"):
        result = series_coverage(dict(frequency=frequency, observations=[
            dict(date="2026-10-30", value="1"), dict(date="2026-11-02", value="2")]))
        assert result["missingDates"] == []
        assert result["longGapCandidates"] == []
    result = series_coverage(dict(frequency="monthly", observations=[
        dict(date="2026-01-01", value="1"), dict(date="2026-05-01", value="2")]))
    assert len(result["longGapCandidates"]) == 1
    assert result["missingDates"] == []


def test_coverage_isolates_bad_domain_and_reports_native_session_holes(monkeypatch):
    from datetime import UTC, datetime

    from app import research_history_coverage as coverage

    def read(path):
        if path == 'public/v1/macro/dashboard.json':
            raise ValueError('invalid file')
        if path.endswith('us-session-prices.json'):
            return dict(status='partial', rows=[dict(date='2026-01-30T21:00:00+00:00',
                        ndx=None, btc='50000', xau='2000')])
        return dict(groups={'test': [
            dict(seriesId='test', observations=[dict(date='2026-11-06', value='1')])]})
    monkeypatch.setattr(coverage, 'read_local_json', read)
    monkeypatch.setattr(coverage, 'local_json_revision', lambda _: None)
    result = {r['key']: r for r in coverage.research_history_checks(datetime.now(UTC))}
    assert result['history.coverage.macro']['status'] == 'error'
    assert result['history.coverage.crypto']['status'] == 'healthy'
    assert result['crypto.coverage.session_prices']['status'] == 'warning'
    assert result['crypto.coverage.session_prices']['evidence']['missingEndpoints'] == {
        'ndx': ['2026-01-30T21:00:00+00:00'], 'btc': [], 'xau': []}


def _inspect(monkeypatch, rows):
    from datetime import UTC, datetime

    from app import research_history_coverage as coverage

    monkeypatch.setattr(coverage, "read_local_json", lambda _: {"groups": {"sample": rows}})
    monkeypatch.setattr(coverage, "local_json_revision", lambda _: None)
    return coverage.research_history_checks(datetime(2026, 12, 19, tzinfo=UTC))[0]


def test_source_nulls_and_gap_candidates_are_informational_until_invalid(monkeypatch):
    observations = [
        {"date": "2026-01-01", "value": 0},
        {"date": "2026-05-01", "value": None},
    ]
    row = {"seriesId": "monthly_sample", "frequency": "monthly", "observations": observations}
    item = _inspect(monkeypatch, [row])
    assert item["status"] == "info"
    evidence = item["evidence"]
    assert evidence["reason"] == "historical_gap" and evidence["scope"] and evidence["detail"]
    assert evidence["findings"][0]["explicitNullDates"] == ["2026-05-01"]
    assert evidence["findings"][0]["longGapCandidates"][0]["days"] == 120
    for bad in ([], observations[1:], [observations[0]] * 2, [{"date": "2026-01-01"}],
                [{"date": "2026-01-01", "value": "nan"}]):
        item = _inspect(monkeypatch, [row, {**row, "seriesId": "bad", "observations": bad}])
        assert item["status"] == "warning"
        assert item["evidence"]["reason"] != "historical_gap"
    assert _inspect(monkeypatch, [])["status"] == "warning"


def test_only_confirmed_wgc_country_reporting_absence_allows_all_nulls(monkeypatch):
    observations = [
        {"date": f"{year}-{day}", "value": None}
        for year in range(2021, 2027)
        for day in ("03-31", "06-30", "09-30", "12-31")
    ][2:-1]
    row = dict(
        seriesId="wgc_reserves_gab", source="World Gold Council / IMF IFS", frequency="quarterly",
        qualityFlags=["country_reporting_lags", "source_value_missing"], status="no_data",
        observationDate="2026-09-30", observations=observations,
    )
    assert _inspect(monkeypatch, [row])["status"] == "info"
    for change in (
        {"observations": []}, {"source": "other"}, {"qualityFlags": []},
        {"observations": observations[1:]}, {"seriesId": "wgc_reserves_usa"},
        {"qualityFlags": row["qualityFlags"] + ["upstream_refresh_failed"]},
    ):
        assert _inspect(monkeypatch, [{**row, **change}])["status"] == "warning"


def test_only_specific_verified_source_dates_are_history(monkeypatch):
    row = dict(
        seriesId="fear_greed", source="Alternative.me", frequency="daily",
        observations=[
            {"date": "2018-04-13", "value": 50}, {"date": "2018-04-17", "value": 45}
        ],
    )
    item = _inspect(monkeypatch, [row])
    assert item["status"] == "info"
    assert len(item["evidence"]["findings"][0]["missingDates"]) == 3
    assert _inspect(monkeypatch, [{**row, "source": "other"}])["status"] == "warning"
    row["observations"].append({"date": "2018-04-19", "value": 55})
    assert _inspect(monkeypatch, [row])["status"] == "warning"
