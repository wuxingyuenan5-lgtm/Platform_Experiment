"""Closed native XAUUSD bars through the existing fixed-account Worker."""

from datetime import UTC, datetime

from app.gateway_errors import GatewayConfigurationError, GatewayResultUnknownError
from app.mt5_read_coordinator import with_mt5_read_session
from app.mt5_symbol_resolver import resolve_mt5_symbol


def read_daily_rates(adapter, *, account_id, count=1500):
    return _read_rates(adapter, account_id=account_id, count=count, timeframe="D1", limit=2000)


def read_intraday_rates(adapter, *, account_id, count=35000, timeframe="M30", position=1):
    if timeframe not in {"M5", "M30"} or not 1 <= position <= 1_000_000:
        raise GatewayConfigurationError("MT5 intraday series arguments out of bounds")
    limit = 35_000 if timeframe == "M30" else 10_000
    return _read_rates(
        adapter,
        account_id=account_id,
        count=count,
        timeframe=timeframe,
        limit=limit,
        position=position,
    )


def _read_rates(adapter, *, account_id, count, timeframe, limit, position=1):
    if not 1 <= count <= limit or adapter.settings.live_write_enabled:
        raise GatewayConfigurationError("MT5 daily research is bounded and yields to Live Write")
    adapter._assert_account(account_id)
    mt5 = adapter._connect()

    def read(_session):
        info, terminal = mt5.account_info(), mt5.terminal_info()
        if info is None or terminal is None or not terminal.connected:
            raise GatewayResultUnknownError("MT5 daily source disconnected")
        resolution = resolve_mt5_symbol(
            mt5_module=mt5,
            base_symbol="XAUUSD",
            preferred="XAUUSD",
            cache_key=(str(info.login), str(info.server)),
        )
        if resolution is None:
            raise GatewayConfigurationError("MT5 XAUUSD unavailable")
        # Position zero is the forming bar. Never infer daily closes from sampled ticks.
        rates = mt5.copy_rates_from_pos(
            resolution.symbol,
            getattr(mt5, "TIMEFRAME_" + timeframe),
            position,
            count,
        )
        positioned_history = timeframe == "M5"
        if positioned_history and rates is None and tuple(mt5.last_error())[0] == -2:
            # The configured chart horizon is a hard terminal boundary.
            if position >= int(getattr(terminal, "maxbars", 0)) > 0:
                rates = ()
        if positioned_history and rates is not None and len(rates) == 0:
            return {
                "schemaVersion": "mt5-intraday-bars.v1",
                "symbol": resolution.symbol,
                "server": str(info.server),
                "timeframe": timeframe,
                "closedOnly": True,
                "startPosition": position,
                "maxBars": getattr(terminal, "maxbars", None),
                "rows": [],
            }
        if rates is None or not len(rates) or len(rates) > count:
            raise GatewayResultUnknownError("MT5 closed daily history unavailable")
        return {
            "schemaVersion": "mt5-daily-bars.v1" if timeframe == "D1" else "mt5-intraday-bars.v1",
            "symbol": resolution.symbol,
            "server": str(info.server),
            "broker": str(info.company),
            "timeframe": timeframe,
            "closedOnly": True,
            "startPosition": position,
            **({"maxBars": getattr(terminal, "maxbars", None)} if positioned_history else {}),
            "rows": [{key: str(row[key]) for key in rates.dtype.names} for row in rates],
            "retrievedAt": datetime.now(UTC).isoformat(),
        }

    return with_mt5_read_session(
        mt5=mt5, settings=adapter.settings, account_id=account_id, callback=read
    )
