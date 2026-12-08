import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.config import Settings, get_settings
from app.gateway_errors import GatewayConfigurationError, GatewayResultUnknownError
from app.journal import initialize_journal
from app.models import SubmitOrderCommand
from app.mt5_live_adapter import Mt5LiveAdapter
from app.mt5_position_closing_adapter import Mt5PositionClosingAdapter
from app.mt5_symbol_resolver import clear_mt5_symbol_cache
from app.strict_live_acceptance_adapters import StrictMt5AcceptanceAdapter


class FakeMt5:
    TRADE_ACTION_DEAL = 1
    TRADE_ACTION_PENDING = 5
    TRADE_ACTION_REMOVE = 8
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TYPE_BUY_LIMIT = 2
    ORDER_TYPE_SELL_LIMIT = 3
    ORDER_TYPE_BUY_STOP = 4
    ORDER_TIME_GTC = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    TRADE_RETCODE_PLACED = 10008
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010
    ORDER_STATE_STARTED = 0
    ORDER_STATE_PLACED = 1
    ORDER_STATE_CANCELED = 2
    ORDER_STATE_PARTIAL = 3
    ORDER_STATE_FILLED = 4
    ORDER_STATE_REJECTED = 5
    ORDER_STATE_EXPIRED = 6
    ORDER_STATE_REQUEST_ADD = 7
    DEAL_TYPE_BUY = 0
    DEAL_TYPE_SELL = 1
    POSITION_TYPE_BUY = 0
    POSITION_TYPE_SELL = 1

    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []

    def last_error(self):
        return (0, "ok")

    def symbol_info(self, symbol):
        return SimpleNamespace(currency_profit="USD", currency_base="XAU", trade_contract_size=100)

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(ask=2000.0, bid=1999.5)

    def order_check(self, request):
        return SimpleNamespace(retcode=0, comment="Done")

    def order_calc_margin(self, order_type, symbol, volume, price):
        assert order_type in {self.ORDER_TYPE_BUY, self.ORDER_TYPE_SELL}
        assert symbol == "XAUUSD+"
        return volume * price / 20

    def order_send(self, request):
        self.requests.append(request)
        if request["action"] == self.TRADE_ACTION_REMOVE:
            return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE, comment="Canceled")
        return SimpleNamespace(
            retcode=self.TRADE_RETCODE_DONE,
            comment="Done",
            order=123,
            deal=456,
            volume=1.0,
            price=2000.0,
        )

    def orders_get(self, **kwargs):
        return (
            SimpleNamespace(
                ticket=123,
                state=self.ORDER_STATE_PLACED,
                type=self.ORDER_TYPE_BUY,
                volume_initial=1.0,
                volume_current=1.0,
                price_open=2000.0,
                time_setup=1784800000,
                time_done=0,
            ),
        )

    def history_orders_get(self, **kwargs):
        return ()

    def history_deals_get(self, *args, **kwargs):
        return (
            SimpleNamespace(
                ticket=456,
                order=123,
                position_id=789,
                type=self.DEAL_TYPE_BUY,
                symbol="XAUUSD+",
                volume=1.0,
                price=2000.0,
                commission=-1.0,
                fee=0.0,
                swap=-2.0,
                time=1784800001,
                time_msc=1784800001000,
                _asdict=lambda: {
                    "ticket": 456,
                    "order": 123,
                    "symbol": "XAUUSD+",
                    "swap": -2.0,
                    "commission": -1.0,
                },
            ),
        )

    def positions_get(self):
        return (
            SimpleNamespace(
                ticket=789,
                type=self.POSITION_TYPE_BUY,
                symbol="XAUUSD+",
                volume=1.0,
                price_open=2000.0,
                time_update=1784800002,
                time_update_msc=1784800002000,
            ),
        )

    def account_info(self):
        return SimpleNamespace(
            login=123456,
            server="Broker-Live",
            currency="USD",
            equity=100000.0,
            margin_free=90000.0,
        )

    def terminal_info(self):
        return SimpleNamespace(connected=True)


