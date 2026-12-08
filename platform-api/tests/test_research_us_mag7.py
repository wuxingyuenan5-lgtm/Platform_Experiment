from app.research_us_mag7 import parse_mag7_topic

TOPIC = """
Topic of the Week “Mag 7” Reported Lower Earnings Growth Than Other 493 S&P 500 Companies for
Q3
On September 30, the estimated earnings growth rate for the “Magnificent 7” companies for Q3
2026 was 33.6%.
Overall, 57% (4 out of 7) of the “Magnificent 7” companies reported a positive EPS surprise,
compared to 84% for all S&P 500 companies.
Earnings reported by the “Magnificent 7” companies fell short of estimates by 4.9% in
aggregate, while earnings reported by all S&P 500 companies have exceeded estimates by 3.5% in
aggregate.
The actual earnings growth rate for the “Magnificent 7” companies for Q3 is 27.0%, which is
below the estimate of 33.6% on September 30.
The blended earnings growth rate for the other 493 S&P 500 companies has increased to 34.7%
today from 27.7% on September 30.
Thus, the actual earnings growth rate for the “Magnificent 7” companies for Q3 2026 (27.0%) is
lower than the blended earnings growth rate for the other 493 S&P 500 companies for Q3 2026
(32.6%).
"""


def test_mag7_topic_keeps_groups_and_signs():
    result = parse_mag7_topic(TOPIC)
    assert result["period"] == "Q32026"
    assert result["mag7"] == {
        "count": 7,
        "epsBeatPct": 57.0,
        "epsBeatCount": 4,
        "earningsSurprisePct": -4.9,
        "actualEarningsGrowthPct": 27.0,
        "estimateEarningsGrowthPct": 33.6,
    }
    assert result["other493"]["count"] == 493
    assert result["other493"]["blendedEarningsGrowthPct"] == 34.7
    assert result["other493"]["priorEarningsGrowthPct"] == 27.7
    assert result["other493"]["blendedEarningsGrowthComparisonPct"] == 32.6
    assert result["index"] == {"epsBeatPct": 84.0, "earningsSurprisePct": 3.5}


def test_mag7_topic_does_not_infer_missing_fields_or_parse_other_report():
    result = parse_mag7_topic(TOPIC.replace("57% (4 out of 7)", "57%"))
    assert result["mag7"]["earningsSurprisePct"] == -4.9
    assert "epsBeatCount" not in result["mag7"]
    assert parse_mag7_topic("S&P 500 earnings growth was 32.9% with no topic section") is None
