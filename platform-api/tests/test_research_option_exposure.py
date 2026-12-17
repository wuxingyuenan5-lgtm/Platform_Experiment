from datetime import UTC, datetime
import json

import pytest
from pydantic import ValidationError

from app.research_option_exposure import OptionExposureSnapshot, read_option_snapshot
from app.research_provider_macro_dashboard import MacroDashboardResponse

pytestmark = pytest.mark.unit


def snapshot():
    return OptionExposureSnapshot.model_validate(
        dict(
            market="deribit",
            status="ready",
            source="Deribit",
            sourceUrl="https://www.deribit.com",
            collectedAt="2026-10-11T05:00:00+00:00",
            asOf="2026-10-11T05:00:00+00:00",
            underlyingPrice="80000",
            model="black76_forward_gamma",
            oiUnit="BTC",
            totalContracts=1,
            excludedContracts=0,
            totalOpenInterest="2.123456789",
            includedOpenInterest="2.123456789",
            legs=[
                dict(
                    symbol="BTC-test",
                    expiry="2026-10-20T08:00:00+00:00",
                    strike="80000",
                    side="call",
                    openInterest="2.123456789",
                    gamma="0.00001",
                    underlyingPrice="80000",
                    multiplier="1",
                    exposureUsd="1359.01234496",
                )
            ],
        )
    )


def test_decimal_and_freshness():
    item = snapshot()
    assert str(item.legs[0].open_interest) == "2.123456789"
    item.apply_freshness(datetime(2026, 10, 11, 11, 30, tzinfo=UTC))
    assert item.status == "ready"
    item.apply_freshness(datetime(2026, 10, 11, 12, 1, tzinfo=UTC))
    assert item.status == "stale"
    assert "snapshot_refresh_due" in item.quality_flags


def test_inconsistent_coverage_and_naive_time_rejected():
    data = snapshot().model_dump(mode="json", by_alias=True)
    data["includedOpenInterest"] = "3"
    with pytest.raises(ValidationError):
        OptionExposureSnapshot.model_validate(data)
    data = snapshot().model_dump(mode="json", by_alias=True)
    data["collectedAt"] = "2026-10-11T05:00:00"
    with pytest.raises(ValidationError):
        OptionExposureSnapshot.model_validate(data)


def test_dashboard_failure_marks_option_snapshot_stale():
    d = MacroDashboardResponse(
        status="ready", as_of="2026-10-11", groups={}, option_exposure={"deribit": snapshot()}
    )
    stale = d.stale_copy()
    assert stale.option_exposure["deribit"].status == "stale"
    assert d.option_exposure["deribit"].status == "ready"


def test_monthly_and_native_snapshots_use_independent_archives(tmp_path, monkeypatch):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monthly = tmp_path / "history/crypto/tardis-options/deribit/2019-04-01.json"
    monthly.parent.mkdir(parents=True)
    record = snapshot().model_dump(mode="json", by_alias=True)
    monthly.write_text(json.dumps({**record, "source": "Tardis · Deribit"}), encoding="utf-8")
    native = tmp_path / "public/v1/crypto/gex/deribit.json"
    native.parent.mkdir(parents=True)
    native.write_text(json.dumps(record), encoding="utf-8")

    historical = read_option_snapshot("deribit", None, monthly=True)
    assert historical["dates"] == ["2019-04-01"]
    assert historical["data"]["source"] == "Tardis · Deribit"
    assert historical["data"]["status"] == "ready"
    assert read_option_snapshot("deribit", None)["data"]["source"] == "Deribit"
