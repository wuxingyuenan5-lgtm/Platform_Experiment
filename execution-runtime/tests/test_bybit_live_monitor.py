import sqlite3
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pybit.exceptions import InvalidRequestError

from app import bybit_monitor as monitor
from app import bybit_monitor_dialog as dialog
from app import live_route_store as store
from app.bybit_live_adapter import BybitLiveAdapter
from app.config import Settings, get_settings
from app.gateway_errors import GatewayConfigurationError, GatewayRequestRejectedError
from app.gateway_routes import create_gateway_router
from app.secret_resolver import WindowsCredentialManagerProvider, parse_secret_reference


def candidate(uid=123, read_only=1):
    api = Mock()
    api.get_api_key_information.return_value = {
        "retCode": 0,
        "result": {"userID": uid, "readOnly": read_only},
    }
    api.get_wallet_balance.return_value = {"retCode": 0, "result": {"list": [{"coin": []}]}}
    return api


def test_verify_requires_separate_read_only_identity_and_usable_wallet():
    first = candidate()
    account = monitor.verify_candidate(first, [candidate(456, 0)])
    assert monitor.ACCOUNT_ID.fullmatch(account)
    assert monitor.verify_candidate(first, []) == account
    for flag in (0, None, True, "unknown"):
        with pytest.raises(monitor.EnrollmentError, match="read_only_required"):
            monitor.verify_candidate(candidate(123, flag), [])
    with pytest.raises(monitor.EnrollmentError, match="duplicate_account"):
        monitor.verify_candidate(first, [candidate()])
    with pytest.raises(monitor.EnrollmentError, match="verification_failed"):
        monitor.verify_candidate(candidate(None), [])
    first.get_wallet_balance.return_value = {"retCode": 0, "result": {"list": []}}
    with pytest.raises(monitor.EnrollmentError, match="verification_failed"):
        monitor.verify_candidate(first, [])


@pytest.mark.parametrize(
    ("which", "code", "label", "hint"),
    [
        ("new", 10010, "新密钥校验", "IP 白名单"),
        ("new", 10004, "新密钥校验", "签名"),
        ("existing", 10003, "已有账户核对", "密钥无效"),
        ("wallet", 10005, "新账户余额读取", "读取权限"),
    ],
)
def test_binding_failure_names_the_step_without_echoing_secrets(which, code, label, hint):
    current, old = candidate(), candidate(777)
    call = {
        "new": current.get_api_key_information,
        "existing": old.get_api_key_information,
        "wallet": current.get_wallet_balance,
    }[which]
    call.side_effect = InvalidRequestError("private-url", "private-text", code, "", {})
    with pytest.raises(monitor.EnrollmentError) as failure:
        monitor.verify_candidate(current, [old])
    notice = dialog.failure_notice(failure.value)
    assert label in notice and str(code) in notice and hint in notice
    assert "private" not in notice and "private" not in str(failure.value)
    if which == "new":
        old.get_api_key_information.assert_not_called()


def test_binding_failure_distinguishes_rejected_response_and_local_storage():
    api = candidate()
    api.get_api_key_information.return_value = {"retCode": 10002, "retMsg": "private"}
    with pytest.raises(monitor.EnrollmentError) as failure:
        monitor.verify_candidate(api, [])
    notice = dialog.failure_notice(failure.value)
    assert "10002" in notice and "private" not in notice
    for cause, label in (
        (OSError("private"), "Windows"),
        (sqlite3.OperationalError("private"), "本机账户登记"),
    ):
        with pytest.raises(monitor.EnrollmentError) as failure:
            with monitor.enrollment_step("本机凭据保存"):
                raise cause
        notice = dialog.failure_notice(failure.value)
        assert label in notice and "private" not in notice and "IP" not in notice


def test_binding_existing_credential_failure_does_not_blame_clock_or_new_key():
    with pytest.raises(monitor.EnrollmentError) as failure:
        with monitor.enrollment_step("已有账户连接"):
            raise GatewayConfigurationError("private") from ValueError("private")
    notice = dialog.failure_notice(failure.value)
    assert "已有账户" in notice and "校时" not in notice and "private" not in notice


