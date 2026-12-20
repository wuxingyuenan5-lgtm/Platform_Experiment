"""Only the current market session, never an account or a live quote request."""

from app.database_connection import read_only_connection


def latest_mt5_session():
    # Do not filter out a newer unknown, open or conflicting snapshot. The
    # Runtime calculates this flag from its broker schedule, independently of
    # research calibration. Do not select the rest of the venue payload.
    with read_only_connection(timeout=1) as db:
        row = db.execute(
            """
            SELECT observed_at, created_at, right_venue_code, right_symbol, status,
                   json_extract(payload_json,'$.asOf') AS snapshot_time,
                   json_extract(payload_json,'$.mt5.asOf') AS venue_time,
                   json_extract(payload_json,'$.mt5.quoteSourceAsOf') AS native_time,
                   json_extract(payload_json,'$.mt5.symbol') AS symbol,
                   json_extract(payload_json,'$.mt5.venue') AS venue,
                   json_extract(payload_json,'$.mt5.status') AS venue_status,
                   json_extract(payload_json,'$.mt5.marketStatus') AS market,
                   json_extract(payload_json,'$.mt5.tradingTimezone') AS zone,
                   json_extract(payload_json,'$.mt5.executionBlockReason') AS block,
                   json_extract(payload_json,'$.mt5.automaticExitBlockReason') AS exit_block,
                   json_type(payload_json,'$.mt5.openAllowed') AS can_open,
                   json_type(payload_json,'$.mt5.closeAllowed') AS can_close,
                   json_type(payload_json,'$.mt5.automaticExitAllowed') AS can_exit
            FROM market_spread_snapshots WHERE strategy_key='cross_venue_spread'
            ORDER BY observed_at DESC, created_at DESC LIMIT 1
            """
        ).fetchone()
    return dict(row) if row else None
