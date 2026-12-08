import json
from datetime import date, timedelta
from decimal import Decimal

from app.research_core_index_participation import core_index_projection


def test_projection_uses_closed_daily_prices_and_complete_dated_membership():
    start = date(2025, 1, 1)
    days = [(start + timedelta(days=i)).isoformat() for i in range(255)]
    cutoff = days[-2]
    observations = {
        day: {"date": day, "count": 300, "expected": 300, "medianTurnover": "2"}
        for day in days[-62:-1]
    }
    observations[days[-3]]["count"] = 299
    contents = {
        "prices": {"000300.SH": {day: n + 100 for n, day in enumerate(days)}},
        "observations": {"000300.SH": observations},
    }
    price, trade = core_index_projection(contents, [], [], [], cutoff)
    assert price[0]['date'] == cutoff
    assert price[0]['deviation200'] is not None
    assert trade[0]['sampleCount'] == 60
    assert Decimal(trade[0]['turnoverRank']) == 50
    json.dumps([price, trade])


def test_projection_preserves_existing_complete_rank_inputs_on_overlapping_date():
    day = '2026-11-30'
    native = {'date': day, 'code': '000300', 'expected': 300, 'count': 300, 'medianTurnover': '1.2'}
    old = {'date': day, 'count': 290, 'expected': 300, 'medianTurnover': '2'}
    _, trade = core_index_projection(
        {'observations': {'000300.SH': {day: old}}}, [], [native], [native], day,
    )
    assert trade[0]['medianTurnover'] == '1.2'
    assert trade[0]['sampleCount'] == 1
    assert trade[0]['turnoverRank'] is None
