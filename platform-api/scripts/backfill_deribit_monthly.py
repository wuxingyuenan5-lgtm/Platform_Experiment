"""Capture one actual Tardis Deribit option snapshot per UTC month (free replay)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal
import gzip
import json
from pathlib import Path
import random
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


REPLAY = "https://api.tardis.dev/v1/data-feeds/deribit"
REFERENCE = "https://docs.tardis.dev/historical-data-details/deribit"
WINDOW_MINUTES = 5
CAPTURE_DIR = "raw/research/tardis-deribit-monthly"
TENORS = ("1M", "3M", "6M", "1Y")


def capture(root: Path, day: date) -> Path:
    destination = root / CAPTURE_DIR / f"{day}.json"
    if destination.exists():
        return destination
    close = int(datetime(day.year, day.month, day.day, 12, tzinfo=UTC).timestamp() * 1000)
    filters = json.dumps([{"channel": "ticker"}, {"channel": "deribit_price_index", "symbols": ["btc_usd"]}])
    query = urlencode(dict(**{"from": day.isoformat()}, offset=720 - WINDOW_MINUTES,
                           sliceSize=WINDOW_MINUTES, filters=filters))
    url = f"{REPLAY}?{query}"
    tickers = {}
    index = None
    with urlopen(Request(url, headers={"Accept-Encoding": "gzip"}), timeout=35) as response:
        with gzip.GzipFile(fileobj=response) as body:
            for line in body:
                parts = line.split(maxsplit=1)
                if len(parts) != 2:
                    continue
                received = int(datetime.fromisoformat(parts[0].decode()).timestamp() * 1000)
                params = json.loads(parts[1]).get("params", {})
                data = params.get("data", {})
                stamp = data.get("timestamp") if isinstance(data, dict) else None
                if not isinstance(stamp, int) or not close - WINDOW_MINUTES * 60_000 <= stamp < close:
                    continue
                if params.get("channel") == "deribit_price_index.btc_usd":
                    if index is None or stamp >= index["timestamp"]:
                        index = data
                symbol = data.get("instrument_name", "")
                if symbol.startswith("BTC-") and symbol.endswith(("-C", "-P")):
                    if symbol not in tickers or stamp >= tickers[symbol]["timestamp"]:
                        tickers[symbol] = {**data, "receivedAtMs": received}
    if not index or not index.get("price") or len(tickers) < 40:
        raise ValueError(f"incomplete capture: {len(tickers)} BTC options, index={index is not None}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps({"url": url, "retrievedAt": datetime.now(UTC).isoformat(),
                                    "index": index, "tickers": list(tickers.values())}), encoding="utf-8")
    temporary.replace(destination)
    return destination


def collect_one(root: Path, day: date) -> None:
    for attempt in range(3):
        try:
            path = capture(root, day)
            print(day, "ready", path.stat().st_size, flush=True)
            return
        except (OSError, ValueError, EOFError) as exc:
            if attempt == 2 or isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
                print(day, "failed", str(exc), flush=True)
                return
            retry = exc.headers.get("Retry-After", "") if isinstance(exc, HTTPError) else ""
            time.sleep((max(int(retry), 5) if retry.isdecimal() else 5 * (attempt + 1)) + random.random())


def publish_monthly(root: Path) -> None:
    # The dashboard follows the same models as the daily native collectors in both repos.
    api = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(api), str(api.parents[0].with_name("platform-data") / "src")]
    from app.research_provider_overseas import build_btc_iv_snapshot
    from platform_data.models import Observation
    from platform_data.pipelines.crypto_distributions import parse_options_distribution
    from platform_data.pipelines.options_gex import parse_deribit
    from platform_data.pipelines.research_extensions import publish
    from platform_data.storage.files import write_json_if_changed

    observations = {}
    for path in sorted((root / CAPTURE_DIR).glob("*.json")):
        day = date.fromisoformat(path.stem)
        data = json.loads(path.read_bytes())
        reference = float(data["index"]["price"])
        book, contracts = [], []
        totals = {"C": Decimal(0), "P": Decimal(0)}
        for ticker in data["tickers"]:
            name = ticker["instrument_name"]
            match = re.fullmatch(r"BTC-(\d{1,2}[A-Z]{3}\d{2})-(\d+)-(C|P)", name)
            oi_value = ticker.get("open_interest")
            if not match or oi_value is None:
                continue
            expiration, strike, side = match.groups()
            expiry = datetime.strptime(expiration, "%d%b%y").replace(hour=8, tzinfo=UTC)
            if expiry <= datetime.fromtimestamp(ticker["timestamp"] / 1000, UTC):
                continue
            oi = Decimal(str(oi_value))
            if not oi.is_finite() or oi < 0:
                raise ValueError(f"{day}: invalid historical open interest")
            totals[side] += oi
            book.append({**ticker, "creation_timestamp": ticker["timestamp"],
                         "volume": (ticker.get("stats") or {}).get("volume")})
            contracts.append(dict(instrument_name=name, base_currency="BTC", settlement_currency="BTC",
                                  kind="option", is_active=True, expiration_timestamp=int(expiry.timestamp() * 1000),
                                  strike=int(strike), option_type="call" if side == "C" else "put"))
        if min(totals.values()) <= 0:
            print(day, "no two-sided OI", flush=True)
            continue
        native = {"result": book}
        distribution = parse_options_distribution(native, reference)
        distribution.update(source="Tardis · Deribit", status="partial")
        write_json_if_changed(root / f"history/crypto/tardis-options/distribution/{day}.json", distribution)
        close = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
        # Gamma uses a narrower coherent window, the same Black-76 model and original rate/mark IV.
        close_ms = int(close.timestamp() * 1000)
        gamma_book = [item for item in book if item["timestamp"] >= close_ms - 120_000]
        try:
            gamma = parse_deribit(json.dumps({"result": gamma_book}).encode(),
                                  json.dumps({"result": contracts}).encode(), close)
        except ValueError as exc:
            print(day, "Gamma skipped:", exc, flush=True)
        else:
            gamma.update(source="Tardis · Deribit", sourceUrl=REFERENCE,
                         collectedAt=data["retrievedAt"], status="partial")
            gamma["qualityFlags"].append("monthly_ticker_window_sample")
            write_json_if_changed(root / f"history/crypto/tardis-options/deribit/{day}.json", gamma)
        ivs = {item["tenor"]: item["iv"] for item in build_btc_iv_snapshot(reference, book, day)["tenors"]}
        values = {"call_oi": totals["C"], "put_oi": totals["P"],
                  "put_call_ratio": totals["P"] / totals["C"], "btc_index": reference}
        values.update({f"iv_{tenor.lower()}": ivs.get(tenor) for tenor in TENORS})
        for key, value in values.items():
            observations.setdefault(key, []).append(Observation(date=day.isoformat(), value=value))
    labels = {"call_oi": ("Call OI", "BTC"), "put_oi": ("Put OI", "BTC"),
              "put_call_ratio": ("Put／Call OI 比率", "ratio"), "btc_index": ("BTC 指数价", "USD")}
    labels.update({f"iv_{tenor.lower()}": (tenor, "percent") for tenor in TENORS})
    for key, rows in observations.items():
        if not any(row.value is not None for row in rows):
            continue
        label, unit = labels[key]
        publish(root, "crypto", f"tardis_deribit_{key}", label, rows, source="Tardis · Deribit",
                url=REFERENCE, unit=unit, frequency="monthly", stale_days=40,
                flags=["month_start_utc_ticker_sample", "btc_settled_options_only"],
                rights_scope="internal_research_only")
    print("monthly observations", {key: len(rows) for key, rows in observations.items()}, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2019, 4, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(UTC).date())
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--publish-only", action="store_true")
    args = parser.parse_args()
    dates = [date(year, month, 1) for year in range(args.start.year, args.end.year + 1)
             for month in range(1, 13) if args.start <= date(year, month, 1) <= args.end]
    if not args.publish_only:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda day: collect_one(args.data_root, day), dates))
    publish_monthly(args.data_root)


if __name__ == "__main__":
    main()
