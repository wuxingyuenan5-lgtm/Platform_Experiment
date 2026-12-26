import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app import research_polymarket_fomc as fomc


def event(identifier="oct", end="2026-10-29T03:59:00Z", closed=False):
    return {
        "id": identifier,
        "slug": identifier,
        "startDate": "2026-10-01T00:00:00Z",
        "endDate": end,
        "closed": closed,
        "markets": [
            {
                "id": identifier + "hold",
                "groupItemTitle": "No change",
                "outcomes": '["Yes","No"]',
                "outcomePrices": '["0.9","0.1"]',
                "clobTokenIds": '["hold","no"]',
            },
            {
                "id": identifier + "cut",
                "groupItemTitle": "25 bps decrease",
                "outcomes": ["No", "Yes"],
                "outcomePrices": ["0.999", "0.001"],
                "clobTokenIds": ["no", "cut"],
            },
        ],
    }


def test_meeting_ny_date_and_complete_low_probability_legs():
    result = fomc.meeting_from_event(event(), datetime.now(UTC))
    assert result["meetingDate"] == "2026-10-28"
    assert result["outcomes"][1]["tokenId"] == "cut"
    assert result["outcomes"][1]["probability"] == 0.1


def test_history_deduplicates_updates_without_flat_synthetic_points():
    assert fomc.merge_history([], []) == []
    assert fomc.merge_history(
        [{"observedAt": "2026-12-20T01:02:00+00:00", "probability": 1}], [{"observedAt": "2026-12-20T01:02:00+00:00", "probability": 2}]
    ) == [{"observedAt": "2026-12-20T01:02:00+00:00", "probability": 2}]


def test_rollover_archives_prior_meeting_and_resolves_it(monkeypatch, tmp_path):
    monkeypatch.setattr(fomc, "hedge_board_data_root", lambda: tmp_path)

    def write(path, payload):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload))

    monkeypatch.setattr(fomc, "write_local_json", write)
    old = fomc.meeting_from_event(event(), datetime.now(UTC))
    write(fomc.ARTIFACT, {"meetings": [old]})
    calls = []

    def request(client, url, params):
        calls.append((url, params))
        if url == fomc.GAMMA:
            return (
                [event(closed=True)] if params.get("id") else [event("dec", "2026-12-10T04:59:00Z")]
            )
        return {"data": [], "pagination": {"has_more": False}}

    monkeypatch.setattr(fomc, "_request", request)
    assert fomc.refresh_fomc(force=True) == "ready"
    doc = json.loads((tmp_path / fomc.ARTIFACT).read_text())
    assert len(doc["meetings"]) == 2 and doc["meetings"][0]["closed"]
    assert doc["meetings"][1]["meetingDate"] == "2026-12-09"
    assert all(0 < p["end"] - p["start"] <= 14 * 86400 and p["bucket_seconds"] == 3600
               for u, p in calls if u == fomc.HISTORY)
    first_count = len([1 for u, p in calls if u == fomc.HISTORY])
    calls.clear()
    fomc.refresh_fomc(force=True)
    assert len([1 for u, p in calls if u == fomc.HISTORY]) < first_count


def test_data_api_window_keeps_actual_ticks_and_checks_exclusive_end():
    calls = []

    def request(params):
        calls.append(params)
        if "cursor" in params:
            return {"data": [{"timestamp": 5401, "price": 0, "resolution_seconds": 0},
                             {"timestamp": 7200, "price": 1, "resolution_seconds": 3600}],
                    "pagination": {"has_more": False}}
        return {"data": [{"timestamp": 0, "price": 1, "resolution_seconds": 3600},
                         {"timestamp": 3600, "price": 0.2345, "resolution_seconds": 3600}],
                "pagination": {"has_more": True, "next_cursor": "second"}}

    points = fomc.price_history_window(request, "yes", 1200, 7200)
    assert calls == [{"token_id": "yes", "start": 1200, "end": 7200, "bucket_seconds": 3600},
                     {"cursor": "second"}]
    assert [v["probability"] for v in points] == [23.45, 0]
    assert fomc.merge_history([], points) == [points[-1]]


