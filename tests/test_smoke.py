"""Offline smoke tests using a synthetic OHLC series.

Verifies that the indicator pipeline, scanner, and backtester all execute
end-to-end without network access. Does NOT assert on signal counts because
those depend on the synthetic curve; the goal is to fail loud on regressions.
"""

import numpy as np
import pandas as pd

from ichimoku_scanner.backtest import backtest_symbol, summarize, trades_to_frame
from ichimoku_scanner.indicators import enrich
from ichimoku_scanner.scanner import find_signals


def _synthetic_ohlc(n: int = 800, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    # Long downtrend then explosive uptrend — should produce a cloud-breakout setup.
    drift = np.concatenate([
        np.linspace(0.0, -0.3, n // 2),
        np.linspace(-0.3, 0.6, n - n // 2),
    ])
    noise = rng.normal(0, 0.01, n).cumsum()
    close = 100 * np.exp(drift + noise)
    high = close * (1 + rng.uniform(0.001, 0.015, n))
    low = close * (1 - rng.uniform(0.001, 0.015, n))
    open_ = close * (1 + rng.normal(0, 0.005, n))
    vol = rng.integers(1_000_000, 5_000_000, n)
    idx = pd.bdate_range("2018-01-01", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol},
        index=idx,
    )


def test_enrich_columns():
    df = _synthetic_ohlc()
    out = enrich(df)
    for col in ("tenkan", "kijun", "senkou_a", "senkou_b",
                "ma_224", "bb_mid", "bb_upper", "bb_lower"):
        assert col in out.columns, f"missing {col}"


def test_scanner_runs():
    df = _synthetic_ohlc()
    signals = find_signals(df, "SYNTH")
    # With a 224-MA + Ichimoku, an 800-bar series with trend reversal should
    # produce at least one candidate.
    assert isinstance(signals, list)


def test_backtest_runs():
    df = _synthetic_ohlc()
    trades = backtest_symbol("SYNTH", df)
    frame = trades_to_frame(trades)
    summary = summarize(trades)
    assert isinstance(frame, pd.DataFrame)
    assert "n_trades" in summary
