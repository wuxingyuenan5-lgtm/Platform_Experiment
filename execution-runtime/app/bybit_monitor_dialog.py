"""Trusted Windows input for the Runtime. No secret crosses the browser boundary."""

from __future__ import annotations

import logging
import sqlite3
import sys

from app.bybit_connection import BybitConnections
from app.bybit_monitor import EnrollmentError, enrollment_step, save_monitor, verify_candidate
from app.config import get_settings
from app.gateway_errors import GatewayConfigurationError
from app.live_route_store import beta_monitor_ids

_BYBIT_ERRORS = {
    10000: "交易所响应超时，请稍后重试。",
    10002: "签名时间超出允许范围，请检查系统时间与网络延迟。",
    10003: "密钥无效或环境不符。此处连接 Bybit 正式站，请核对密钥来源。",
    10004: "签名不匹配。请核对 Key 和 Secret 是否来自同一条 HMAC 密钥。",
    10005: "接口权限不足，请检查此账户的读取权限。",
    10006: "请求过于频繁，请稍后重试。",
    10007: "账户认证失败，请检查密钥状态。",
    10009: "当前地区的服务访问受限，请联系 Bybit。",
    10010: "出口 IP 与该密钥的 IP 白名单不匹配。",
    10028: "该接口需要统一交易账户，请核对账户模式。",
    -2015: "密钥已过期，请检查有效期。",
    33004: "密钥已过期，请检查有效期。",
}


def failure_notice(error: EnrollmentError) -> str:
    """Show only fixed text and numeric codes, never SDK messages, URLs or key material."""
    stage = error.stage or "绑定"
    reason = {
        "unavailable": "请检查本机执行服务，并确认实盘写入已关闭。",
        "duplicate_account": "该账户已接入或已有同名凭据，不能重复绑定或覆盖密钥。",
        "read_only_required": "未确认只读权限。请使用 Bybit 只读密钥。",
    }.get(str(error))
    if reason:
        return reason
    if str(error) == "verification_failed" and not error.venue_code:
        if stage == "新账户余额读取":
            return "新账户余额读取失败。未取得统一钱包数据，请核对账户模式和读取权限。"
        return f"{stage}失败。Bybit 未返回可核对的账户身份，无法排除重复绑定。"
    cause = error.__cause__
    if isinstance(cause, GatewayConfigurationError):
        if str(cause).startswith("Bybit server-time"):
            if not cause.__cause__:
                return f"{stage}失败。系统与 Bybit 时间偏差过大，请检查系统时间。"
            stage = stage.removesuffix("连接") + "校时"
            cause = cause.__cause__
        elif isinstance(cause.__cause__, ImportError):
            cause = cause.__cause__
    if isinstance(cause, sqlite3.Error):
        return "本机账户登记失败。请检查本地数据库是否可用。"
    if isinstance(cause, ImportError):
        return f"{stage}失败。本机运行依赖缺失，请检查执行服务环境。"
    if stage == "本机凭据保存":
        win_code = getattr(cause, "winerror", None)
        suffix = f"（Windows {win_code}）" if type(win_code) is int else ""
        return f"{stage}失败{suffix}。请检查 Windows 凭据管理器。"
    code = error.venue_code or getattr(cause, "status_code", None)
    if type(code) is int and 100 <= code <= 599 and error.venue_code is None:
        return f"{stage}失败（HTTP {code}）。交易所接口未正常响应，请检查网络和服务状态。"
    if type(code) is int and 0 < abs(code) <= 9_999_999:
        hint = _BYBIT_ERRORS.get(code, "请按此错误码核对 Bybit 接口状态。")
        return f"{stage}失败（Bybit {code}）。{hint}"
    if isinstance(cause, OSError):
        return f"{stage}失败。未收到有效响应，请检查网络、代理或系统时间。"
    if stage == "新账户余额读取":
        return "新账户余额读取失败。请确认统一钱包可用并具备读取权限。"
    if stage == "已有账户连接":
        return "已有账户连接失败。请检查已接入账户的本机凭据或连接状态。"
    return f"{stage}失败，未取得可用的错误码。请保留这条提示以便排查。"


