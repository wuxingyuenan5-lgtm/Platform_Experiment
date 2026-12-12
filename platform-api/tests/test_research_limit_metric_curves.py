from app.research_limit_metric_curves import extract_metric_curves


def test_extracts_existing_two_line_curve_without_changing_values():
    market = {
        "intraday": {
            "series": {
                "zt": {
                    "today": [["09:30", 12], ["10:00", 18]],
                    "yesterday": [{"time": "09:30", "value": 8}],
                }
            }
        }
    }

    assert extract_metric_curves(market, "zt") == {
        "metricKey": "zt",
        "today": [
            {"time": "09:30", "value": 12.0},
            {"time": "10:00", "value": 18.0},
        ],
        "yesterday": [{"time": "09:30", "value": 8.0}],
        "index": [],
    }


def test_missing_curve_is_not_invented_and_highest_board_is_not_clickable():
    market = {"intraday": {"series": {"zt": {"today": []}}}}

    assert extract_metric_curves(market, "zt") is None
    assert extract_metric_curves(market, "max") is None


def test_pace_projects_percentage_and_index_separately_from_traded_amounts():
    market = {
        "turnover": {
            "pace": {
                "curve": [["09:31", -26.36, 55794308012, 75763976777]],
                "index_curve": [["09:31", -0.18, 3594.06]],
            }
        }
    }
    result = extract_metric_curves(market, "pace")
    assert result["today"] == [{"time": "09:31", "value": -26.36}]
    assert result["index"] == [{"time": "09:31", "value": -0.18}]
    assert result["indexPrices"]["09:31"] == 3594.06
    assert result["amounts"]["09:31"] == [55794308012, 75763976777]