def test_partial_pagination_preserves_per_outcome_watermark(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    def request(client, url, params):
        if url == fomc.GAMMA:
            return [event()]
        if params.get("token_id") == "hold":
            return {"data": [], "pagination": {"has_more": False}}
        return {"data": [], "pagination": {"has_more": True, "next_cursor": "repeating"}}

    monkeypatch.setattr(fomc, "_request", request)
    assert fomc.refresh_fomc(force=True) == "stale"
    doc = json.loads((tmp_path / fomc.ARTIFACT).read_bytes())
    hold, cut = doc["meetings"][0]["outcomes"]
    assert cut["historyThrough"] == "2026-10-01T00:00:00+00:00" and not cut["history"]
    assert hold["historyThrough"] == doc["updatedAt"]


@pytest.mark.parametrize("price", [False, -0.1, 1.01, float("nan"), None])
def test_history_rejects_invalid_price(price):
    with pytest.raises(ValueError):
        fomc.price_history_window(lambda params: {
            "data": [{"price": price, "timestamp": 3600, "resolution_seconds": 3600}],
            "pagination": {"has_more": False}}, "yes", 1, 7200)


def test_discovery_failure_retains_archive_and_marks_stale(monkeypatch, tmp_path):
    monkeypatch.setattr(fomc, "hedge_board_data_root", lambda: tmp_path)
    old = {"meetings": [fomc.meeting_from_event(event(), datetime.now(UTC))]}
    target = tmp_path / fomc.ARTIFACT
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(old))
    monkeypatch.setattr(
        fomc, "write_local_json", lambda path, payload: target.write_text(json.dumps(payload))
    )
    monkeypatch.setattr(
        fomc, "_request", lambda *args: (_ for _ in ()).throw(ValueError("offline"))
    )
    assert fomc.refresh_fomc(force=True) == "stale"
    assert json.loads(target.read_text())["meetings"] == old["meetings"]


def test_fomc_remains_available_when_generic_feed_is_missing(monkeypatch):
    import asyncio

    from app import research_provider_macro as provider
    from app.research_provider_errors import ResearchProviderError

    now = datetime.now(UTC)
    meeting = fomc.meeting_from_event(event(), now)

    def read(path):
        if path.endswith("fomc-meetings.json"):
            return {"status": "ready", "meetings": [meeting]}
        raise ResearchProviderError("local_data_not_found:" + path)

    monkeypatch.setattr(provider, "read_local_json", read)
    result = asyncio.run(
        provider.MacroResearchProvider(
            timeout_seconds=1, user_agent="test"
        ).macro_expectation_contract()
    )
    assert result.status == "not_configured"
    assert result.fomc_status == "ready"
    assert result.fomc_meetings[0].meeting_date == "2026-10-28"


def test_capture_names_remain_unique_when_source_responses_share_timestamp(monkeypatch, tmp_path):
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 29, 1, tzinfo=UTC)

    import sqlite3

    monkeypatch.setattr(fomc, "hedge_board_data_root", lambda: tmp_path)
    response = SimpleNamespace(
        content=b'{"history": []}',
        raise_for_status=lambda: None,
        json=lambda: {"history": []},
        url="https://example.test/history",
    )
    client = SimpleNamespace(get=lambda *args, **kwargs: response)
    monkeypatch.setattr(fomc, "datetime", Fixed)
    fomc._request(client, "https://example.test/history", {})
    fomc._request(client, "https://example.test/history", {})
    with sqlite3.connect(tmp_path / "raw/research/polymarket-fomc.sqlite3") as db:
        assert db.execute("select count(*) from files").fetchone()[0] == 2
        assert db.execute("select count(*) from objects").fetchone()[0] == 1



def test_hourly_merge_keeps_real_time_gaps_and_latest_revision():
    older = {"observedAt":"2026-12-21T01:08:00+00:00", "probability":10}
    newest = {"observedAt":"2026-12-21T09:56:00+08:00", "probability":11}
    later = {"observedAt":"2026-12-21T03:15:00+00:00", "probability":0}
    assert fomc.merge_history([newest], [older,later]) == [newest,later]


def test_no_prediction_requests_within_hour(tmp_path, monkeypatch):
    import datetime as dt
    from app import research_macro_expectations_refresh as macro

    stamp = (datetime.now(UTC) - dt.timedelta(minutes=50)).isoformat()
    for module, name in [(macro,"public/v1/macro/expectations.json"),(fomc,fomc.ARTIFACT)]:
        monkeypatch.setattr(module,"hedge_board_data_root",lambda:tmp_path)
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"updatedAt":stamp}))
    assert fomc.refresh_fomc() == "up_to_date"
    assert macro.refresh_macro_expectations() == "up_to_date"
