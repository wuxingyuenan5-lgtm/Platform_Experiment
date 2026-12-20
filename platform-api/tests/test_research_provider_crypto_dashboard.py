from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app import research_provider_crypto_dashboard as crypto
from app.research_provider_crypto_dashboard import CryptoDashboardProvider

pytestmark = pytest.mark.unit


def test_closed_halvings_keep_producer_quality_but_open_cycle_must_be_current():
    from datetime import UTC, datetime

    response = _Response().json()
    row = response["groups"]["binanceSpot"][0]
    response["groups"] = {
        "halvingCycles": [
            {**row, "seriesId": "btc_halving_2016", "qualityFlags": ["closed_cycle"]},
            {
                **row,
                "seriesId": "btc_halving_2020",
                "qualityFlags": ["closed_cycle"],
                "status": "degraded",
                "isStale": True,
            },
            {**row, "seriesId": "btc_halving_2024", "qualityFlags": ["ongoing_cycle"]},
        ],
    }
    result = crypto.MacroDashboardResponse.model_validate(response)
    result.apply_freshness(datetime(2026, 12, 1, tzinfo=UTC))
    assert [(item.status, item.is_stale) for item in result.groups["halvingCycles"]] == [
        ("ready", False),
        ("degraded", True),
        ("stale", True),
    ]


class _Response:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "status": "ready",
            "asOf": "2026-09-02",
            "groups": {
                "binanceSpot": [
                    {
                        "seriesId": "binance_btc_spot",
                        "label": "Binance BTCUSDT Spot",
                        "status": "ready",
                        "latestValue": 77439,
                        "unit": "price",
                        "frequency": "daily",
                        "timezone": "UTC",
                        "source": "binance_public_api",
                        "priceLower": "0.123456789",
                        "priceUpper": "1.234567891",
                        "isStale": False,
                        "methodologyVersion": "binance_spot_daily_close_v1",
                        "qualityFlags": ["venue_binance", "mode_venue_not_aggregate"],
                        "observations": [{"date": "2026-09-01", "value": 77439}],
                    }
                ]
            },
        }


class _Client:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def get(self, *_args, **_kwargs):
        return _Response()


def test_crypto_dashboard_provider_preserves_decimal(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(crypto, "read_local_json", lambda _path: _Response().json())
    provider = CryptoDashboardProvider(timeout_seconds=5, user_agent="test")
    contract = asyncio.run(provider.get())
    assert str(contract.groups["binanceSpot"][0].latest_value) == "77439"
    assert str(contract.groups["binanceSpot"][0].price_lower) == "0.123456789"
    spot = contract.model_dump(mode="json", by_alias=True)["groups"]["binanceSpot"][0]
    assert spot["priceUpper"] == "1.234567891"