class FakeRuntimeMt5(FakeMt5):
    def __init__(self) -> None:
        super().__init__()
        self.initialize_calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
        self.login_calls: list[dict[str, object]] = []

    def initialize(self, *args, **kwargs):
        self.initialize_calls.append((args, kwargs))
        return True

    def login(self, login, **kwargs):
        self.login_calls.append({"login": login, **kwargs})
        return True


class FakeMt5CloseHistory(FakeMt5):
    def __init__(self) -> None:
        super().__init__()
        self.closed = False

    def positions_get(self, **kwargs):
        if self.closed:
            return ()
        return super().positions_get()

    def order_send(self, request):
        self.requests.append(request)
        self.closed = True
        return SimpleNamespace(
            retcode=self.TRADE_RETCODE_DONE,
            comment="Done",
            order=124,
            deal=457,
            volume=0.0,
            price=0.0,
        )

    def history_deals_get(self, *args, **kwargs):
        if kwargs.get("position") != 789:
            return ()
        return (
            SimpleNamespace(
                ticket=457,
                order=124,
                position_id=789,
                type=self.DEAL_TYPE_SELL,
                symbol="XAUUSD+",
                volume=1.0,
                price=1998.0,
                commission=-1.0,
                fee=0.0,
                swap=0.0,
                time=1784800003,
                time_msc=1784800003000,
            ),
        )

def runtime_settings(write_enabled: bool = True) -> Settings:
    return Settings(
        environment="live",
        live_write_enabled=write_enabled,
        live_account_allowlist="account-mt5",
        live_strategy_allowlist="strategy-live",
        live_symbol_allowlist="XAUUSD+",
        live_max_order_notional="5000",
        live_max_daily_notional="10000",
        mt5_account_ids="account-mt5",
        mt5_instrument_map="XAUUSD+=instrument-xauusd",
        mt5_credential_ref="secret://environment/mt5-live-001",
        mt5_magic_number=5604001,
        mt5_check_timeout_seconds=8,
    )


def order_command() -> SubmitOrderCommand:
    return SubmitOrderCommand(
        command_id="command-mt5-1",
        platform_order_id="platform-order-mt5-1",
        strategy_instance_id="strategy-live",
        account_id="account-mt5",
        instrument_id="instrument-xauusd",
        symbol="XAUUSD+",
        side="buy",
        order_type="market",
        quantity="1",
    )


def configure_mt5_secret(monkeypatch) -> None:
    monkeypatch.setenv("VG_SECRET_MT5_LIVE_001_LOGIN", "123456")
    monkeypatch.setenv("VG_SECRET_MT5_LIVE_001_PASSWORD", "not-exposed")
    monkeypatch.setenv("VG_SECRET_MT5_LIVE_001_SERVER", "Broker-Live")


