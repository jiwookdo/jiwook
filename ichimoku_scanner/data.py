"""yfinance-based historical data fetching with on-disk caching."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

CACHE_DIR = Path(os.environ.get("ICHIMOKU_CACHE_DIR", ".cache/yf"))


def _cache_path(symbol: str, period: str, interval: str) -> Path:
    safe = symbol.replace("/", "_").replace("=", "_")
    return CACHE_DIR / f"{safe}__{period}__{interval}.parquet"


def fetch(
    symbol: str,
    period: str = "5y",
    interval: str = "1d",
    use_cache: bool = True,
) -> pd.DataFrame:
    """Fetch OHLCV for a single symbol from Yahoo Finance.

    Returns a DataFrame indexed by date with columns Open/High/Low/Close/Volume.
    """
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = _cache_path(symbol, period, interval)
    if use_cache and cache.exists():
        return pd.read_parquet(cache)

    import yfinance as yf  # lazy: keeps `--help` and tests usable without yfinance

    df = yf.download(
        symbol,
        period=period,
        interval=interval,
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    if df.empty:
        return df

    # yfinance sometimes returns MultiIndex columns when threads/multi-symbol
    # hits the same code path; flatten to a single level.
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index)

    if use_cache:
        df.to_parquet(cache)
    return df


def fetch_universe(
    symbols: list[str],
    period: str = "5y",
    interval: str = "1d",
    use_cache: bool = True,
) -> dict[str, pd.DataFrame]:
    """Fetch OHLCV for many symbols. Returns dict keyed by symbol."""
    out: dict[str, pd.DataFrame] = {}
    for s in symbols:
        try:
            df = fetch(s, period=period, interval=interval, use_cache=use_cache)
            if not df.empty:
                out[s] = df
            else:
                print(f"[data] empty frame for {s}")
        except Exception as exc:  # noqa: BLE001
            print(f"[data] {s}: {exc}")
    return out
