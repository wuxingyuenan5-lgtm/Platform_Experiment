"""Choice daily closes and point-in-time constituent participation for core indices."""

import logging
import re
import site
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, UTC
from decimal import Decimal
from itertools import batched
from pathlib import Path
from zoneinfo import ZoneInfo

from app.research_equity_metrics import distribution, number, percentile, trend
from app.research_equity_sources import publish_artifact, read_artifact


SOURCE = "sources/choice_core_index_participation"
_LOG = logging.getLogger(__name__)
_last_refresh_attempt = None
CORE_CODES = (
    "000016.SH", "000300.SH", "399006.SZ", "000688.SH", "000852.SH", "399303.SZ",
    "HSI.HI", "HSCEI.HI", "HSTECH.HI", "HSIII.HI", "399330.SZ", "399001.SZ",
    "000905.SH", "000510.CSI", "000906.SH", "000903.SH", "899050.BJ", "000985.CSI",
)
EXPECTED = dict(zip(
    (code.split('.')[0] for code in CORE_CODES),
    (50, 300, 100, 50, 1000, 2000, None, 50, None, 30, 100, 500, 500, 500, 800, 100, 50, None),
    strict=True,
))
SECTOR_KEYS = {
    "000016.SH": "009007063", "000300.SH": "009006195", "399006.SZ": "009007144",
    "000905.SH": "009006062", "000852.SH": "009007552",
}
MINIMUM_MEMBERS = {"000985": 4500, "HSI": 50, "HSTECH": 30}


