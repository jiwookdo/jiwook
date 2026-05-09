"""Signal scanner for the 3-condition setup.

Conditions (all must be true on the signal bar):
    1. Close > both Senkou Span A AND Senkou Span B (cloud breakout).
    2. Close above the 224-day MA, with `ma_settle_bars` consecutive bars
       above it (i.e. holding/settling above), OR a fresh cross-up of it
       within the lookback window.
    3. Bollinger pullback: price is near BB middle or lower band
       (within `pullback_band_tolerance` of the band), indicating a
       healthy pullback rather than an overextended chase.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import pandas as pd

from .config import SCANNER
from .indicators import enrich


@dataclass
class Signal:
    symbol: str
    date: pd.Timestamp
    close: float
    breakout_open: float   # the OPEN of the breakout candle (used as stop)
    long_ma: float
    cloud_top: float
    bb_mid: float
    bb_lower: float


def _cloud_breakout(df: pd.DataFrame) -> pd.Series:
    """Today: close above the cloud, yesterday: close at-or-below the cloud."""
    above = df["Close"] > df["cloud_top"]
    was_in_or_below = df["Close"].shift(1) <= df["cloud_top"].shift(1)
    fresh = above & was_in_or_below
    # Treat a fresh breakout as "active" for `breakout_lookback` bars so that
    # a pullback within the window still qualifies.
    active = fresh.rolling(window=SCANNER.breakout_lookback, min_periods=1).max().fillna(0).astype(bool)
    return active & above


def _ma_settled(df: pd.DataFrame) -> pd.Series:
    ma_col = f"ma_{SCANNER.long_ma_period}"
    above = df["Close"] > df[ma_col]
    settled = above.rolling(window=SCANNER.ma_settle_bars, min_periods=SCANNER.ma_settle_bars).sum()
    is_settled = settled == SCANNER.ma_settle_bars

    cross_up = above & (df["Close"].shift(1) <= df[ma_col].shift(1))
    fresh_cross = cross_up.rolling(window=SCANNER.breakout_lookback, min_periods=1).max().fillna(0).astype(bool)
    return above & (is_settled | fresh_cross)


def _bb_pullback(df: pd.DataFrame) -> pd.Series:
    tol = SCANNER.pullback_band_tolerance
    # Healthy pullback: close is at-or-below middle band (within tolerance)
    # OR within tolerance of the lower band (deep pullback that held).
    near_mid = (df["Close"] - df["bb_mid"]) / df["Close"] <= tol
    near_lower = ((df["Close"] - df["bb_lower"]) / df["Close"]).abs() <= tol
    return near_mid | near_lower


def _breakout_open(df: pd.DataFrame) -> pd.Series:
    """For each bar, return the OPEN of the most recent fresh cloud breakout."""
    fresh = (df["Close"] > df["cloud_top"]) & (
        df["Close"].shift(1) <= df["cloud_top"].shift(1)
    )
    breakout_open = df["Open"].where(fresh)
    return breakout_open.ffill(limit=SCANNER.breakout_lookback)


def find_signals(df: pd.DataFrame, symbol: str) -> list[Signal]:
    """Scan a single symbol's enriched OHLC frame for signals."""
    df = enrich(df)
    df = df.dropna(subset=["cloud_top", f"ma_{SCANNER.long_ma_period}", "bb_mid"])
    if df.empty:
        return []

    cond1 = _cloud_breakout(df)
    cond2 = _ma_settled(df)
    cond3 = _bb_pullback(df)
    bopen = _breakout_open(df)

    mask = cond1 & cond2 & cond3 & bopen.notna()
    hits = df[mask]

    return [
        Signal(
            symbol=symbol,
            date=ts,
            close=float(row["Close"]),
            breakout_open=float(bopen.loc[ts]),
            long_ma=float(row[f"ma_{SCANNER.long_ma_period}"]),
            cloud_top=float(row["cloud_top"]),
            bb_mid=float(row["bb_mid"]),
            bb_lower=float(row["bb_lower"]),
        )
        for ts, row in hits.iterrows()
    ]


def scan_universe(frames: dict[str, pd.DataFrame]) -> list[Signal]:
    """Scan a {symbol: ohlc_df} mapping; return all signals across symbols."""
    out: list[Signal] = []
    for sym, df in frames.items():
        if df is None or df.empty:
            continue
        try:
            out.extend(find_signals(df, sym))
        except Exception as exc:  # noqa: BLE001 — keep scanning other tickers
            print(f"[scan] {sym}: {exc}")
    return out


def signals_to_frame(signals: Iterable[Signal]) -> pd.DataFrame:
    rows = [s.__dict__ for s in signals]
    if not rows:
        return pd.DataFrame(
            columns=[
                "symbol", "date", "close", "breakout_open",
                "long_ma", "cloud_top", "bb_mid", "bb_lower",
            ]
        )
    return pd.DataFrame(rows).sort_values(["date", "symbol"]).reset_index(drop=True)
