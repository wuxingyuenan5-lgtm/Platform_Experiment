import json
from datetime import UTC, datetime

from app import research_crypto_coverage as module


def test_crypto_coverage_distinguishes_business_days_and_reports_iv_calendar_gaps(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(module, 'SERIES', {'fixture': ['daily', 'business']})
    monkeypatch.setattr(module, 'hedge_board_data_root', lambda: tmp_path)
    for name, frequency in [('daily', 'daily'), ('business', 'daily_business_day')]:
        path = tmp_path / f'public/v1/crypto/series/{name}.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'frequency': frequency, 'status': 'ready', 'observations': [
            {'date': '2026-11-06', 'value': 1}, {'date': '2026-11-09', 'value': 2}]}))
    monkeypatch.setattr(module, 'read_iv_snapshot_dates', lambda: [
        {'entity_code': tenor, 'observed_at': day} for tenor in ['1M','3M','6M','1Y']
        for day in ['2026-11-06','2026-11-08']])
    monkeypatch.setattr(module, 'read_etf_flow', lambda *, asset: {'days': [
        {'date': '2026-11-06', 'totalFlow': -2, 'price': 100 if asset == 'eth' else None},
        {'date': '2026-11-09', 'totalFlow': 2, 'price': None},
    ]})
    result = module.crypto_coverage_checks(datetime(2026, 11, 9, tzinfo=UTC))
    gaps = result[1]['evidence']['gaps']
    assert [row['series'] for row in gaps] == ['daily']
    assert gaps[0]['missingDates'] == ['2026-11-07', '2026-11-08']
    assert result[2]['evidence']['records'][0]['missingDates'] == ['2026-11-07']
    assert result[3]['status'] == 'warning'
    assert result[3]['evidence']['records'][0]['missingPriceDates'] == ['2026-11-06']
    assert result[3]['evidence']['records'][1]['missingPriceDates'] == []


def test_known_iv_gaps_remain_visible_and_new_or_repairable_ones_warn(monkeypatch):
    dates = ["2026-11-16", "2026-11-17", "2026-11-18"]
    rows = [
        {"entity_code": tenor, "observed_at": day}
        for tenor in ("1M", "3M", "6M", "1Y")
        for day in dates
        if not (tenor == "6M" and day == dates[1])
    ]
    monkeypatch.setattr(module, "read_iv_snapshot_dates", lambda: rows)
    now = datetime(2026, 12, 19, tzinfo=UTC)
    info = module._iv_coverage(now)
    assert info["status"] == "info"
    assert info["evidence"]["reason"] == "historical_gap"
    assert info["evidence"]["records"][2]["missingDates"] == [dates[1]]
    assert module._iv_coverage(datetime(2026, 11, 23, tzinfo=UTC))["status"] == "warning"
    # Removing the same date from another tenor stays actionable even after the replay window.
    original = rows.copy()
    for broken in (
        [], rows + [rows[0]], rows[:-1], [row for row in rows if row["entity_code"] != "6M"],
        [row for row in rows if row != original[1]],
        [*rows, {"entity_code": "1M", "observed_at": "invalid"}],
    ):
        rows[:] = broken
        item = module._iv_coverage(now)
        assert item["status"] == "warning" and item["evidence"]["reason"] != "historical_gap"
    rows[:] = original + [{"entity_code": "6M", "observed_at": dates[1]}]
    assert module._iv_coverage(now)["status"] == "healthy"


def test_known_interest_hole_is_not_a_waiver_for_other_gaps(tmp_path, monkeypatch):
    sid = "binance_btc_open_interest"
    monkeypatch.setattr(module, "SERIES", {"fixture": [sid]})
    monkeypatch.setattr(module, "hedge_board_data_root", lambda: tmp_path)
    monkeypatch.setattr(module, "read_iv_snapshot_dates", lambda: [])
    monkeypatch.setattr(module, "read_etf_flow", lambda *, asset: {"days": []})
    path = tmp_path / f"public/v1/crypto/series/{sid}.json"
    path.parent.mkdir(parents=True)
    now = datetime(2026, 12, 19, tzinfo=UTC)

    def inspect(points, symbol="BTCUSDT"):
        path.write_text(json.dumps(dict(
            seriesId=sid, source="binance_public_api", sourceSeriesId=symbol,
            frequency="daily", observations=points,
        )), encoding="utf8")
        return module.crypto_coverage_checks(now)[1]

    points = [{"date": "2024-07-10", "value": 1}, {"date": "2024-07-12", "value": 2}]
    item = inspect(points)
    assert item["status"] == "info"
    assert item["evidence"]["reason"] == "historical_gap"
    assert item["evidence"]["gaps"][0]["missingDates"] == ["2024-07-11"]
    assert inspect(points, symbol="ETHUSDT")["status"] == "warning"
    assert inspect([])["status"] == "warning"
    assert inspect(points + [points[-1]])["status"] == "warning"
    assert inspect([{"date": "2026-12-18", "value": None}])["status"] == "warning"
    assert inspect([{"date": "2026-12-18", "value": "inf"}])["status"] == "warning"
    assert inspect([{"date": "2026-12-16", "value": 1},
                    {"date": "2026-12-18", "value": 2}])["status"] == "warning"

    def failed():
        raise module.sqlite3.OperationalError("unavailable")

    monkeypatch.setattr(module, "read_iv_snapshot_dates", failed)
    assert inspect(points)["status"] == "info"
    result = module.crypto_coverage_checks(now)
    assert result[2]["key"] == "crypto.coverage.iv" and result[2]["status"] == "error"
    assert result[3]["key"] == "crypto.coverage.etf" and result[3]["status"] == "warning"
    path.write_text("malformed", encoding="utf8")
    assert module.crypto_coverage_checks(now)[0]["status"] == "error"
