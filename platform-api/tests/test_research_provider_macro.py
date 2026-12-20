from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from app import research_provider_macro as macro
from app.research_provider_errors import ResearchProviderError
from app.research_provider_macro import MacroResearchProvider

pytestmark = pytest.mark.unit


class _Response:
    def __init__(self, payload: Any) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self._payload


class _Client:
    def __init__(self, payload: Any, **_: Any) -> None:
        self._payload = payload

    async def __aenter__(self) -> _Client:
        return self

    async def __aexit__(self, *_: Any) -> None:
        return None

    async def get(self, _url: str, **_kwargs: Any) -> _Response:
        return _Response(self._payload)


def _provider(monkeypatch: pytest.MonkeyPatch, payload: Any) -> MacroResearchProvider:
    monkeypatch.setattr(macro, "read_local_json", lambda _path: payload)
    return MacroResearchProvider(timeout_seconds=7.5, user_agent="research-test")


def test_macro_provider_reads_platform_data_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _provider(
        monkeypatch,
        {
            "schemaVersion": "1.0",
            "status": "ready",
            "source": "Polymarket whitelist; CME FedWatch API not_configured",
            "updatedAt": "2026-08-24T06:18:00Z",
            "events": [
                {
                    "id": "us-recession-by-end-2026",
                    "label": "US recession by end of 2026?",
                    "category": "macro",
                    "probability": 8,
                    "history": [
                        {
                            "observedAt": "2026-08-24T06:01:00Z",
                            "probability": 8,
                        }
                    ],
                }
            ],
        },
    )

    contract = asyncio.run(provider.macro_expectation_contract())

    assert contract.status == "ready"
    assert contract.events[0].id == "us-recession-by-end-2026"
    assert contract.events[0].probability == 8.0
    assert contract.events[0].history[0].probability == 8.0


def test_macro_provider_rejects_ready_empty_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _provider(
        monkeypatch,
        {
            "schemaVersion": "1.0",
            "status": "ready",
            "source": "platform-data",
            "updatedAt": "2026-08-24T06:18:00Z",
            "events": [],
        },
    )

    with pytest.raises(
        ResearchProviderError,
        match="macro_expectation_feed_ready_without_events",
    ):
        asyncio.run(provider.macro_expectation_contract())


def test_macro_provider_accepts_not_configured_without_fake_probability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _provider(
        monkeypatch,
        {
            "schemaVersion": "1.0",
            "status": "not_configured",
            "source": "CME FedWatch API",
            "updatedAt": "2026-08-24T06:18:00Z",
            "events": [],
        },
    )

    contract = asyncio.run(provider.macro_expectation_contract())

    assert contract.status == "not_configured"
    assert contract.events == []


def test_macro_provider_reports_missing_local_feed_as_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        macro,
        "read_local_json",
        lambda _path: (_ for _ in ()).throw(
            ResearchProviderError("local_data_not_found:public/v1/macro/expectations.json")
        ),
    )
    provider = MacroResearchProvider(timeout_seconds=7.5, user_agent="research-test")

    contract = asyncio.run(provider.macro_expectation_contract())

    assert contract.status == "not_configured"
    assert contract.events == []


def test_legacy_adapter_uses_only_configured_feed_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _provider(
        monkeypatch,
        {
            "schemaVersion": "1.0",
            "status": "ready",
            "source": "platform-data",
            "updatedAt": "2026-08-24T06:18:00Z",
            "events": [
                {
                    "id": "negative-gdp-growth-2026",
                    "label": "Negative GDP growth in 2026?",
                    "category": "macro",
                    "probability": 4,
                    "history": [
                        {
                            "observedAt": "2026-08-24T04:48:00Z",
                            "probability": 4,
                        }
                    ],
                }
            ],
        },
    )

    events = asyncio.run(provider.macro_expectation_events())

    assert len(events) == 1
    assert events[0].event_id == "negative-gdp-growth-2026"
    assert events[0].current_probability_pct == Decimal("4")


def test_event_only_http_read_skips_meeting_archive_and_preserves_full_contract(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app import research_routes
    from app.auth import Principal, require_principal

    calls = []
    document = {
        "schemaVersion": "1.0",
        "status": "ready",
        "source": "platform-data",
        "updatedAt": "2026-12-18T16:00:00Z",
        "events": [{"id": "one", "label": "Event", "category": "macro", "probability": 0}],
    }

    def read(path):
        calls.append(path)
        if path.endswith("fomc-meetings.json"):
            return {"status": "stale", "meetings": []}
        return document

    monkeypatch.setattr(macro, "read_local_json", read)
    monkeypatch.setattr(
        research_routes,
        "_macro_expectation_provider",
        MacroResearchProvider(timeout_seconds=1, user_agent="test"),
    )
    app = FastAPI()
    app.include_router(research_routes.router)
    app.dependency_overrides[require_principal] = lambda: Principal("alice", ("ceo",), "session")
    url = "/api/v1/research/macro/expectations"
    with TestClient(app) as client:
        small = client.get(url, params={"include_fomc": "false"})
        assert small.status_code == 200
        assert calls == ["public/v1/macro/expectations.json"]
        assert "fomcStatus" not in small.json() and "fomcMeetings" not in small.json()
        assert small.json()["events"][0]["history"] == []
        assert small.json()["events"][0]["probability"] == 0
        assert small.json()["updatedAt"] == document["updatedAt"]
        full = client.get(url)
        assert full.status_code == 200 and calls[-1].endswith("fomc-meetings.json")
        assert full.json()["fomcStatus"] == "stale" and full.json()["fomcMeetings"] == []
        assert full.json()["events"] == small.json()["events"]
        assert full.headers["cache-control"] == small.headers["cache-control"]
        assert "private" in small.headers["cache-control"]
        document["schemaVersion"] = "invalid"
        calls.clear()
        previous = client.get(url, params={"include_fomc": "false"}).json()
        assert previous["status"] == "stale" and previous["events"] == small.json()["events"]
        assert calls == ["public/v1/macro/expectations.json"] and "fomcStatus" not in previous
        assert client.get(url, params={"include_fomc": "maybe"}).status_code == 422


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        ("local_data_not_found:meetings", "not_configured"),
        ("local_data_unavailable:meetings", "error"),
        ("unexpected_status", "error"),
    ],
)
def test_meeting_errors_are_distinct_from_an_absent_archive(monkeypatch, failure, expected):
    def read(path):
        if path.endswith("fomc-meetings.json"):
            if failure == "unexpected_status":
                return {"status": "invalid", "meetings": []}
            raise ResearchProviderError(failure)
        return {
            "schemaVersion": "1.0",
            "status": "ready",
            "source": "platform-data",
            "updatedAt": "2026-12-18T12:00:00Z",
            "events": [{"id": "one", "label": "Event", "category": "macro", "probability": 50}],
        }

    monkeypatch.setattr(macro, "read_local_json", read)
    provider = MacroResearchProvider(timeout_seconds=1, user_agent="test")
    result = asyncio.run(provider.macro_expectation_contract())
    assert result.status == "ready" and result.events[0].probability == 50
    assert result.fomc_status == expected and result.fomc_meetings == []
