"""Indicator computations: Ichimoku, 224-day MA, Bollinger Bands.

We compute Ichimoku manually rather than depending on pandas_ta's
`ta.ichimoku` because pandas_ta returns Senkou spans on a forward-shifted
index that can be awkward to align with the spot OHLC frame. The math
below matches the standard definition used by the source material.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ICHIMOKU, SCANNER


def _highest(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(window=length, min_periods=length).max()


def _lowest(series: pd.Series, length: int) -> pd.Series:
    return series.rolling(window=length, min_periods=length).min()


def add_ichimoku(df: pd.DataFrame) -> pd.DataFrame:
    """Add Ichimoku columns to OHLC DataFrame.

    Adds:
        tenkan, kijun, senkou_a, senkou_b, chikou
    Senkou spans are forward-shifted by `displacement` bars (cloud is
    plotted into the future), which is how the breakout test compares
    today's close to today's *projected* cloud.
    """
    high, low, close = df["High"], df["Low"], df["Close"]

    tenkan = (_highest(high, ICHIMOKU.tenkan) + _lowest(low, ICHIMOKU.tenkan)) / 2
    kijun = (_highest(high, ICHIMOKU.kijun) + _lowest(low, ICHIMOKU.kijun)) / 2
    senkou_a = ((tenkan + kijun) / 2).shift(ICHIMOKU.displacement)
    senkou_b = (
        (_highest(high, ICHIMOKU.senkou_b) + _lowest(low, ICHIMOKU.senkou_b)) / 2
    ).shift(ICHIMOKU.displacement)
    chikou = close.shift(-ICHIMOKU.displacement)

    out = df.copy()
    out["tenkan"] = tenkan
    out["kijun"] = kijun
    out["senkou_a"] = senkou_a
    out["senkou_b"] = senkou_b
    out["chikou"] = chikou
    out["cloud_top"] = np.maximum(senkou_a, senkou_b)
    out["cloud_bot"] = np.minimum(senkou_a, senkou_b)
    return out


def add_long_ma(df: pd.DataFrame, period: int = SCANNER.long_ma_period) -> pd.DataFrame:
    out = df.copy()
    out[f"ma_{period}"] = df["Close"].rolling(window=period, min_periods=period).mean()
    return out


def add_bollinger(
    df: pd.DataFrame,
    length: int = SCANNER.bb_length,
    std: float = SCANNER.bb_std,
) -> pd.DataFrame:
    out = df.copy()
    mid = df["Close"].rolling(window=length, min_periods=length).mean()
    sd = df["Close"].rolling(window=length, min_periods=length).std(ddof=0)
    out["bb_mid"] = mid
    out["bb_upper"] = mid + std * sd
    out["bb_lower"] = mid - std * sd
    # Distance of price to middle / lower band, normalized to price.
    out["bb_dist_mid"] = (df["Close"] - mid) / df["Close"]
    out["bb_dist_lower"] = (df["Close"] - out["bb_lower"]) / df["Close"]
    return out


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    """Apply all indicator transforms in one shot."""
    df = add_ichimoku(df)
    df = add_long_ma(df)
    df = add_bollinger(df)
    return df
