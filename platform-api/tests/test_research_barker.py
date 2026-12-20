import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import research_barker as barker
from app import research_routes
from app.auth import Principal, require_principal

pytestmark = pytest.mark.unit


def page():
    rows = [
        {
            "id": 73,
            "asset_symbol": "USDT",
            "asset_class": "stablecoin",
            "campaign_apy": 0.18,
            "end_date": "2027-01-24T23:59:59Z",
            "lock_days": 0,
            "redemption_days": 7,
            "notes": "限额分段",
        }
    ]
    data = json.dumps({"initialCampaigns": rows})
    markup = "".join(
        f"<script>self.__next_f.push({json.dumps([1, part], separators=(',', ':'))})</script>"
        for part in (data[:25], data[25:])
    )
    return (
        markup
        + """
    <p>1 个进行中的稳定币收益活动</p>
    <div class="interactive-card">
       <div>Duplicate mobile card</div>
       <div>
        <div><span>Test</span><span>B</span><span>钱包</span><span>→</span><span>活动</span></div>
        <div><span class="campaign-apy-value">15.77%</span>
        <button aria-label="含外部激励的总 APY"></button>
        <span>$5,000 本金到期总收益 $150.00</span></div>
        <div><span>无限额</span><span>赎回7天</span></div>
        <div>截止 2027-01-25 07:59</div>
        <div><a href="/campaigns/73#comments">查看</a></div>
       </div>
    </div>"""
    )


def test_barker_projects_visible_rate_not_raw_apy():
    cards = barker.parse_campaigns(page())
    assert cards == [
        {
            "id": "73",
            "platform": "B",
            "entry": "钱包",
            "product": "活动",
            "name": "Test",
            "asset": "USDT",
            "apyPct": "15.77",
            "apyNote": "含外部激励的总 APY",
            "example": "$5,000 本金到期总收益 $150.00",
            "tags": ["无限额", "赎回7天"],
            "notes": "限额分段",
            "lockDays": 0,
            "redemptionDays": 7,
            "expiresAt": "2027-01-24T23:59:59Z",
        }
    ]
    assert barker.parse_campaigns(page().replace("15.77%", "0.00%"))[0]["apyPct"] == "0.00"
    for bad in [
        page().replace("1 个进行中", "2 个进行中"),
        page().replace("15.77%", "—"),
        "<html></html>",
    ]:
        with pytest.raises(ValueError):
            barker.parse_campaigns(bad)


def test_barker_daily_snapshot_and_failure_preserve_previous(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    calls = []

    def upstream(url, **kwargs):
        assert url == "https://app.barker.money/campaigns"
        assert kwargs["trust_env"] and "zh-CN" in kwargs["headers"]["Accept-Language"]
        calls.append(url)
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            text=page() if len(calls) == 1 else "upstream error",
        )

    monkeypatch.setattr(httpx, "get", upstream)
    assert barker.read_campaigns()["status"] == "no_data"
    assert barker.refresh_campaigns() == "ready"
    first = barker.read_campaigns()
    assert barker.refresh_campaigns() == "up_to_date"
    assert len(calls) == 1
    yesterday = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    barker.write_local_json(
        barker.PATH, first | {"retrievedAt": yesterday, "attemptedAt": yesterday}
    )
    assert barker.read_campaigns()["status"] == "stale"
    assert barker.refresh_campaigns() == "stale"
    stale = barker.read_campaigns()
    assert stale["campaigns"] == first["campaigns"] and stale["retrievedAt"] == yesterday
    assert barker.refresh_campaigns() == "stale" and len(calls) == 2


def test_route_reads_local_only_for_research_users(monkeypatch, tmp_path):
    monkeypatch.setenv("HEDGE_BOARD_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: pytest.fail("unexpected upstream"))
    app = FastAPI()
    app.include_router(research_routes.router)
    client = TestClient(app)
    path = "/api/v1/research/crypto/barker-campaigns"
    assert client.get(path).status_code == 401
    app.dependency_overrides[require_principal] = lambda: Principal("test", (), "session")
    assert client.get(path).status_code == 403
    app.dependency_overrides[require_principal] = lambda: Principal("test", ("admin",), "session")
    response = client.get(path)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    assert response.json()["campaigns"] == []