def test_persistence_and_read_only_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "journal_path", str(tmp_path / "test.db"))
    store.ensure_live_store()
    account = monitor.verify_candidate(candidate(), [])
    store.register_beta_monitor(account)
    settings = Settings(
        _env_file=None,
        bybit_account_ids="original",
        live_account_allowlist=f"original,{account}",
        bybit_account_category_scopes="account_bybit_bottom_fishing=linear|spot",
    )
    settings.load_beta_monitors(store.beta_monitor_ids())
    assert settings.bybit_accounts == {"original", account}
    assert settings.allowed_live_accounts == {"original"}
    assert settings.bybit_credential_for_account(account) == (
        f"secret://windows-credential-manager/{account}"
    )
    assert settings.bybit_categories_for_account(account) == ("linear", "spot")
    assert account in settings.bybit_total_asset_accounts
    with pytest.raises(GatewayRequestRejectedError):
        BybitLiveAdapter(settings)._assert_write_account(account)
    with pytest.raises(ValueError):
        settings.load_beta_monitors(frozenset({"original"}))


def test_vault_does_not_overwrite_or_leave_partial_entry(monkeypatch):
    class Missing(Exception):
        winerror = 1168

    vault = {}

    def read(target, *_):
        if target not in vault:
            raise Missing()
        return {"CredentialBlob": vault[target]}

    def write(record, _):
        # pywin32 accepts Unicode on write and returns UTF-16 bytes on read.
        value = record["CredentialBlob"]
        if not isinstance(value, str):
            raise TypeError("CredWrite requires Unicode")
        vault[record["TargetName"]] = value.encode("utf-16-le")

    monkeypatch.setitem(sys.modules, "pywintypes", SimpleNamespace(error=Missing))
    monkeypatch.setitem(
        sys.modules,
        "win32cred",
        SimpleNamespace(
            CredWrite=write,
            CredRead=read,
            CredDelete=lambda target, *_: vault.pop(target),
            CRED_TYPE_GENERIC=1,
            CRED_PERSIST_LOCAL_MACHINE=2,
        ),
    )
    register = Mock(side_effect=RuntimeError)
    monkeypatch.setattr(store, "register_beta_monitor", register)
    account = monitor.verify_candidate(candidate(), [])
    with pytest.raises(RuntimeError):
        monitor.save_monitor(account, "fixture", "fixture")
    assert not vault
    register.side_effect = None
    monitor.save_monitor(account, "fixture-key", "fixture-secret")
    assert len(vault) == 2
    with pytest.raises(monitor.EnrollmentError, match="duplicate_account"):
        monitor.save_monitor(account, "other", "other")
    provider = WindowsCredentialManagerProvider(platform="win32")
    ref = parse_secret_reference(f"secret://windows-credential-manager/{account}")
    fields = ("API_KEY", "SECRET")
    assert provider.resolve(ref, fields, fields) == {
        "API_KEY": "fixture-key",
        "SECRET": "fixture-secret",
    }


def test_setup_is_local_only_and_cannot_be_started_by_browser(monkeypatch):
    app = FastAPI()
    settings = Settings(_env_file=None, live_write_enabled=False)
    app.include_router(
        create_gateway_router(
            settings=settings,
            gateway=SimpleNamespace(
                name="bybit_mt5",
            ),
        )
    )
    opener = Mock(return_value="bybit-beta-" + "1" * 32)
    monkeypatch.setattr(monitor, "open_dialog", opener)
    path = "/gateway/bybit-monitor"
    body = {"name": "测试"}
    with TestClient(app, client=("127.0.0.1", 1234)) as client:
        assert client.post(path, json=body, headers={"origin": "null"}).status_code == 403
        settings.live_write_enabled = True
        assert client.post(path, json=body).status_code == 403
        settings.live_write_enabled = False
        assert client.post(path, json=body).json() == {"accountId": opener.return_value}
    with TestClient(app, client=("192.0.2.10", 1234)) as client:
        assert client.post(path, json=body).status_code == 403
    opener.assert_called_once()
