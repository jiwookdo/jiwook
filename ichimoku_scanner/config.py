"""Configuration constants for the Ichimoku breakout scanner.

Persona: a quant engineer using Ichimoku cloud breakout and the 224-day MA
as the core logic to detect pre-explosion ("3rd position") setups.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class IchimokuParams:
    """Standard Ichimoku Kinko Hyo parameters."""

    tenkan: int = 9
    kijun: int = 26
    senkou_b: int = 52
    displacement: int = 26


@dataclass(frozen=True)
class ScannerParams:
    """Parameters for the breakout / pullback scanner."""

    long_ma_period: int = 224
    bb_length: int = 20
    bb_std: float = 2.0

    # Pullback ("3rd position") detection: how close price must be to
    # the BB middle / lower band to count as a healthy pullback in pct (0-1).
    pullback_band_tolerance: float = 0.03

    # How recently the cloud breakout must have occurred (bars).
    breakout_lookback: int = 20

    # Required bars above the 224 MA to qualify as "settled" above it.
    ma_settle_bars: int = 3


@dataclass(frozen=True)
class BacktestParams:
    """Risk management and backtest defaults.

    Stop-loss rule (hard requirement): exit at market if price closes
    below the OPEN of the breakout candle.
    """

    initial_capital: float = 10_000_000.0
    risk_per_trade: float = 0.02       # 2% of equity at risk per trade
    fee_bps: float = 5.0               # 5 bps per side
    slippage_bps: float = 5.0          # 5 bps per side
    max_holding_bars: int = 60         # forced exit if signal never fires
    take_profit_r: float = 3.0         # exit at 3R (configurable)


ICHIMOKU = IchimokuParams()
SCANNER = ScannerParams()
BACKTEST = BacktestParams()
