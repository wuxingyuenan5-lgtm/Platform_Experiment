import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict

MT5_BRIDGE_FILENAME = "variable_global_mt5_bridge.json"


def default_mt5_bridge_file_path() -> str:
    """Return a portable bridge path without binding the repository to one workstation."""

    appdata = os.environ.get("APPDATA")
    if appdata:
        return str(
            Path(appdata)
            / "MetaQuotes"
            / "Terminal"
            / "Common"
            / "Files"
            / MT5_BRIDGE_FILENAME
        )
    return str(Path("data") / MT5_BRIDGE_FILENAME)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VG_RUNTIME_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "Platform Execution Runtime"
    environment: str = "development"
    journal_path: str = "./data/runtime_journal.db"
    gateway_name: str = "fake"
    credential_refs: str = (
        "secret://environment/bybit-live-001,"
        "secret://environment/mt5-live-001"
    )
    fake_balance_seeds: str = (
        "account_crypto_test:USDT:500,"
        "account_mt5_demo:USD:500"
    )

    research_capture_enabled: bool = False
    research_spool_path: str = "./data/market-spool"
    research_spool_max_bytes: int = Field(default=2_000_000_000, ge=1_000_000)
    research_min_free_bytes: int = Field(default=1_000_000_000, ge=0)
    research_mt5_poll_seconds: float = Field(default=0.2, ge=0.1, le=5)
    research_bybit_account_id: str = ""
    research_funding_history_days: int = Field(default=30, ge=1, le=365)
    # The shared one-minute archive is the source for board-level resampling.
    # Keep one year available so consumers can request a long default window
    # without maintaining a second raw-price store.
    research_price_history_days: int = Field(default=365, ge=1, le=730)

    live_write_enabled: bool = False
    live_account_allowlist: str = ""

    bybit_credential_ref: str = "secret://environment/bybit-live-001"
    bybit_account_ids: str = ""
    # Optional accountId=secret-reference mapping.  When omitted an account
    # keeps the legacy default reference, which makes the migration backward
    # compatible while allowing isolated Bybit subaccounts.
    bybit_account_credential_refs: str = ""
    bybit_account_category_scopes: str = ""
    # Accounts whose strategy-management balance is the Bybit all-account USD
    # asset overview. Other Bybit accounts retain the trading-account risk
    # balance used for venue execution and cross-venue leg accounting.
    bybit_total_asset_account_ids: str = ""
    bybit_read_only_account_ids: str = ""
    _beta_monitors: frozenset[str] = PrivateAttr(default_factory=frozenset)
    bybit_instrument_map: str = ""
    bybit_category: str = "linear"
    bybit_settle_coin: str = "USDT"
    bybit_contract_symbol: str = "XAUTUSDT"
    bybit_demo_mode: bool = False
    bybit_recv_window: int = 20000
    bybit_timestamp_offset_ms: int = 0
    bybit_check_timeout_seconds: float = 8.0
    bybit_fill_confirmation_timeout_seconds: float = 5.0
    bybit_fill_confirmation_poll_seconds: float = 0.1
    bybit_postonly_chase_ttl_seconds: float = 15.0
    bybit_postonly_chase_event_timeout_seconds: float = 1.0
    bybit_postonly_chase_min_amend_ticks: int = 1
    bybit_postonly_chase_max_mutations: int = 5
    bybit_postonly_chase_cooldown_seconds: float = 1.0
    bybit_postonly_chase_rest_reconcile_seconds: float = 3.0

    # Bybit TradFi MT5 contracts follow a broker/server session calendar.  The
    # Python MT5 integration exposes the current symbol mode but not the
    # weekly session windows, so the calendar is an explicit, operator-managed
    # Runtime input.  Times are in the configured MT5 server timezone.
    cross_spread_mt5_trading_schedule: str = (
        "mon=00:00-23:00;tue=00:00-23:00;wed=00:00-23:00;"
        "thu=00:00-23:00;fri=00:00-23:00"
    )
    # Bybit publishes a UTC+2/UTC+3 server clock whose DST dates are the
    # second Sunday of March and first Sunday of November.  ``Bybit/MT5`` is
    # resolved by Runtime using those rules; it is not the Europe/Athens zone.
    cross_spread_mt5_schedule_timezone: str = "Bybit/MT5"
    # Date-specific broker holiday/maintenance overrides replace the weekly
    # window for that server date. Format: ``YYYY-MM-DD=closed`` or
    # ``YYYY-MM-DD=00:00-21:30|22:30-24:00``. Keep this list aligned with the
    # current Bybit MT5 holiday/maintenance notice.
    cross_spread_mt5_session_overrides: str = ""
    # The pre/post session guard is deliberately configurable.  It applies to
    # automatic Cross TP/SL only; manual open/close remains available while a
    # session boundary is inside this window.
    cross_spread_auto_exit_guard_minutes: int = Field(default=15, ge=0, le=720)
    # Explicit logical UTA -> MT5/TradFi mapping. Display names or shared
    # credentials must never be used to infer custody identity.
    tradfi_transfer_account_pairs: str = ""

    mt5_credential_ref: str = "secret://environment/mt5-live-001"
    mt5_account_ids: str = ""
    mt5_account_credential_refs: str = ""
    mt5_account_terminal_paths: str = ""
    # Optional per-account isolation mode.  This is needed when a terminal is
    # also open interactively: portable=True keeps the Runtime worker on its
    # own terminal data/IPC session instead of attaching to the desktop copy.
    mt5_account_portable_modes: str = ""
    mt5_primary_account_id: str = ""
    mt5_instrument_map: str = ""
    # Logical gold symbol used as the resolution base. The concrete broker name
    # (XAUUSD / XAUUSD.s / XAUUSD+ ...) is auto-resolved against the terminal;
    # set MT5_INSTRUMENT_MAP for an explicit override.
    mt5_symbol: str = "XAUUSD"
    mt5_terminal_path: str | None = None
    mt5_terminal_portable: bool = False
    mt5_bridge_file_path: str = Field(default_factory=default_mt5_bridge_file_path)
    mt5_check_timeout_seconds: float = 5.0
    mt5_magic_number: int = 5604001
    mt5_deviation_points: int = 20
    mt5_history_lookback_days: int = 7

    @property
    def configured_credential_refs(self) -> list[str]:
        return self._csv(self.credential_refs)

    @property
    def allowed_live_accounts(self) -> set[str]:
        return set(self._csv(self.live_account_allowlist)) - self._beta_monitors

    def load_beta_monitors(self, ids: frozenset[str]) -> None:
        configured = set(self._csv(self.bybit_account_ids)) | self.mt5_accounts
        if ids.intersection(configured):
            raise ValueError("Beta monitor conflicts with a configured venue account")
        self._beta_monitors = ids

    @property
    def bybit_accounts(self) -> set[str]:
        return set(self._csv(self.bybit_account_ids)) | self._beta_monitors

    @property
    def bybit_account_credentials(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in self._csv(self.bybit_account_credential_refs):
            if "=" not in item:
                continue
            account_id, credential_ref = item.split("=", 1)
            if account_id.strip() and credential_ref.strip():
                mapping[account_id.strip()] = credential_ref.strip()
        return mapping

    @property
    def bybit_read_only_accounts(self) -> set[str]:
        return set(self._csv(self.bybit_read_only_account_ids)) | self._beta_monitors

    @property
    def bybit_total_asset_accounts(self) -> set[str]:
        return set(self._csv(self.bybit_total_asset_account_ids)) | self._beta_monitors

    def bybit_credential_for_account(self, account_id: str) -> str:
        if account_id in self._beta_monitors:
            return f"secret://windows-credential-manager/{account_id}"
        return self.bybit_account_credentials.get(account_id, self.bybit_credential_ref)

    @property
    def tradfi_transfer_pairs(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in self._csv(self.tradfi_transfer_account_pairs):
            if "=" not in item:
                continue
            bybit_account_id, mt5_account_id = item.split("=", 1)
            if bybit_account_id.strip() and mt5_account_id.strip():
                mapping[bybit_account_id.strip()] = mt5_account_id.strip()
        return mapping

    @property
    def bybit_account_category_sets(self) -> dict[str, tuple[str, ...]]:
        mapping: dict[str, tuple[str, ...]] = {}
        for item in self._csv(self.bybit_account_category_scopes):
            if "=" not in item:
                continue
            account_id, categories = item.split("=", 1)
            normalized = tuple(
                category.strip().lower()
                for category in categories.split("|")
                if category.strip()
            )
            if account_id.strip() and normalized:
                mapping[account_id.strip()] = normalized
        return mapping

    def bybit_categories_for_account(self, account_id: str) -> tuple[str, ...]:
        if account_id in self._beta_monitors:
            account_id = "account_bybit_bottom_fishing"
        return self.bybit_account_category_sets.get(
            account_id,
            (self.bybit_category.lower(),),
        )

    @property
    def mt5_accounts(self) -> set[str]:
        return set(self._csv(self.mt5_account_ids))

    @property
    def mt5_account_credentials(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in self._csv(self.mt5_account_credential_refs):
            if "=" not in item:
                continue
            account_id, credential_ref = item.split("=", 1)
            if account_id.strip() and credential_ref.strip():
                mapping[account_id.strip()] = credential_ref.strip()
        return mapping

    def mt5_credential_for_account(self, account_id: str) -> str:
        return self.mt5_account_credentials.get(account_id, self.mt5_credential_ref)

    @property
    def mt5_account_terminals(self) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in self._csv(self.mt5_account_terminal_paths):
            if "=" not in item:
                continue
            account_id, terminal_path = item.split("=", 1)
            if account_id.strip() and terminal_path.strip():
                mapping[account_id.strip()] = terminal_path.strip()
        return mapping

    def mt5_terminal_for_account(self, account_id: str) -> str | None:
        return self.mt5_account_terminals.get(account_id)

    @property
    def mt5_account_portable_settings(self) -> dict[str, bool]:
        mapping: dict[str, bool] = {}
        for item in self._csv(self.mt5_account_portable_modes):
            if "=" not in item:
                continue
            account_id, value = item.split("=", 1)
            normalized = value.strip().lower()
            if account_id.strip() and normalized in {"true", "false"}:
                mapping[account_id.strip()] = normalized == "true"
        return mapping

    def mt5_terminal_portable_for_account(self, account_id: str) -> bool:
        return self.mt5_account_portable_settings.get(
            account_id,
            self.mt5_terminal_portable,
        )

    @property
    def bybit_instruments(self) -> dict[str, str]:
        return self._mapping(self.bybit_instrument_map)

    @property
    def mt5_instruments(self) -> dict[str, str]:
        return self._mapping(self.mt5_instrument_map)

    @property
    def fake_balance_seed_overrides(self) -> dict[tuple[str, str], Decimal]:
        overrides: dict[tuple[str, str], Decimal] = {}
        for item in self._csv(self.fake_balance_seeds):
            account_id, currency, amount = self._triple(item)
            if not account_id or not currency or amount is None:
                continue
            overrides[(account_id, currency.upper())] = amount
        return overrides

    @staticmethod
    def _csv(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @staticmethod
    def _mapping(value: str) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for item in Settings._csv(value):
            if "=" not in item:
                continue
            symbol, instrument_id = item.split("=", 1)
            symbol = symbol.strip().upper()
            instrument_id = instrument_id.strip()
            if symbol and instrument_id:
                mapping[symbol] = instrument_id
        return mapping

    @staticmethod
    def _triple(value: str) -> tuple[str, str, Decimal | None]:
        parts = [part.strip() for part in value.split(":", 2)]
        if len(parts) != 3:
            return "", "", None
        try:
            amount = Decimal(parts[2])
        except Exception:
            return "", "", None
        return parts[0], parts[1], amount


@lru_cache
def get_settings() -> Settings:
    return Settings()