def test_mt5_live_adapter_is_readable_but_write_gated(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-readonly.db")
    initialize_journal()
    adapter = Mt5LiveAdapter(runtime_settings(write_enabled=False), FakeMt5())
    assert adapter.list_positions("account-mt5")[0].net_quantity == Decimal("1.0")
    assert adapter.list_balances("account-mt5")[0].equity == Decimal("100000.0")
    with pytest.raises(GatewayConfigurationError, match="live write gate is disabled"):
        adapter.submit_order(order_command())


def test_strict_mt5_adapter_exposes_market_quote_for_platform_reservation(
    tmp_path, monkeypatch
) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-quote.db")
    initialize_journal()
    adapter = StrictMt5AcceptanceAdapter(
        runtime_settings(write_enabled=False),
        FakeMt5(),
    )

    quote = adapter.get_market_quote(
        account_id="account-mt5",
        symbol="XAUUSD+",
    )

    assert quote.symbol == "XAUUSD+"
    assert quote.instrument_type == "mt5_contract"
    assert quote.category == "mt5"
    assert quote.bid == Decimal("1999.5")
    assert quote.ask == Decimal("2000.0")
    assert quote.mid == Decimal("1999.75")
    assert quote.currency == "USD"


@pytest.mark.parametrize("terminal", [None, SimpleNamespace(connected=False)])
def test_mt5_quote_rejects_cached_tick_during_terminal_disconnect(monkeypatch, terminal):
    configure_mt5_secret(monkeypatch)
    fake = FakeMt5()
    monkeypatch.setattr(fake, "terminal_info", lambda: terminal)
    adapter = StrictMt5AcceptanceAdapter(runtime_settings(write_enabled=False), fake)
    with pytest.raises(GatewayResultUnknownError, match="not connected"):
        adapter.get_market_quote(account_id="account-mt5", symbol="XAUUSD+")
    monkeypatch.setattr(fake, "terminal_info", lambda: SimpleNamespace(connected=True))
    quote = adapter.get_market_quote(account_id="account-mt5", symbol="XAUUSD+")
    assert quote.bid == Decimal("1999.5")
    assert fake.requests == []


@pytest.mark.parametrize("adapter_type", [Mt5LiveAdapter, StrictMt5AcceptanceAdapter])
def test_position_snapshot_time_is_read_time_and_preserves_old_open_time(
    tmp_path, monkeypatch, adapter_type
) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-position-time.db")
    initialize_journal()
    fake = FakeMt5()
    original = fake.positions_get()[0]
    original.time_msc = 1784800000000
    original.profit = 22.81
    monkeypatch.setattr(fake, "positions_get", lambda: (original,))
    adapter = adapter_type(runtime_settings(write_enabled=False), fake)

    before = datetime.now(UTC)
    position = adapter.list_positions("account-mt5")[0]
    after = datetime.now(UTC)

    assert before <= position.as_of <= after
    assert position.open_time == datetime.fromtimestamp(1784800000, UTC)
    assert position.as_of > datetime.fromtimestamp(original.time_update, UTC)
    assert position.external_position_id == "789"
    if adapter_type is StrictMt5AcceptanceAdapter:
        assert position.unrealized_pnl == Decimal("22.81")
    assert fake.requests == []


def test_strict_mt5_adapter_uses_terminal_margin_calculation(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-margin.db")
    initialize_journal()
    adapter = StrictMt5AcceptanceAdapter(
        runtime_settings(write_enabled=False),
        FakeMt5(),
    )

    estimate = adapter.estimate_order_margin(
        account_id="account-mt5",
        symbol="XAUUSD+",
        side="buy",
        quantity=Decimal("0.01"),
        reference_price=Decimal("2000"),
    )

    assert estimate.estimated_initial_margin == Decimal("1.0")
    assert estimate.currency == "USD"


def test_mt5_reduce_only_recovers_terminal_fill_from_position_deals(
    tmp_path, monkeypatch
) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-close-fill.db")
    initialize_journal()
    adapter = Mt5PositionClosingAdapter(
        runtime_settings(write_enabled=True),
        FakeMt5CloseHistory(),
    )
    command = order_command().model_copy(
        update={"side": "sell", "reduce_only": True, "position_id": "789"}
    )

    events = adapter.submit_order(command)

    assert [event.event_type for event in events] == [
        "order_acknowledged",
        "order_filled",
    ]
    assert events[-1].fill_quantity == Decimal("1.0")
    assert events[-1].fill_price == Decimal("1998.0")


def test_mt5_source_epoch_is_stable_before_and_after_observation_clock(monkeypatch) -> None:
    before = datetime.now(UTC)
    server_local_epoch = (before + timedelta(hours=3)).timestamp()
    expected = datetime.fromtimestamp(server_local_epoch, UTC)
    assert Mt5LiveAdapter._normalized_mt5_time(server_local_epoch) == expected
    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return before + timedelta(hours=4)
    monkeypatch.setattr("app.mt5_live_adapter.datetime", Later)
    assert Mt5LiveAdapter._normalized_mt5_time(server_local_epoch) == expected


def test_mt5_history_window_includes_broker_clocks_ahead_of_utc(
    tmp_path, monkeypatch
) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-history-window.db")
    initialize_journal()
    adapter = Mt5LiveAdapter(runtime_settings(write_enabled=False), FakeMt5())
    before = datetime.now(UTC)

    start, end = adapter._history_window()

    assert start <= before - timedelta(days=adapter.settings.mt5_history_lookback_days)
    assert end >= before + timedelta(hours=23)


def test_mt5_live_adapter_sets_terminal_timeouts(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-timeout.db")
    initialize_journal()
    fake_mt5 = FakeRuntimeMt5()
    account_info = fake_mt5.account_info
    monkeypatch.setattr(
        fake_mt5, "account_info", lambda: account_info() if fake_mt5.login_calls else None
    )
    monkeypatch.setattr("app.mt5_connection.maintain_background_terminal", lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)
    monkeypatch.setattr("app.mt5_live_adapter.platform.system", lambda: "Windows")

    adapter = Mt5LiveAdapter(runtime_settings(write_enabled=False))
    balance = adapter.list_balances("account-mt5")[0]

    assert balance.equity == Decimal("100000.0")
    assert fake_mt5.initialize_calls[0][1]["timeout"] == 8000
    assert fake_mt5.login_calls[0]["timeout"] == 8000


def test_mt5_restart_reuses_authenticated_terminal_and_rejects_identity_drift(
    monkeypatch,
) -> None:
    configure_mt5_secret(monkeypatch)
    fake_mt5 = FakeRuntimeMt5()
    monkeypatch.setattr("app.mt5_connection.maintain_background_terminal", lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)
    monkeypatch.setattr("app.mt5_live_adapter.platform.system", lambda: "Windows")

    for _ in range(2):
        adapter = Mt5LiveAdapter(runtime_settings(write_enabled=False))
        assert adapter._connect() is fake_mt5
        assert adapter._connect() is fake_mt5
    assert fake_mt5.login_calls == []

    monkeypatch.setattr(
        fake_mt5, "account_info", lambda: SimpleNamespace(login=654321, server="Broker-Live")
    )
    with pytest.raises(GatewayConfigurationError, match="identity does not match"):
        adapter._connect()
    assert fake_mt5.login_calls == []


def test_mt5_live_adapter_passes_terminal_path_positionally(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-path.db")
    initialize_journal()
    fake_mt5 = FakeRuntimeMt5()
    monkeypatch.setattr("app.mt5_connection.maintain_background_terminal", lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)
    monkeypatch.setattr("app.mt5_live_adapter.platform.system", lambda: "Windows")
    settings = runtime_settings(write_enabled=False)
    settings.mt5_terminal_path = "C:/MT5/terminal64.exe"

    Mt5LiveAdapter(settings).list_balances("account-mt5")

    args, kwargs = fake_mt5.initialize_calls[0]
    assert args == ("C:/MT5/terminal64.exe",)
    assert kwargs["timeout"] == 8000


def test_mt5_initialize_carries_credentials(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-init-credentials.db")
    initialize_journal()
    fake_mt5 = FakeRuntimeMt5()
    monkeypatch.setattr("app.mt5_connection.maintain_background_terminal", lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)
    monkeypatch.setattr("app.mt5_live_adapter.platform.system", lambda: "Windows")
    settings = runtime_settings(write_enabled=False)
    settings.mt5_terminal_path = "C:/MT5/terminal64.exe"

    Mt5LiveAdapter(settings).list_balances("account-mt5")

    # Build 6286 only answers the IPC handshake when initialize carries the
    # account, so the credentials travel with the very first SDK call.
    _args, kwargs = fake_mt5.initialize_calls[0]
    assert kwargs["login"] == 123456
    assert kwargs["password"] == "not-exposed"
    assert kwargs["server"] == "Broker-Live"


def test_mt5_live_adapter_rejects_wrong_runtime_server(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-identity.db")
    initialize_journal()
    fake_mt5 = FakeRuntimeMt5()
    original_account_info = fake_mt5.account_info

    def wrong_server_info():
        info = original_account_info()
        return SimpleNamespace(**{**vars(info), "server": "Wrong-Broker"})

    monkeypatch.setattr(fake_mt5, "account_info", wrong_server_info)
    monkeypatch.setattr("app.mt5_connection.maintain_background_terminal", lambda *a, **kw: None)
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake_mt5)
    monkeypatch.setattr("app.mt5_live_adapter.platform.system", lambda: "Windows")

    with pytest.raises(GatewayConfigurationError, match="identity does not match"):
        Mt5LiveAdapter(runtime_settings(write_enabled=False)).list_balances("account-mt5")


def test_mt5_live_adapter_maps_orders_deals_and_swap(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-live.db")
    initialize_journal()
    provider = FakeMt5()
    adapter = Mt5LiveAdapter(runtime_settings(), provider)

    events = adapter.submit_order(order_command())
    assert [event.event_type for event in events] == ["order_acknowledged", "order_filled"]
    assert events[0].external_order_id == "123"
    assert provider.requests[0]["magic"] == 5604001
    assert str(provider.requests[0]["comment"]).startswith("VG-")

    snapshot = adapter.get_order(platform_order_id="platform-order-mt5-1")
    assert snapshot is not None
    assert snapshot.status == "accepted"

    fills = adapter.list_fills(platform_order_id="platform-order-mt5-1")
    assert fills[0].external_fill_id == "456"
    assert fills[0].instrument_id == "instrument-xauusd"

    economic = adapter.list_economic_events(account_id="account-mt5")
    assert {(item.event_type, item.amount) for item in economic} == {
        ("swap", Decimal("-2.0")),
        ("fee", Decimal("-1.0")),
    }

    canceled = adapter.cancel_order("123", "cancel-mt5-1", "operator request")
    assert canceled.status == "canceled"


def test_mt5_live_adapter_normalizes_ust_currency_to_usdt(tmp_path, monkeypatch) -> None:
    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-currency.db")
    initialize_journal()
    provider = FakeMt5()
    provider.account_info = lambda: SimpleNamespace(
        login=123456,
        currency="UST",
        equity=100000.0,
        margin_free=90000.0,
    )
    adapter = Mt5LiveAdapter(runtime_settings(write_enabled=False), provider)

    balance = adapter.list_balances("account-mt5")[0]

    assert balance.currency == "USDT"


class BrokerAliasMt5(FakeMt5):
    """Terminal only exposes ``XAUUSD+`` while configuration names ``XAUUSD.s``."""

    def symbol_info(self, symbol):
        if str(symbol).upper() != "XAUUSD+":
            return None
        return SimpleNamespace(
            point=0.01,
            volume_min=0.01,
            volume_step=0.01,
            volume_max=100.0,
            trade_contract_size=100.0,
            trade_mode=4,
            filling_mode=1,
            visible=True,
            select=True,
            currency_base="XAU",
            currency_profit="USD",
        )

    def symbol_info_tick(self, symbol):
        if str(symbol).upper() != "XAUUSD+":
            return None
        return SimpleNamespace(bid=3769.6, ask=3769.73)

    def symbols_get(self):
        return [SimpleNamespace(name="XAUUSD+")]

    def symbol_select(self, symbol, enable=True):
        return str(symbol).upper() == "XAUUSD+"


def test_mt5_specification_resolves_broker_alias_before_reading(
    tmp_path, monkeypatch
) -> None:
    """A configured alias that the terminal renamed must still read a specification.

    The quote read already resolves ``XAUUSD.s`` to the terminal's ``XAUUSD+``.
    The specification read used the raw name, ``symbol_info`` returned None and
    every pre-flight, sizing and trading-rules read failed with a 503.
    """

    configure_mt5_secret(monkeypatch)
    get_settings().journal_path = str(tmp_path / "mt5-spec-alias.db")
    initialize_journal()
    clear_mt5_symbol_cache()
    settings = runtime_settings(write_enabled=False).model_copy(
        update={"mt5_instrument_map": "XAUUSD.s=instrument-xauusd"}
    )
    adapter = StrictMt5AcceptanceAdapter(settings, BrokerAliasMt5())

    specification = adapter.get_instrument_specification(
        account_id="account-mt5",
        symbol="XAUUSD.s",
    )

    assert specification.min_quantity == Decimal("0.01")
    assert specification.quantity_step == Decimal("0.01")
    assert specification.contract_size == Decimal("100.0")
    assert specification.access_checks["resolvedSymbol"] == "XAUUSD+"
    assert specification.access_checks["symbolMatchedBy"] == "plus"
