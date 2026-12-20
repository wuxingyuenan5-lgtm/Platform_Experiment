"""Read-only coverage inventory for the crypto research entry points."""
import json
import sqlite3
from datetime import UTC, date, timedelta
from zoneinfo import ZoneInfo

from app.research_history_coverage import coverage_issue, series_coverage
from app.research_local_data import hedge_board_data_root
from app.research_overseas_repository import read_etf_flow, read_iv_snapshot_dates

SERIES = {
    '市场价格': ['binance_btc_spot', 'binance_eth_spot', 'btc_dvol'],
    '衍生品': ['binance_btc_funding', 'binance_eth_funding', 'binance_btc_open_interest',
            'binance_eth_open_interest', 'bybit_usdt_borrow', 'coinbase_premium'],
    '资金面': ['stablecoin_market_cap', 'treasury_strategy', 'strc_close'],
    '链上与周期': ['btc_address_balance_whale', 'btc_halving_2024'],
}


_READ_ERRORS = (
    OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError, sqlite3.Error,
)


# No retained native chain on these three dates. On the remaining dates,
# neither the retained term rows nor a replayed book covers the indicated band.
_NO_BOOK = {"2026-09-14", "2026-09-16", "2026-09-17"}
_VERIFIED_IV_GAPS = {
    "1M": _NO_BOOK | {"2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"},
    "3M": _NO_BOOK,
    "6M": _NO_BOOK | {"2026-11-17"},
    "1Y": _NO_BOOK,
}


def missing_dates(days, through=None):
    if not days:
        return []
    first, last = date.fromisoformat(min(days)), date.fromisoformat(through or max(days))
    have = set(days)
    return [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)
            if (first + timedelta(days=i)).isoformat() not in have]


def _iv_coverage(now):
    from app.data_audit import check

    days = {tenor: [] for tenor in _VERIFIED_IV_GAPS}
    today = now.astimezone(ZoneInfo("Asia/Shanghai")).date()
    invalid = []
    for row in read_iv_snapshot_dates():
        day, tenor = row["observed_at"], row["entity_code"]
        try:
            parsed = date.fromisoformat(day)
        except (TypeError, ValueError):
            parsed = None
        if tenor not in days or parsed is None or parsed.isoformat() != day or parsed > today:
            invalid.append({"tenor": tenor, "date": day})
        else:
            days[tenor].append(day)
    # One tenor can stop before its peers. The shared terminal date is
    # observed, never inferred from the clock or a presumed publication time.
    through = max((d for values in days.values() for d in values), default=None)
    replay_start = (today - timedelta(days=7)).isoformat()
    records = []
    active = bool(invalid)
    for tenor, values in days.items():
        missing = missing_dates(values, through)
        unverified = [
            d for d in missing if d >= replay_start or d not in _VERIFIED_IV_GAPS[tenor]
        ]
        duplicates = len(values) - len(set(values))
        if unverified or duplicates or not values:
            active = True
        records.append(dict(
            tenor=tenor, firstDate=min(values, default=None), lastDate=max(values, default=None),
            snapshots=len(values), missingDates=missing, duplicates=duplicates,
            unverifiedDates=unverified,
        ))
    count = sum(len(r["missingDates"]) for r in records)
    return check(
        "crypto.coverage.iv", "期限IV快照历史", "加密研究数据",
        "warning" if active else "info" if count else "healthy",
        "期限 IV 存在未核实的缺口、空期限或异常记录" if active else
        f"保留 {count} 个已核实的期限 IV 历史缺口" if count else "期限 IV 快照区间完整",
        reason="coverage_issue" if active else "historical_gap" if count else None,
        scope="retained_iv_snapshots",
        detail=("按北京时间检查当日及此前七日的可重放窗口。"
                "无原始期权链或合格到期日时保留空值，不以 DVOL 或插值替代。"),
        records=records, invalidDates=invalid, replayStart=replay_start,
        source="Deribit public option book summary", producer="Platform API overseas refresh",
        storage="SQLite / research_a_share_history / crypto_iv_snapshot",
        endpoints=["/research/crypto/iv-snapshot", "/research/crypto/iv-history"],
    )


