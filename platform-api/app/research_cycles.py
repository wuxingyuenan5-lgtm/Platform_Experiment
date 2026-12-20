"""Read-only inputs for descriptive market cycles, with native provenance intact."""

from app.research_local_data import read_local_json
from app.research_provider_errors import ResearchProviderError
from app.research_seasonality import read_seasonality

MACRO_INPUTS = {
    "usGrowth": "us_indpro_yoy",
    "usInflation": "us_cpi_yoy",
    "cnGrowth": "cn_industrial_yoy",
    "cnInflation": "cn_cpi_yoy",
    "policy": "fed_target_upper",
    "realYield": "us_10y_real_yield",
    "dollar": "dxy",
    "liquidity": "net_dollar_liquidity",
    "cnCredit": "cn_tsf_stock_yoy",
    "cnProfit": "cn_industrial_profit_ytd_yoy",
}
BTC_SPOT = {
    "seriesId": "binance_btc_spot",
    "source": "binance_public_api",
    "sourceSeriesId": "BTCUSDT",
    "currency": "USDT",
    "frequency": "daily",
    "timezone": "UTC",
    "methodologyVersion": "binance_spot_daily_close_v1",
}


def _local(path):
    try:
        return read_local_json(path)
    except ResearchProviderError as exc:
        return {"status": "error", "isStale": True, "observations": [], "errorCode": str(exc)}


def read_cycles():
    indicators = {
        key: _local(f"public/v1/macro/series/{name}.json") for key, name in MACRO_INPUTS.items()
    }
    assets = {}
    for key in ["us-spy", "us-gld", "cn-hs300", "btc-usdt"]:
        try:
            series = read_seasonality("btc" if key == "btc-usdt" else key)
            if key == "btc-usdt" and any(series.get(k) != v for k, v in BTC_SPOT.items()):
                raise ResearchProviderError("btc_spot_series_mismatch")
            assets[key] = series
        except ResearchProviderError as exc:
            assets[key] = {
                "status": "error",
                "isStale": True,
                "observations": [],
                "errorCode": str(exc),
            }
    return {
        "indicators": indicators,
        "assets": assets,
        "methodologyVersion": "descriptive-cycles-v2",
    }
