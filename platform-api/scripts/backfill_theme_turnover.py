"""Backfill current A-share theme members from verified Tencent daily history."""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import uuid4

import httpx

from app.research_a_share_repository import (
    connection,
    finish_refresh,
    read_stored_stock_histories,
    read_theme_amount_history,
    read_theme_market_amounts,
    start_refresh,
    write_history_points,
)
from app.research_equity_catalog import CN_THEME_CODES
from app.research_equity_metrics import number
from app.research_local_data import hedge_board_data_root, write_local_json
from app.research_theme_crowding import THEME_HISTORY_LIMIT

TENCENT_HISTORY = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get"
SOURCE = "腾讯前复权日线和日成交额"
RAW_DIRECTORY = "raw/research/theme-turnover-tencent"


def _batch_ends(sessions: list[str]) -> list[str]:
    """Tencent returns at most 640 rows ending at the requested date."""
    return sessions[::-620]


def _read_batch(code: str, end: str) -> tuple[dict, str, str]:
    symbol = ("sh" if code.startswith("6") else "sz") + code
    relative = f"{RAW_DIRECTORY}/{code}-{end}.json"
    path = hedge_board_data_root() / relative
    params = {"param": f"{symbol},day,,{end},640,qfq"}
    if path.exists():
        archived = json.loads(path.read_text(encoding="utf-8"))
        text, url = archived["rawText"], archived["sourceUrl"]
        if hashlib.sha256(text.encode()).hexdigest() != archived["sha256"]:
            raise ValueError(f"damaged archive {relative}")
        body = json.loads(text)
    else:
        with httpx.Client(
            timeout=16,
            headers={"User-Agent": "Mozilla/5.0"},
        ) as client:
            response = client.get(TENCENT_HISTORY, params=params)
            response.raise_for_status()
            body = response.json()
        if body.get("code") != 0 or not isinstance(body.get("data"), dict):
            raise ValueError(f"invalid Tencent response {code} {end}")
        text, url = response.text, str(response.url)
        write_local_json(
            relative,
            {
                "sourceUrl": url,
                "observedAt": datetime.now(UTC).isoformat(),
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "rawText": text,
            },
        )
    node = body.get("data", {}).get(symbol, {})
    if not isinstance(node, dict):
        raise ValueError(f"invalid daily series {code} {end}")
    return node, url, relative


def _collect(code, dates, ends):
    points = {}
    fields = set()
    for end in ends:
        node, url, artifact = _read_batch(code, end)
        daily = node.get("qfqday") or node.get("day") or []
        if daily:
            fields.add("qfqday" if node.get("qfqday") else "day")
        for row in daily:
            day = str(row[0])
            if day not in dates or day > end:
                continue
            close = number(row[2])
            amount = number(row[8]) if len(row) > 8 else None
            amount_yuan = amount * 10000 if amount is not None and amount >= 0 else None
            if day in points and points[day][:2] != (close, amount_yuan):
                raise ValueError(f"overlapping daily observations differ on {day}")
            points[day] = (close, amount_yuan, url, artifact)
    if not points:
        raise ValueError("no matching daily observations")
    return points, sorted(fields)


def _match_count(pairs, tolerance):
    return sum(abs(a - b) <= tolerance(a) for a, b in pairs)


