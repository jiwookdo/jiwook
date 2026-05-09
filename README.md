# Ichimoku Cloud + 224-MA Breakout Scanner

Quant pipeline for detecting "pre-explosion (3rd position)" setups using
Ichimoku Kinko Hyo cloud breakouts confirmed by the 224-day moving average,
with Bollinger-Band-based pullback filtering. Includes a yfinance data
loader, signal scanner, and event-driven backtester with a hard-coded
breakout-candle-open stop-loss.

## Strategy

A signal fires when **all three** conditions hold on the same bar:

1. **Cloud breakout** — `Close > max(Senkou Span A, Senkou Span B)` with a
   fresh cross-up within the last `breakout_lookback` bars.
2. **224-MA confirmation** — close is above the 224-day MA *and* either
   has settled above it for `ma_settle_bars` bars or freshly crossed up
   within the lookback window.
3. **BB pullback** — close is near the Bollinger middle band or lower band
   (within `pullback_band_tolerance`), filtering out overextended chases.

### Risk management (hard-coded)

- **Stop-loss = OPEN price of the breakout candle.** If a future bar's low
  breaches that level, the position exits at the stop on that bar.
- Position sizing risks `risk_per_trade` (default 2%) of equity per trade.
- Take-profit at `take_profit_r * R` (default 3R). Time stop at
  `max_holding_bars` (default 60).

All thresholds live in `ichimoku_scanner/config.py`.

## Install

```bash
pip install -r requirements.txt
```

## CLI

```bash
# Find recent signals
python -m ichimoku_scanner.cli scan AAPL MSFT NVDA --period 3y --latest-only

# Backtest a list
python -m ichimoku_scanner.cli backtest --symbols-file symbols.txt --period 5y \
    --out trades.csv

# Scan + backtest
python -m ichimoku_scanner.cli pipeline --symbols-file symbols.txt --period 5y
```

## Programmatic use

```python
from ichimoku_scanner.data import fetch_universe
from ichimoku_scanner.scanner import scan_universe, signals_to_frame
from ichimoku_scanner.backtest import backtest_universe, summarize

frames = fetch_universe(["AAPL", "MSFT"], period="5y")
print(signals_to_frame(scan_universe(frames)))

trades = [t for ts in backtest_universe(frames).values() for t in ts]
print(summarize(trades))
```

## Tests

```bash
pytest tests/
```

The smoke tests use a synthetic OHLC series, so they run without network.

## Layout

```
ichimoku_scanner/
  config.py        # parameters (Ichimoku, scanner, backtest)
  indicators.py    # Ichimoku / 224-MA / Bollinger Bands
  scanner.py       # signal logic (3-condition setup)
  backtest.py      # event-driven backtester w/ breakout-open stop
  data.py          # yfinance fetch + parquet cache
  cli.py           # `python -m ichimoku_scanner.cli ...`
tests/
  test_smoke.py    # offline end-to-end check
```
