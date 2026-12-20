import json
from copy import deepcopy
from datetime import date, datetime

import pytest

from app import research_provider_overseas as provider
from app.research_fedwatch import aggregated_probabilities
from app.research_provider_errors import ResearchProviderError

# Original contract prices in the user's CME screenshot; no fitted probabilities.
PRICES = dict(
    zip(
        [
            "OCT 26",
            "NOV 26",
            "DEC 26",
            "JAN 27",
            "FEB 27",
            "MAR 27",
            "APR 27",
            "MAY 27",
            "JUN 27",
            "JUL 27",
            "AUG 27",
            "SEP 27",
            "OCT 27",
        ],
        [
            96.115,
            96.08,
            95.92,
            95.85,
            95.765,
            95.69,
            95.595,
            95.515,
            95.455,
            95.425,
            95.405,
            95.39,
            95.38,
        ],
        strict=True,
    )
)
MEETINGS = [day for day in provider._FOMC_MEETINGS if day >= date(2026, 10, 18)]
EXPECTED = [
    {"375-400": 84.50, "400-425": 15.50},
    {"400-425": 97.54, "425-450": 2.46},
    {"400-425": 58.50, "425-450": 41.50},
    {"425-450": 92.79, "450-475": 7.21},
    {"425-450": 58.50, "450-475": 41.50},
    {"425-450": 23.36, "450-475": 76.64},
    {"425-450": 14.50, "450-475": 85.50},
]


def test_reproduces_cme_aggregated_screenshot_with_identical_quotes():
    result = aggregated_probabilities(PRICES, MEETINGS, 3.88)
    assert [row["probabilities"] for row in result] == EXPECTED
    assert result[-1]["date"] == "2027-07-28"  # No November quote: no invented Sep/Oct anchors.
    assert all(sum(row["probabilities"].values()) == 100 for row in result)


def test_anchor_cannot_propagate_forward_through_multiple_meetings():
    changed = deepcopy(PRICES)
    changed["OCT 26"] = 96.116
    a = aggregated_probabilities(PRICES, MEETINGS, 3.88)
    b = aggregated_probabilities(changed, MEETINGS, 3.88)
    assert len(a) == len(b)
    # Changing the reference affects every future meeting; it does not recursively drift.
    assert b[1]["probabilities"] == {"400-425": 97.09, "425-450": 2.91}
    assert b[3]["probabilities"] == {"425-450": 92.34, "450-475": 7.66}


def test_cuts_month_end_and_missing_initial_anchor():
    meetings = [date(2026, 10, 31), date(2026, 12, 9)]
    result = aggregated_probabilities({"OCT 26": 96.12, "NOV 26": 96.37}, meetings, 3.88)
    assert result[0]["probabilities"] == {"350-375": 100.0}
    with pytest.raises(ResearchProviderError, match="anchor_missing"):
        aggregated_probabilities({"OCT 26": 96.115}, MEETINGS, 3.88)
    invalid = deepcopy(PRICES)
    invalid["NOV 26"] = float("nan")
    with pytest.raises(ResearchProviderError, match="invalid_futures"):
        aggregated_probabilities(invalid, MEETINGS, 3.88)


def test_fetch_publishes_method_and_input_snapshot_with_missing_tail(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(provider, "_fedwatch_today", lambda: date(2026, 10, 18))
    monkeypatch.setattr(
        provider,
        "_fetch_fed_fund_settlements",
        lambda: (PRICES, "test curve", {"quoteAsOf": "2026-10-16T20:00:00+00:00"}),
    )
    metadata = {"observationDate": "2026-10-15", "via": "macro_series"}
    monkeypatch.setattr(provider, "_fetch_effr", lambda _: (3.88, metadata))
    result = provider.fetch_fedwatch()
    assert result["methodology"] == "cme_aggregated_v1" and result["probabilityUnit"] == "percent"
    assert result["missingMeetings"] == ["2027-09-15", "2027-10-27"]
    assert result["meetings"][1]["probabilities"] == EXPECTED[1]
    archive, = (tmp_path / "history/research/fedwatch").glob("*.json")
    assert json.loads(archive.read_text(encoding="utf-8"))["effrInput"] == metadata
    assert result["effrInput"] == metadata


@pytest.mark.parametrize(
    ("now", "observed", "release"),
    [
        ("2026-12-19T05:00:00Z", "2026-12-17", "2026-12-18"),  # Saturday in New York
        ("2026-12-21T13:59:59Z", "2026-12-17", "2026-12-18"),  # Monday before release
        ("2026-12-21T14:00:00Z", "2026-12-18", "2026-12-21"),
        ("2026-11-26T18:30:00Z", "2026-11-24", "2026-11-25"),  # Thanksgiving
        ("2026-11-27T15:00:00Z", "2026-11-25", "2026-11-27"),
        ("2026-07-06T13:00:00Z", "2026-07-03", "2026-07-06"),  # July 4 on Saturday
        ("2027-07-06T14:00:00Z", "2027-07-02", "2027-07-06"),  # July 4 on Sunday
        ("2027-01-04T15:00:00Z", "2026-12-31", "2027-01-04"),
    ],
)
def test_effr_release_dates_are_separate_from_cme_trading_dates(now, observed, release):
    assert provider._effr_dates(datetime.fromisoformat(now)) == (
        date.fromisoformat(observed),
        date.fromisoformat(release),
    )


WEEKEND = datetime.fromisoformat("2026-12-19T05:01:00Z")


def macro_effr(tmp_path, monkeypatch, **changes):
    from app.research_local_data import write_local_json

    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    series = {
        "seriesId": "effr",
        "source": "fred",
        "sourceSeriesId": "EFFR",
        "unit": "percent",
        "frequency": "daily_business_day",
        "timezone": "America/New_York",
        "observationDate": "2026-12-17",
        "retrievedAt": "2026-12-18T16:21:18Z",
        "status": "ready",
        "isStale": False,
        "latestValue": 4.14,
        **changes,
    }
    series.setdefault(
        "observations",
        [{"date": series["observationDate"], "value": series["latestValue"]}],
    )
    write_local_json("public/v1/macro/series/effr.json", series)


def test_fedwatch_shares_todays_fred_observation_without_a_second_request(tmp_path, monkeypatch):
    macro_effr(tmp_path, monkeypatch)
    monkeypatch.setattr(provider, "_get", lambda *a, **kw: pytest.fail("duplicate request"))
    value, meta = provider._fetch_effr(WEEKEND)
    assert value == 4.14
    assert meta == {
        "source": "fred",
        "sourceSeriesId": "EFFR",
        "unit": "percent",
        "observationDate": "2026-12-17",
        "via": "macro_series",
        "retrievedAt": "2026-12-18T16:21:18Z",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"sourceSeriesId": "DFF"},
        {"source": "other"},
        {"unit": "basis_points"},
        {"observations": [{"date": "2026-12-17", "value": 1.23}]},
        {"observationDate": "2026-12-18"},
        {"retrievedAt": "2026-12-19T09:00:00Z"},
        {"retrievedAt": "2026-12-18T16:30:00"},
        {"latestValue": None},
        {"latestValue": "Infinity"},
    ],
)
def test_effr_rejects_invalid_rate_or_wrong_identity(tmp_path, monkeypatch, changes):
    macro_effr(tmp_path, monkeypatch, **changes)
    monkeypatch.setattr(provider, "_get", lambda *a, **kw: pytest.fail("unexpected request"))
    with pytest.raises(ResearchProviderError):
        provider._fetch_effr(WEEKEND)


class FredResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


@pytest.mark.parametrize(
    "changes",
    [
        {"observationDate": "2026-12-16"},
        {"isStale": True},
        {"status": "degraded"},
        {"qualityFlags": ["upstream_refresh_failed"]},
    ],
)
def test_effr_requires_same_release_if_local_source_has_not_updated(tmp_path, monkeypatch, changes):
    macro_effr(tmp_path, monkeypatch, **changes)

    def get(url, *, params):
        assert url == provider._FRED_CSV_URL
        assert params == {"id": "EFFR", "cosd": "2026-12-17", "coed": "2026-12-19"}
        return FredResponse("observation_date,EFFR\r\n2026-12-17,4.15\r\n")

    monkeypatch.setattr(provider, "_get", get)
    value, meta = provider._fetch_effr(WEEKEND)
    assert value == 4.15
    assert meta["via"] == "fred_csv"
    assert meta["observationDate"] == "2026-12-17"


@pytest.mark.parametrize(
    "text",
    [
        "DATE,DFF\n2026-12-17,4.14",
        "DATE,EFFR\n2026-12-16,4.14\n2026-12-17,.",
        "DATE,EFFR\n2026-12-17,4.14\n2026-12-17,4.13",
        "DATE,EFFR\n2026-12-17,NaN",
    ],
)
def test_effr_rejects_unconfirmed_csv_when_local_artifact_is_absent(tmp_path, monkeypatch, text):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(provider, "_get", lambda *a, **kw: FredResponse(text))
    with pytest.raises(ResearchProviderError):
        provider._fetch_effr(WEEKEND)


def test_effr_never_uses_an_old_value_after_upstream_failure(tmp_path, monkeypatch):
    macro_effr(tmp_path, monkeypatch, observationDate="2026-12-16")

    def forbidden(*args, **kwargs):
        raise ResearchProviderError("403 Forbidden")

    monkeypatch.setattr(provider, "_get", forbidden)
    with pytest.raises(ResearchProviderError, match="403 Forbidden"):
        provider._fetch_effr(WEEKEND)


def test_yahoo_source_retains_native_quote_time_and_extra_anchor_month(monkeypatch):
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "spark": {
                    "result": [
                        {
                            "symbol": "ZQV26.CBT",
                            "response": [
                                {
                                    "meta": {
                                        "regularMarketPrice": 96.115,
                                        "regularMarketTime": 1792180800,
                                    }
                                }
                            ],
                        }
                    ]
                }
            }

    def get(*args, **kwargs):
        calls.append(kwargs)
        return Response()

    monkeypatch.setattr(provider, "_get", get)
    monkeypatch.setattr(provider, "_fedwatch_today", lambda: date(2026, 10, 18))
    prices, meta = provider._fetch_yahoo_zq_settlements()
    assert len(calls[0]["params"]["symbols"].split(",")) == 14
    assert prices == {"OCT 26": 96.115}
    assert meta["quoteAsOf"] == meta["contractQuoteTimes"]["OCT 26"]

def test_display_rounded_futures_input_explains_small_cme_difference():
    # Controlled sensitivity example; the hidden raw CME quote is not available.
    prices=dict(zip(PRICES,[96.1163,96.0925,95.9425,95.8725,95.7825,95.7075,95.6125,95.5325,95.4675,95.4375,95.4125,95.3975,95.3850],strict=True))
    rounded=aggregated_probabilities(prices,MEETINGS,3.88)
    prices['OCT 26']=96.11625
    precise=aggregated_probabilities(prices,MEETINGS,3.88)
    assert rounded[0]['probabilities']['375-400']==89.46
    assert precise[0]['probabilities']['375-400']==89.48
    assert precise[1]['probabilities']['375-400']==6.82
