"""Event-driven backtester for the Ichimoku-cloud / 224-MA setup.

Risk-management contract (hard requirement, hardcoded):
    Stop-loss = OPEN price of the breakout candle that triggered the setup.
    If a future close (or intrabar low) breaches that level, the position
    is exited at market on that bar's close.

Position sizing:
    risk_per_trade * equity = (entry - stop) * shares
    => shares = floor(risk_per_trade * equity / (entry - stop))

Exits (whichever fires first):
    - Stop-loss: bar Low <= breakout_open  -> exit at breakout_open
    - Take-profit: bar High >= entry + R*take_profit_r  -> exit at TP
    - Time stop: held for max_holding_bars
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterable

import math
import pandas as pd

from .config import BACKTEST
from .indicators import enrich
from .scanner import Signal, find_signals


@dataclass
class Trade:
    symbol: str
    signal_date: pd.Timestamp
    entry_date: pd.Timestamp
    entry_price: float
    stop_price: float
    exit_date: pd.Timestamp
    exit_price: float
    exit_reason: str           # "stop" | "tp" | "time"
    shares: int
    pnl: float                 # net of fees + slippage
    return_pct: float
    r_multiple: float


def _apply_costs(price: float, side: str) -> float:
    """Apply fees + slippage. Buy increases cost, sell decreases proceeds."""
    bps = (BACKTEST.fee_bps + BACKTEST.slippage_bps) / 10_000.0
    return price * (1 + bps) if side == "buy" else price * (1 - bps)


def _simulate_trade(
    df: pd.DataFrame,
    sig: Signal,
    equity: float,
) -> Trade | None:
    """Enter at next bar's open after the signal, then walk forward."""
    # locate signal bar
    if sig.date not in df.index:
        return None
    i = df.index.get_loc(sig.date)
    if i + 1 >= len(df):
        return None

    entry_bar = df.iloc[i + 1]
    entry_date = df.index[i + 1]
    raw_entry = float(entry_bar["Open"])
    entry = _apply_costs(raw_entry, "buy")
    stop = sig.breakout_open
    if entry <= stop:
        return None  # invalid setup; entry already below stop

    risk_per_share = entry - stop
    risk_budget = BACKTEST.risk_per_trade * equity
    shares = int(math.floor(risk_budget / risk_per_share))
    if shares <= 0:
        return None

    take_profit = entry + BACKTEST.take_profit_r * risk_per_share

    end = min(len(df), i + 1 + BACKTEST.max_holding_bars)
    exit_date = df.index[end - 1]
    exit_price = _apply_costs(float(df.iloc[end - 1]["Close"]), "sell")
    exit_reason = "time"

    for j in range(i + 1, end):
        bar = df.iloc[j]
        low, high = float(bar["Low"]), float(bar["High"])

        # Stop-loss check first (conservative: stop fires before TP if both
        # could trigger on the same bar — protects capital).
        if low <= stop:
            exit_date = df.index[j]
            exit_price = _apply_costs(stop, "sell")
            exit_reason = "stop"
            break
        if high >= take_profit:
            exit_date = df.index[j]
            exit_price = _apply_costs(take_profit, "sell")
            exit_reason = "tp"
            break

    pnl = (exit_price - entry) * shares
    return_pct = (exit_price / entry) - 1.0
    r_multiple = (exit_price - entry) / risk_per_share

    return Trade(
        symbol=sig.symbol,
        signal_date=sig.date,
        entry_date=entry_date,
        entry_price=entry,
        stop_price=stop,
        exit_date=exit_date,
        exit_price=exit_price,
        exit_reason=exit_reason,
        shares=shares,
        pnl=pnl,
        return_pct=return_pct,
        r_multiple=r_multiple,
    )


def backtest_symbol(symbol: str, df: pd.DataFrame, equity: float | None = None) -> list[Trade]:
    """Run the backtest on a single symbol's OHLC frame."""
    equity = equity if equity is not None else BACKTEST.initial_capital
    enriched = enrich(df)
    signals = find_signals(df, symbol)

    trades: list[Trade] = []
    for sig in signals:
        # Skip if we'd be opening a trade while another is still open.
        if trades and sig.date <= trades[-1].exit_date:
            continue
        trade = _simulate_trade(enriched, sig, equity)
        if trade is None:
            continue
        equity += trade.pnl
        trades.append(trade)
    return trades


def backtest_universe(frames: dict[str, pd.DataFrame]) -> dict[str, list[Trade]]:
    out: dict[str, list[Trade]] = {}
    for sym, df in frames.items():
        if df is None or df.empty:
            continue
        try:
            out[sym] = backtest_symbol(sym, df)
        except Exception as exc:  # noqa: BLE001
            print(f"[backtest] {sym}: {exc}")
            out[sym] = []
    return out


def trades_to_frame(trades: Iterable[Trade]) -> pd.DataFrame:
    rows = [asdict(t) for t in trades]
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("entry_date").reset_index(drop=True)


def summarize(trades: Iterable[Trade]) -> dict:
    df = trades_to_frame(trades)
    if df.empty:
        return {"n_trades": 0}
    wins = df[df["pnl"] > 0]
    losses = df[df["pnl"] <= 0]
    avg_win = wins["pnl"].mean() if not wins.empty else 0.0
    avg_loss = losses["pnl"].mean() if not losses.empty else 0.0
    profit_factor = (
        wins["pnl"].sum() / abs(losses["pnl"].sum())
        if not losses.empty and losses["pnl"].sum() != 0
        else float("inf")
    )
    return {
        "n_trades": int(len(df)),
        "win_rate": float((df["pnl"] > 0).mean()),
        "total_pnl": float(df["pnl"].sum()),
        "avg_r": float(df["r_multiple"].mean()),
        "median_r": float(df["r_multiple"].median()),
        "avg_win": float(avg_win),
        "avg_loss": float(avg_loss),
        "profit_factor": float(profit_factor),
        "exit_breakdown": df["exit_reason"].value_counts().to_dict(),
    }