def enroll(key: str, secret: str) -> str:
    settings = get_settings()
    if settings.live_write_enabled or settings.gateway_name.strip().lower() not in {
        "bybit_mt5",
        "bybit_mt5_live",
        "cross_venue_market",
        "live",
    }:
        raise EnrollmentError("unavailable")
    connections = BybitConnections(settings)
    with enrollment_step("新账户连接"):
        candidate = connections.new_client({"API_KEY": key, "SECRET": secret})
    try:
        with enrollment_step("已有账户连接"):
            existing = [connections.client(a) for a in sorted(settings.bybit_accounts)]
        # These are dialog-only, one-attempt clients. Preserve 10002/10006 instead
        # of letting pybit turn the last retryable response into a generic 400.
        for client in [candidate, *existing]:
            client.retry_codes = set()
        account_id = verify_candidate(candidate, existing)
        with enrollment_step("本机账户登记"):
            ids = beta_monitor_ids()
        if account_id in ids:
            # An interrupted web response can be retried, never rotate an existing key.
            with enrollment_step("已有账户核对"):
                settings.load_beta_monitors(ids)
                stored = connections.client(account_id)
            if stored.api_key != key or stored.api_secret != secret:
                raise EnrollmentError("duplicate_account")
            return account_id
        if account_id in settings.mt5_accounts or account_id in settings.bybit_accounts:
            raise EnrollmentError("duplicate_account")
        with enrollment_step("本机凭据保存"):
            save_monitor(account_id, key, secret)
        return account_id
    finally:
        candidate.client.close()
        connections.close()


def main() -> int:
    import tkinter as tk
    from tkinter import ttk

    logging.disable(logging.CRITICAL)
    name = sys.stdin.buffer.read().decode("utf-8")
    root = tk.Tk()
    root.title("全球变量 · Bybit 只读账户绑定")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=22)
    frame.grid()
    ttk.Label(frame, text=f"贝塔  /  {name}", font=("Microsoft YaHei UI", 13, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w"
    )
    ttk.Label(frame, text="使用 Bybit 只读 API 密钥，仅保存到本机 Windows 凭据管理器。").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 18)
    )
    entries = []
    for row, caption in enumerate(("API Key", "API Secret"), start=2):
        ttk.Label(frame, text=caption).grid(row=row, column=0, sticky="w")
        entry = ttk.Entry(frame, width=42, show="●", exportselection=False)
        entry.grid(row=row, column=1, pady=6, sticky="ew")
        entries.append(entry)
    notice = tk.StringVar(value="仅支持 Bybit 正式站的只读 HMAC 密钥。别名只用于展示。")
    ttk.Label(frame, textvariable=notice, wraplength=435).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=12
    )
    result = []

    def submit() -> None:
        key, secret = (entry.get().strip() for entry in entries)
        if not key or not secret:
            notice.set("请填写两项只读凭据。")
            return
        submit_button.configure(state="disabled")
        notice.set("正在向 Bybit 校验只读权限和账户身份…")
        root.update_idletasks()
        try:
            result.append(enroll(key, secret))
        except EnrollmentError as exc:
            notice.set(failure_notice(exc))
        except Exception:
            notice.set("本机绑定程序执行异常，未确认绑定结果。请刷新账户列表后再试。")
        if result:
            root.destroy()
        else:
            submit_button.configure(state="normal")

    ttk.Button(frame, text="取消", command=root.destroy).grid(row=5, column=0, sticky="w")
    submit_button = ttk.Button(frame, text="校验并保存", command=submit)
    submit_button.grid(row=5, column=1, sticky="e")
    root.bind("<Escape>", lambda _: root.destroy())
    root.after(180_000, root.destroy)
    root.attributes("-topmost", True)
    root.after(800, lambda: root.attributes("-topmost", False))
    entries[0].focus_set()
    root.mainloop()
    if not result:
        return 2
    sys.stdout.buffer.write(result[0].encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
