from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import HttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLATFORM_API_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VG_",
        env_file=str(PLATFORM_API_ROOT / ".env"),
        extra="ignore",
    )

    app_name: str = "Platform API"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_path: str = "./data/platform.db"
    runtime_base_url: str = "http://127.0.0.1:8100"
    # Live venue capability reads may legitimately include a retry against the
    # venue clock. Keep the platform-side deadline long enough that the read
    # gate can fail closed on a real response rather than a local timeout.
    runtime_timeout_seconds: float = 20.0
    cors_origins: str = "http://127.0.0.1:4373,http://localhost:4373"
    live_trading_enabled: bool = False
    default_trading_environment: str = "simulation"

    # The market-exit monitor is a separate capability gate. It remains off unless
    # operations explicitly enables it on a controlled host; Live Write gates still apply.
    cross_spread_exit_monitor_enabled: bool = False
    cross_spread_exit_monitor_interval_seconds: float = 1.0
    # Persist a low-frequency read-only market series independently of page visits.
    # The snapshot contains executable spread, funding rate and inventory-fee inputs.
    cross_spread_market_snapshot_interval_seconds: float = 60.0
    cross_spread_preferred_account_environment: str = "simulation"

    # Funding carry openings are admitted on economics, not only on capability.
    # `enforce` refuses an opening whose basis points against the position;
    # `warn` records the same verdict but lets a deliberate evidence run through.
    funding_entry_guard_enforcement: str = "enforce"
    # Floor for the entry basis rate, defined as (perpetual mid - spot mid) / spot mid.
    # Empty means "only require the direction to be positive".
    funding_entry_min_basis_rate: str | None = None

    # A-share research is refreshed out-of-band and persisted before the page reads it.
    # Disable only for isolated tests or an explicitly paused local environment.
    strategy_research_enabled: bool = False
    # Research ingestion is an optional worker workload. It must be explicitly
    # enabled by its dedicated launcher and never starts inside the trading API
    # merely because a stale environment file contains the legacy flag.
    strategy_research_worker_enabled: bool = False
    strategy_research_projection_enabled: bool = False
    strategy_research_database_path: str | None = None
    strategy_research_path: str = "./data/strategy-research"
    strategy_research_min_free_bytes: int = 1_000_000_000
    research_refresh_enabled: bool = True
    research_refresh_interval_seconds: float = 900.0
    choice_csd_enabled: bool = False
    choice_sdk_root: str = str(Path.home() / ".choice" / "EMQuantAPI_Python" / "python3")
    choice_csd_timeout_seconds: float = 75.0

    # Synthetic FOK pricing reserves a fixed MT5 price amount before deriving the
    # Bybit limit. Zero is the safe default until the controlled host sets evidence-based
    # broker slippage. The value must remain non-negative.
    cross_spread_limit_hedge_reserve_price: Decimal = Decimal("0")

    # Deprecated configuration inputs; retained for old operator files only.
    # Normal trading ignores these acceptance caps, including positive values.
    cross_spread_acceptance_max_quantity_oz: Decimal = Decimal("0")
    cross_spread_acceptance_max_active_plans: int = 0
    cross_spread_definitive_failure_rollback_enabled: bool = True
    cross_spread_position_verification_required: bool = True
    bybit_mt5_funding_url: str = "https://www.bybit.com/user/assets/home/account-mt5"

    # Development fallback cannot authorize actual live writes. Browser sessions
    # and hashed API keys follow their separate role scopes; raw tokens never
    # belong in settings, source control, logs, database rows, or API responses.
    auth_mode: str = "development"
    auth_credentials_json: str = "[]"
    development_user_id: str = "development-user"
    development_roles: str = "admin"
    # Optional second gate for the browser-configured financial AI adapter. Store
    # only a SHA-256 digest; the raw gateway key must never enter settings or logs.
    financial_ai_access_key_sha256: str = ""
    # Defaults for the browser-configured connection persisted under platform-api/data.
    financial_ai_provider: str = "deepseek"
    financial_ai_base_url: HttpUrl = "https://api.deepseek.com"
    financial_ai_model: str = "deepseek-v4-flash"
    # This is a narrow local founder-acceptance bridge for the single configured
    # development identity.  It remains off by default and never applies to a
    # live environment or API-key authentication.
    founder_demo_live_acceptance_enabled: bool = False

    # Browser users use opaque, server-side sessions. These are security defaults,
    # not user-editable business settings. Production cookies are configured by the
    # response writer and must remain Secure, HttpOnly, SameSite=Lax and host-only.
    browser_sessions_enabled: bool = True
    session_cookie_name: str = "vg_session"
    session_absolute_ttl_minutes: int = 720
    session_idle_ttl_minutes: int = 30
    session_recent_reauth_minutes: int = 10
    session_last_seen_write_minutes: int = 5
    session_max_active_per_user: int = 5
    password_reset_ticket_ttl_minutes: int = 30
    login_failure_limit: int = 5
    login_lock_minutes: int = 15

    # Public endpoint limits are a bounded application safeguard. The production
    # reverse proxy must enforce equivalent or stricter distributed limits.
    public_auth_rate_window_seconds: int = 60
    public_login_rate_limit: int = 20
    public_registration_rate_limit: int = 5
    public_password_reset_rate_limit: int = 10
    public_rate_limit_max_keys: int = 10_000

    # User avatars are application data outside the repository. Uploaded bytes are
    # decoded, bounded and re-encoded before an opaque key is stored in the database.
    avatar_data_directory: str = "./data/avatars"
    avatar_max_bytes: int = 2 * 1024 * 1024
    avatar_max_pixels: int = 20_000_000
    avatar_output_size: int = 512

    # Member holdings are a customer-reporting read model, not formal accounting.
    # A missing available NAV remains unavailable; an older NAV is explicitly stale.
    fund_nav_stale_after_hours: int = 36

    # Platform LiveTradingSession is a separate authorization boundary from the
    # Runtime live-write gate. The absolute notional limits are legacy-compat:
    # zero means "no cap" (non-blocking); a positive value re-enables the legacy
    # absolute approval cap. Public schema fields are unchanged.
    require_live_trading_session: bool = True
    live_session_absolute_max_order_notional: Decimal = Decimal("0")
    live_session_absolute_max_daily_notional: Decimal = Decimal("0")

    # Production operations use local, explicit filesystem roots. The backup and
    # restore roots must never point at the active Platform or Runtime data paths.
    runtime_journal_path: str = "../execution-runtime/data/runtime_journal.db"
    operations_backup_root: str = "./data/backups"
    operations_restore_root: str = "./data/restore-drills"
    operations_alert_default_owner: str = "operations"
    operations_eod_overdue_grace_minutes: int = 0

    @field_validator(
        "database_path",
        "avatar_data_directory",
        "runtime_journal_path",
        "operations_backup_root",
        "operations_restore_root",
        mode="before",
    )
    @classmethod
    def resolve_local_paths_from_platform_api_root(cls, value: str) -> str:
        path = Path(str(value)).expanduser()
        if path.is_absolute():
            return str(path)
        return str((PLATFORM_API_ROOT / path).resolve())

    @property
    def allowed_cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def development_role_list(self) -> list[str]:
        return [role.strip() for role in self.development_roles.split(",") if role.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
