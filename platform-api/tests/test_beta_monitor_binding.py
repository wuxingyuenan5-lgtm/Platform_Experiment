from datetime import UTC, datetime
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import runtime_transport
from app.auth import AuthenticationMiddleware
from app.catalog import BETA_INSTANCE
from app.catalog_routes import create_catalog_router
from app.config import get_settings
from app.database import connection, initialize_database
from app.live_venue_snapshot_sync import discover_live_accounts
from app.user_service import create_initial_ceo, issue_browser_session

PATH = f"/api/v1/strategies/instances/{BETA_INSTANCE}/accounts"
ACCOUNT = "bybit-beta-" + "a" * 32


@pytest.fixture
def signed(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "monitor.db"))
    monkeypatch.setattr(settings, "live_trading_enabled", False)
    monkeypatch.setattr(settings, "auth_mode", "development")
    monkeypatch.setattr(settings, "browser_sessions_enabled", True)
    initialize_database()
    user = create_initial_ceo(username="Owner", password="correct horse battery staple")
    issued = issue_browser_session(
        user_id=user.id,
        ip_address="127.0.0.1",
        user_agent="pytest",
        now=datetime.now(UTC),
    )
    api = FastAPI()
    api.include_router(create_catalog_router("/api/v1"))
    api.add_middleware(AuthenticationMiddleware)
    runtime = Mock(return_value=httpx.Response(200, json={"accountId": ACCOUNT}))
    monkeypatch.setattr(runtime_transport, "post", runtime)
    with TestClient(api) as client:
        client.headers["Origin"] = settings.allowed_cors_origins[0]
        client.cookies.set(settings.session_cookie_name, issued.session_token)
        yield client, {"X-CSRF-Token": issued.csrf_token}, runtime


def test_beta_binding_is_scoped_audited_and_discoverable(signed):
    client, headers, runtime = signed
    before = set(discover_live_accounts())
    response = client.post(PATH, json={"name": " 趋势二号 "}, headers=headers)
    assert response.status_code == 200, response.text
    binding = response.json()
    assert binding["accountId"] == ACCOUNT and binding["accountCode"] == "Bybit · 趋势二号"
    assert binding["role"] == "monitor" and binding["capability"] == "read_only"
    assert runtime.call_args.kwargs["json"] == {"name": "趋势二号"}
    assert set(discover_live_accounts()) == before | {ACCOUNT}
    assert binding in client.get(PATH).json()
    assert client.post(PATH, json={"name": "趋势二号"}, headers=headers).status_code == 409
    assert runtime.call_count == 1
    assert client.post(PATH, json={"name": "新名字"}, headers=headers).status_code == 409
    with connection() as db:
        assert (
            db.execute(
                "SELECT count(*) FROM strategy_account_bindings WHERE account_id=?", (ACCOUNT,)
            ).fetchone()[0]
            == 1
        )
        assert (
            db.execute(
                "SELECT count(*) FROM audit_events WHERE subject_id=? "
                "AND event_type='strategy.beta_monitor_bound'",
                (ACCOUNT,),
            ).fetchone()[0]
            == 1
        )
        assert (
            db.execute(
                "SELECT account_id FROM strategy_account_bindings "
                "WHERE strategy_instance_id=? AND role='primary'",
                (BETA_INSTANCE,),
            ).fetchone()[0]
            == "account_bybit_bottom_fishing"
        )


def test_beta_requires_session_permission_and_csrf(signed, monkeypatch):
    client, headers, runtime = signed
    assert client.post(PATH, json={"name": "test"}).status_code == 403
    with monkeypatch.context() as local:
        local.setattr(
            "app.auth.has_permission", lambda roles, permission: permission != "settings.write"
        )
        assert client.post(PATH, json={"name": "test"}, headers=headers).status_code == 403
    assert (
        client.post(
            PATH, json={"name": "test", "accountId": "bybit-live-main"}, headers=headers
        ).status_code
        == 422
    )
    assert client.post(PATH, json={"name": " "}, headers=headers).status_code == 422
    client.cookies.clear()
    assert client.post(PATH, json={"name": "test"}, headers=headers).status_code in (401, 403)
    runtime.assert_not_called()


@pytest.mark.parametrize(
    "status,payload",
    [
        (409, {"detail": "cancelled"}),
        (503, {"detail": "never echo runtime body"}),
        (200, {"accountId": "bybit-live-main"}),
        (200, {}),
    ],
)
def test_failed_or_cancelled_enrollment_never_binds(signed, status, payload):
    client, headers, runtime = signed
    runtime.return_value = httpx.Response(status, json=payload)
    before = client.get(PATH).json()
    response = client.post(PATH, json={"name": "二号"}, headers=headers)
    assert response.status_code in (409, 502, 503)
    assert "never echo" not in response.text
    assert client.get(PATH).json() == before
    assert ACCOUNT not in discover_live_accounts()