def collect(end: date, sessions: int):
    """Collect independently dated prices, memberships and stock metrics. Keep prior good rows."""
    import pandas as pd
    from EmQuantAPI import c
    from choice_usage import Deferred, measured

    old = read_artifact(SOURCE)
    prices = old.get("prices", {})
    observations = old.get("observations", {})
    start = end - timedelta(days=max(40, sessions * 2))
    failures = []
    ctr_available = True

    def publish():
        publish_artifact(SOURCE, {"prices": prices, "observations": observations,
                                 "fetchedAt": datetime.now(UTC).isoformat(), "failures": failures,
                                 "targetDate": end.isoformat()})

    def bars(codes, fields, first, last, market):
        try:
            result = measured(
                c, "csd", "global.participation", ",".join(codes), fields, first, last,
                f"Period=1,AdjustFlag=1,Order=1,Market={market},FillData=0,"
                "RowIndex=2,RECVtimeout=30,Ispandas=1", history=sessions > 1,
            )
        except Deferred as exc:
            failures.append({"kind": "csd", "market": market, "field": fields, "deferred": str(exc)})
            return None
        if not isinstance(result, pd.DataFrame):
            failures.append({"kind": "csd", "market": market, "field": fields,
                             "errorCode": result.ErrorCode})
            return None
        return result

    login = c.start()
    if login.ErrorCode:
        raise RuntimeError(f"Choice login {login.ErrorCode}")
    try:
        for market in ("CNSESH", "HKSE00"):
            codes = tuple(x for x in CORE_CODES if x.endswith('.HI') == (market == 'HKSE00'))
            price_start = end - timedelta(days=575) if any(not prices.get(code) for code in codes) else start
            frame = bars(codes, 'CLOSE', price_start.isoformat(), end.isoformat(), market)
            if frame is not None:
                for code, batch in frame.groupby('CODES'):
                    saved = prices.setdefault(code, {})
                    for stamp, close in batch['CLOSE'].items():
                        value = number(close)
                        if value is not None and value > 0:
                            saved[pd.to_datetime(stamp).date().isoformat()] = str(value)
                    prices[code] = dict(sorted(saved.items())[-1250:])
            calendars = {code: sorted(d for d in prices.get(code, {}) if d <= end.isoformat())[-sessions:]
                         for code in codes}
            members = {}
            newest_by_code = {code: days[-1] for code, days in calendars.items() if days}
            for day in sorted({day for days in calendars.values() for day in days}, reverse=True):
                for code, days in calendars.items():
                    saved = observations.get(code, {}).get(day, {})
                    if day not in days or (saved and saved.get('count') == saved.get('expected')):
                        continue
                    if code in SECTOR_KEYS:
                        report = c.sector(SECTOR_KEYS[code], day, "RECVtimeout=15,Ispandas=1")
                    elif ctr_available:
                        try:
                            report = measured(
                                c, "ctr", "global.constituents", "INDEXCONSTITUENT",
                                "INDEXCODE,SECUCODE,TRADEDATE",
                                f"IndexCode={code},EndDate={day.replace('-', '')},RECVtimeout=15,Ispandas=1",
                                history=sessions > 1,
                            )
                        except Deferred as exc:
                            failures.append({"kind": "membership", "code": code, "date": day,
                                             "deferred": str(exc)})
                            ctr_available = False
                            continue
                    else:
                        continue
                    if not isinstance(report, pd.DataFrame):
                        failures.append({"kind": "membership", "code": code, "date": day,
                                         "errorCode": report.ErrorCode})
                        if code not in SECTOR_KEYS and report.ErrorCode in (10001012, 10001029):
                            ctr_available = False
                        continue
                    if report.empty or (code not in SECTOR_KEYS and
                                        set(pd.to_datetime(report['TRADEDATE']).dt.date.astype(str)) != {day}):
                        failures.append({"kind": "membership_date", "code": code, "date": day})
                        continue
                    symbols = set(report.index if code in SECTOR_KEYS else report['SECUCODE'].dropna())
                    short_code = code.split('.')[0]
                    expected = EXPECTED[short_code]
                    symbol_pattern = r'\d{5}\.HK' if market == 'HKSE00' else r'\d{6}\.(SH|SZ|BJ)'
                    if (len(symbols) != len(report)
                        or not all(re.fullmatch(symbol_pattern, str(symbol)) for symbol in symbols)
                        or (expected is not None and len(symbols) != expected)
                        or len(symbols) < MINIMUM_MEMBERS.get(short_code, 1)):
                        failures.append({"kind": "membership_count", "code": code, "date": day,
                                         "count": len(symbols)})
                        continue
                    members[code, day] = symbols
            if not members:
                publish()
                continue
            print(f"{market} verified membership snapshots: {len(members)}", flush=True)
            stock_values = defaultdict(dict)
            union = sorted(set().union(*members.values()))
            first = min(day for _, day in members)
            latest_members = set().union(*(symbols for (code, day), symbols in members.items()
                                           if day == newest_by_code.get(code)))
            latest_date = max(newest_by_code.values())
            for batch in batched(union, 90):
                frame = bars(batch, 'TURN', first, end.isoformat(), market)
                if frame is None:
                    break
                for stamp, row in frame.iterrows():
                    day = pd.to_datetime(stamp).date().isoformat()
                    value = number(row['TURN'])
                    if value is not None and value >= 0:
                        stock_values[day][row['CODES']] = {'turnoverPct': value}
            # Missing turnover can be a suspended stock. Verify the dated quote or
            # suspension separately so a known constituent is never filled with zero.
            unresolved = {symbol for (_code, day), symbols in members.items()
                          for symbol in symbols - stock_values[day].keys()}
            if len(unresolved) <= 150:
                for batch in batched(sorted(unresolved), 50):
                    frame = bars(batch, 'CLOSE,TRADESTATUS', first, end.isoformat(), market)
                    if frame is None:
                        break
                    for stamp, row in frame.iterrows():
                        close = number(row['CLOSE'])
                        if (close is not None and close > 0) or str(row['TRADESTATUS']) in ('停牌', '全天停牌'):
                            day = pd.to_datetime(stamp).date().isoformat()
                            stock_values[day].setdefault(row['CODES'], {})
            for batch in batched(sorted(latest_members), 150):
                frame = bars(batch, 'TURN,AMOUNT,PCTCHANGE', latest_date, latest_date, market)
                if frame is None:
                    break
                for stamp, row in frame.iterrows():
                    day = pd.to_datetime(stamp).date().isoformat()
                    stock_values[day].setdefault(row['CODES'], {}).update(
                        {k: number(row[f]) for k, f in [('turnoverPct', 'TURN'),
                         ('turnoverYuan', 'AMOUNT'), ('returnPct', 'PCTCHANGE')]}
                    )
            for (code, day), symbols in members.items():
                sample = [stock_values[day][symbol] for symbol in sorted(symbols)
                          if symbol in stock_values[day]]
                stats = distribution(sample)
                point = {
                    "date": day, "membershipDate": day, "expected": len(symbols),
                    **{k: stats[k] for k in ("count", "turnoverCount", "medianTurnover",
                                             "advancingPct", "top20AmountPct")},
                }
                if stats['amountCount'] != len(symbols):
                    point['top20AmountPct'] = None
                if sample:
                    observations.setdefault(code, {})[day] = point
            publish()
            print(f"{market} published: {[(code, len(observations.get(code, {}))) for code in codes]}", flush=True)
    finally:
        c.stop()
    return failures


