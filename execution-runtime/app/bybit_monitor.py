"""Local-only Bybit enrollment. Only the opaque account ID leaves Runtime."""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.config import Settings
from app.live_route_store import beta_monitor_ids
from app.secret_resolver import WindowsCredentialManagerProvider

ACCOUNT_ID = re.compile(r"bybit-beta-[0-9a-f]{32}")
_dialog = Lock()


class EnrollmentError(Exception):
    """Only these fixed error codes may be returned to the web application."""

    stage: str = ""
    venue_code: int | None = None


@contextmanager
def enrollment_step(stage: str) -> Iterator[None]:
    """Keep the failed step inside the native dialog, never forward SDK exception text."""
    try:
        yield
    except EnrollmentError as exc:
        exc.stage = stage
        raise
    except Exception as exc:
        error = EnrollmentError("step_failed")
        error.stage = stage
        raise error from exc


def _result(response: dict[str, Any]) -> dict[str, Any]:
    code = response.get("retCode")
    result = response.get("result")
    if code != 0 or not isinstance(result, dict):
        error = EnrollmentError("verification_failed")
        if type(code) is int and code:
            error.venue_code = code
        raise error
    return result


def identity(client: Any, *, monitor: bool) -> str:
    result = _result(client.get_api_key_information())
    uid = str(result.get("userID", ""))
    if not re.fullmatch("[1-9][0-9]{0,19}", uid):
        raise EnrollmentError("verification_failed")
    if monitor and str(result.get("readOnly")) != "1":
        raise EnrollmentError("read_only_required")
    return "bybit-beta-" + uuid5(NAMESPACE_URL, f"bybit.com/user/{uid}").hex


def verify_candidate(candidate: Any, existing: list[Any]) -> str:
    with enrollment_step("新密钥校验"):
        account_id = identity(candidate, monitor=True)
    with enrollment_step("已有账户核对"):
        if any(identity(client, monitor=False) == account_id for client in existing):
            raise EnrollmentError("duplicate_account")
    with enrollment_step("新账户余额读取"):
        wallet = _result(candidate.get_wallet_balance(accountType="UNIFIED"))
        if not wallet.get("list"):
            raise EnrollmentError("verification_failed")
    return account_id


def save_monitor(account_id: str, key: str, secret: str) -> None:
    """The local operator confirms this action in the trusted Windows dialog."""
    import pywintypes  # type: ignore[import-not-found]
    import win32cred  # type: ignore[import-not-found]

    from app.live_route_store import register_beta_monitor

    if not ACCOUNT_ID.fullmatch(account_id):
        raise EnrollmentError("verification_failed")
    api_target = WindowsCredentialManagerProvider._target(account_id, "API_KEY")
    secret_target = WindowsCredentialManagerProvider._target(account_id, "SECRET")
    for target in (api_target, secret_target):
        try:
            win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC, 0)
        except pywintypes.error as exc:
            if exc.winerror != 1168:  # ERROR_NOT_FOUND
                raise
        else:
            raise EnrollmentError("duplicate_account")

    def write(target: str, value: str) -> None:
        win32cred.CredWrite(
            {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": target,
                "UserName": "VariableGlobal",
                # CredWrite converts Unicode to UTF-16. Only CredRead returns bytes.
                "CredentialBlob": value,
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
            },
            0,
        )

    write(api_target, key)
    try:
        write(secret_target, secret)
        try:
            register_beta_monitor(account_id)
        except Exception:
            win32cred.CredDelete(secret_target, win32cred.CRED_TYPE_GENERIC, 0)
            raise
    except Exception:
        win32cred.CredDelete(api_target, win32cred.CRED_TYPE_GENERIC, 0)
        raise


def open_dialog(settings: Settings, name: str) -> str:
    if sys.platform != "win32" or settings.live_write_enabled:
        raise EnrollmentError("unavailable")
    if not _dialog.acquire(blocking=False):
        raise EnrollmentError("busy")
    try:
        # Never put credentials in argv, environment, stdout, or Platform API.
        completed = subprocess.run(
            [sys.executable, "-m", "app.bybit_monitor_dialog"],
            cwd=Path(__file__).resolve().parents[1],
            input=name.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=240,
            check=False,
        )
        if completed.returncode == 2:
            raise EnrollmentError("cancelled")
        account_id = completed.stdout.decode("ascii", "replace").strip()
        if completed.returncode or not ACCOUNT_ID.fullmatch(account_id):
            raise EnrollmentError("unavailable")
        ids = beta_monitor_ids()
        if account_id not in ids:
            raise EnrollmentError("verification_failed")
        settings.load_beta_monitors(ids)
        return account_id
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EnrollmentError("unavailable") from exc
    finally:
        _dialog.release()