def backfill(start: str, end: str, *, workers: int, apply: bool) -> dict:
    market = {d: number(p["amountYuan"]) for d, _, p in read_theme_market_amounts()}
    sessions = sorted(
        d for d, amount in market.items() if start <= d <= end and amount and amount > 0
    )
    if not sessions:
        raise ValueError("no verified market amount archive in the requested period")
    dates, ends = set(sessions), _batch_ends(sessions)
    codes = sorted(set(CN_THEME_CODES))
    old_prices = {
        code: {str(p.observed_at): number(p.close) for p in rows}
        for code, rows in read_stored_stock_histories(
            codes, limit_per_code=THEME_HISTORY_LIMIT
        ).items()
    }
    old_amounts = {
        (day, code): number(payload.get("amountYuan"))
        for day, code, payload in read_theme_amount_history()
        if day in dates and code != "__market__"
    }

    price_points, price_revisions, amount_points, diagnostics = [], [], [], {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {code: pool.submit(_collect, code, dates, ends) for code in codes}
        for code, future in futures.items():
            try:
                points, fields = future.result()
            except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                diagnostics[code] = {"error": f"{type(exc).__name__}: {str(exc)[:140]}"}
                continue

            prior_prices = old_prices.get(code, {})
            price_overlap = [
                (close, prior_prices[day])
                for day, (close, _, _, _) in sorted(points.items())
                if close and close > 0 and prior_prices.get(day) and prior_prices[day] > 0
            ]
            amount_overlap = [
                (amount, old_amounts[day, code])
                for day, (_, amount, _, _) in sorted(points.items())
                if amount and old_amounts.get((day, code))
            ]
            # Confirm price adjustment and amount units independently before using either.
            price_matches = _match_count(price_overlap, lambda _: Decimal("0.03"))
            amount_matches = _match_count(amount_overlap, lambda raw: max(100, raw / 10000))
            # Compare the current basis to recent closing values. Older archived
            # forward-adjusted rows can retain the basis before a corporate action.
            recent_prices = price_overlap[-30:]
            recent_matches = _match_count(recent_prices, lambda _: Decimal("0.03"))
            price_ok = len(recent_prices) >= 5 and recent_matches == len(recent_prices)
            amount_ok = len(amount_overlap) >= 5 and amount_matches >= len(
                amount_overlap
            ) * Decimal("0.95")
            count_price = count_amount = count_revision = 0
            for day, (close, amount, url, artifact) in points.items():
                before = prior_prices.get(day)
                if (
                    price_ok
                    and close
                    and close > 0
                    and (before is None or abs(close - before) > Decimal("0.03"))
                ):
                    point = (
                        day,
                        code,
                        {
                            "close": close,
                            "priceAdjustment": "qfq",
                            "sourceName": "tencent-qfq-daily",
                            "sourceArtifact": artifact,
                            "sourceUrl": url,
                        },
                    )
                    if before is None:
                        price_points.append(point)
                        count_price += 1
                    else:
                        price_revisions.append(point)
                        count_revision += 1
                if (
                    amount_ok
                    and amount is not None
                    and 0 <= amount <= market[day]
                    and old_amounts.get((day, code)) is None
                ):
                    amount_points.append(
                        (
                            day,
                            code,
                            {
                                "amountYuan": amount,
                                "sourceArtifact": artifact,
                                "sourceUrl": url,
                            },
                        )
                    )
                    count_amount += 1
            diagnostics[code] = {
                "first": min(points),
                "last": max(points),
                "observations": len(points),
                "priceFields": fields,
                "priceCheck": [price_matches, len(price_overlap)],
                "recentPriceCheck": [recent_matches, len(recent_prices)],
                "amountCheck": [amount_matches, len(amount_overlap)],
                "priceAccepted": price_ok,
                "amountAccepted": amount_ok,
                "newPrice": count_price,
                "revisedPrice": count_revision,
                "newAmount": count_amount,
            }

    stamp = datetime.now(UTC)
    report = {
        "start": sessions[0],
        "end": sessions[-1],
        "sessions": len(sessions),
        "codes": len(codes),
        "pricePoints": len(price_points),
        "revisedPricePoints": len(price_revisions),
        "amountPoints": len(amount_points),
        "written": apply,
        "incomplete": [
            code
            for code, item in diagnostics.items()
            if not item.get("priceAccepted") or not item.get("amountAccepted")
        ],
        "details": diagnostics,
    }
    if apply and (price_points or price_revisions or amount_points):
        run = f"theme-history-{stamp:%Y%m%dT%H%M%S}-{uuid4().hex[:8]}"
        start_refresh(run, None)
        try:
            with connection() as db:
                db.execute("BEGIN IMMEDIATE")
                archive_rows = []
                for day, code, _ in price_revisions:
                    old = db.execute(
                        "SELECT * FROM research_a_share_history "
                        "WHERE dataset='stock' AND observed_at=? AND entity_code=?",
                        (day, code),
                    ).fetchone()
                    if old is not None:
                        archive_rows.append(dict(old))
                if archive_rows:
                    write_local_json(f"{RAW_DIRECTORY}/previous-prices-{run}.json", archive_rows)
                write_history_points(
                    run, "stock", price_points + price_revisions, source=SOURCE, db=db
                )
                write_history_points(
                    run, "theme_amount_public", amount_points, source=SOURCE, db=db
                )
        except Exception as exc:
            finish_refresh(run, "error", error_code=type(exc).__name__, message=str(exc)[:500])
            raise
        finish_refresh(
            run,
            "partial" if report["incomplete"] else "ready",
            message=f"主题回补 {len(price_points)} 条前复权价格、{len(amount_points)} 条成交额",
        )
    write_local_json(
        f"research/theme-turnover-backfill/five-year-{'applied' if apply else 'checked'}.json",
        report,
    )
    print(
        json.dumps({k: v for k, v in report.items() if k != "details"}, ensure_ascii=False),
        flush=True,
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    backfill(args.start.isoformat(), args.end.isoformat(), workers=args.workers, apply=args.apply)