def core_index_projection(contents, prices, trading, history, cutoff):
    """Add verified data without replacing healthier existing exchange-series observations."""
    projected_prices = {row['code']: row for row in prices}
    projected_trading = {row['code']: row for row in trading}
    for symbol in CORE_CODES:
        code = symbol.split('.')[0]
        dates = contents.get('prices', {}).get(symbol, {})
        if dates:
            result = trend([{'date': day, 'value': value} for day, value in dates.items() if day <= cutoff])
            original = projected_prices.get(code, {})
            if result['date'] and (result['date'], result['count']) >= (
                original.get('date') or '', original.get('count') or 0
            ):
                values = {key: str(v) if isinstance(v, Decimal) else v for key, v in result.items()}
                projected_prices[code] = {**original, **values, 'code': code, 'name': original.get('name', code)}
        archived = contents.get('observations', {}).get(symbol, {})
        if not archived:
            continue
        actual = projected_trading.get(code, {})
        available = {day: row for day, row in archived.items() if day <= cutoff and row['count'] > 0}
        retained = {row['date']: row for row in history if row['code'] == code and row['date'] <= cutoff}
        day = max([*available, actual.get('date') or ''])
        if not day:
            continue
        row = available.get(day, {})
        if actual.get('date') == day and (not row or actual.get('count', 0) >= actual.get('expected', 1) > 0):
            row = {**row, **{key: value for key, value in actual.items() if value is not None}}
        merged = {**available, **retained}
        valid = [p['medianTurnover'] for d, p in sorted(merged.items())[-1250:]
                 if p.get('count') == p.get('expected') and p.get('medianTurnover') is not None]
        rank = percentile(valid, row.get('medianTurnover')) if row.get('count') == row.get('expected') else None
        projected_trading[code] = {**row, 'code': code, 'name': actual.get('name', code),
                                   'sampleCount': len(valid), 'turnoverRank': str(rank) if rank is not None else None}
    return list(projected_prices.values()), list(projected_trading.values())


def refresh_core_index_participation(day):
    global _last_refresh_attempt
    if not day or day == _last_refresh_attempt:
        return
    from app.research_provider_errors import ResearchProviderError

    try:
        cached = read_artifact(SOURCE)
    except ResearchProviderError:
        _LOG.exception('Cannot read the core index participation archive')
        return
    if not cached or cached.get('targetDate', '') >= day:
        return
    _last_refresh_attempt = day
    backend_root = Path(__file__).resolve().parents[1]
    site_packages = site.getsitepackages()
    bootstrap = (
        'import runpy, sys; '
        f'sys.path.extend({[str(backend_root), *site_packages]!r}); '
        'sys.argv = ["core-index", "--end", sys.argv[1], "--sessions", "1"]; '
        'runpy.run_module("app.research_core_index_participation", run_name="__main__")'
    )
    from app.config import get_settings

    try:
        subprocess.run(
            [str(Path(sys.base_prefix) / 'python.exe'), '-c', bootstrap, day],
            cwd=get_settings().choice_sdk_root,
            capture_output=True, check=True, timeout=240,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _LOG.warning('Core index participation refresh for %s failed: %s', day, type(exc).__name__)


if __name__ == '__main__':
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--end', type=date.fromisoformat, required=True)
    cli.add_argument('--sessions', type=int, default=65, choices=range(1, 101), metavar='1-100')
    args = cli.parse_args()
    local = datetime.now(ZoneInfo('Asia/Shanghai'))
    if args.end > local.date() or (args.end == local.date() and (local.hour, local.minute) < (16, 15)):
        cli.error('End date must be a completed session')
    errors = collect(args.end, args.sessions)
    print(f"Source issues: {len(errors)}; examples: {errors[:8]}", flush=True)