def crypto_coverage_checks(now):
    from app.data_audit import check
    records, gaps = [], []
    results = []
    try:
        root = hedge_board_data_root()
        for section, ids in SERIES.items():
            for sid in ids:
                relative = f'public/v1/crypto/series/{sid}.json'
                path = root / relative
                if not path.exists():
                    gaps.append({'series': sid, 'reason': 'missing_file'})
                    continue
                doc = json.loads(path.read_text(encoding='utf-8'))
                flags = doc.get('qualityFlags', [])
                continuous = doc.get('frequency') in {'daily', 'daily_last_collected_snapshot'}
                stats = series_coverage(doc, calendar_days=continuous)
                issue = coverage_issue(doc, stats, calendar_days=continuous)
                if doc.get("seriesId", sid) != sid:
                    issue = "series_mismatch"
                if issue or stats["missingDates"] or stats["explicitNullDates"]:
                    gaps.append(dict(
                        series=sid, reason=issue or "historical_gap",
                        missingDates=stats["missingDates"], duplicates=stats["duplicateDates"],
                        explicitNullDates=stats["explicitNullDates"],
                        invalidDates=stats["invalidDates"],
                    ))
                records.append({'section': section, 'series': sid, 'source': doc.get('source'),
                    'sourceUrl': doc.get('sourceUrl'),
                    'producer': 'platform-data / HedgeBoard-LocalData-Refresh',
                    'storage': relative, 'mirror': 'hedge_board.duckdb / observations',
                    'endpoint': '/research/crypto/dashboard-v1?groups=…',
                    'firstDate': stats['firstDate'], 'lastDate': stats['lastDate'],
                    'observations': stats['observations'], 'frequency': doc.get('frequency'),
                    'status': doc.get('status'),
                    'historyType': ('collected_snapshot'
                                    if any('history_since' in flag for flag in flags)
                                    else 'retained_source_history'),
                    'publicationBoundary': 'source_calendar' if not continuous else 'calendar_day',
                    'qualityFlags': flags})
        active = not records or any(r["reason"] != "historical_gap" for r in gaps)
        results = [check('crypto.coverage.inventory', '加密接口与历史覆盖', '加密研究数据',
            'healthy', '按来源、采集任务、存储和消费接口登记', records=records),
            check('crypto.coverage.gaps', '加密连续序列缺口', '加密研究数据',
                'warning' if active else 'info' if gaps else 'healthy',
                '存在未核实缺口、空序列或异常记录' if active else
                '已核实的历史缺口保留空值' if gaps else '登记序列区间内无缺日或重复',
                reason='coverage_issue' if active else 'historical_gap' if gaps else None,
                scope='retained_crypto_history',
                detail='按来源和标的核对连续日历。未经核实的缺口仍需处理，不补零或插值。',
                gaps=gaps)]
    except _READ_ERRORS as exc:
        results.append(check(
            'crypto.coverage.inventory', '加密历史覆盖检查', '加密研究数据',
            'error', '覆盖检查未完成', error=str(exc),
        ))
    try:
        results.append(_iv_coverage(now))
    except _READ_ERRORS as exc:
        results.append(check(
            'crypto.coverage.iv', '期限IV快照历史', '加密研究数据',
            'error', '覆盖检查未完成', error=str(exc),
        ))
    try:
        etf = []
        today_utc = now.astimezone(UTC).date().isoformat()
        for asset in ('btc', 'eth'):
            days = read_etf_flow(asset=asset)['days']
            etf.append({'asset': asset.upper(), 'flowSessions': len(days),
                'missingPriceDates': [row['date'] for row in days
                    if row['date'] < today_utc and row.get('price') is None],
                'missingTotalDates': [row['date'] for row in days if row.get('totalFlow') is None]})
        incomplete = any(
            not row['flowSessions'] or row['missingPriceDates'] or row['missingTotalDates']
            for row in etf
        )
        results.append(check('crypto.coverage.etf', '现货 ETF 资金流与参考价格', '加密研究数据',
            'warning' if incomplete else 'healthy',
            '已有资金流交易日存在空值或无历史' if incomplete else
            '已有资金流交易日的总额与参考收盘价齐备',
            records=etf))
    except _READ_ERRORS as exc:
        results.append(check(
            'crypto.coverage.etf', '现货 ETF 资金流与参考价格', '加密研究数据',
            'error', '覆盖检查未完成', error=str(exc),
        ))
    return results
