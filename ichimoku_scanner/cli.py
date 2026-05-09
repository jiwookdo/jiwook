"""Command-line entry point for the scanner & backtester.

Examples:
    python -m ichimoku_scanner.cli scan AAPL MSFT NVDA --period 3y
    python -m ichimoku_scanner.cli backtest AAPL --period 5y
    python -m ichimoku_scanner.cli pipeline --symbols-file symbols.txt
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .backtest import backtest_universe, summarize, trades_to_frame
from .data import fetch_universe
from .scanner import scan_universe, signals_to_frame


def _load_symbols(args) -> list[str]:
    if args.symbols:
        return args.symbols
    if args.symbols_file:
        path = Path(args.symbols_file)
        out: list[str] = []
        for raw in path.read_text().splitlines():
            line = raw.split("#", 1)[0].strip()  # strip inline comments
            if line:
                out.append(line)
        return out
    raise SystemExit("Provide symbols positionally or with --symbols-file")


def cmd_scan(args) -> int:
    symbols = _load_symbols(args)
    frames = fetch_universe(symbols, period=args.period, interval=args.interval)
    signals = scan_universe(frames)
    df = signals_to_frame(signals)
    if df.empty:
        print("No signals.")
        return 0
    if args.latest_only:
        df = df.sort_values("date").groupby("symbol").tail(1)
    print(df.to_string(index=False))
    if args.out:
        df.to_csv(args.out, index=False)
        print(f"\nSaved {len(df)} signals to {args.out}")
    return 0


def cmd_backtest(args) -> int:
    symbols = _load_symbols(args)
    frames = fetch_universe(symbols, period=args.period, interval=args.interval)
    by_symbol = backtest_universe(frames)
    all_trades = [t for trades in by_symbol.values() for t in trades]
    df = trades_to_frame(all_trades)

    if df.empty:
        print("No trades generated.")
        return 0

    print("=== Trades ===")
    print(df.to_string(index=False))
    print("\n=== Summary ===")
    print(json.dumps(summarize(all_trades), indent=2, default=str))

    if args.out:
        df.to_csv(args.out, index=False)
        print(f"\nSaved {len(df)} trades to {args.out}")
    return 0


def cmd_pipeline(args) -> int:
    """Scan + backtest in one shot, printing both reports."""
    rc = cmd_scan(args)
    if rc != 0:
        return rc
    print()
    return cmd_backtest(args)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ichimoku-scanner")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("symbols", nargs="*", help="Tickers (e.g. AAPL MSFT)")
        sp.add_argument("--symbols-file", help="Newline-delimited tickers file")
        sp.add_argument("--period", default="5y", help="yfinance period (e.g. 1y, 5y, max)")
        sp.add_argument("--interval", default="1d", help="bar interval")
        sp.add_argument("--out", help="CSV output path")

    sp_scan = sub.add_parser("scan", help="Find current/recent signals")
    common(sp_scan)
    sp_scan.add_argument("--latest-only", action="store_true",
                         help="Keep only the most recent signal per symbol")
    sp_scan.set_defaults(func=cmd_scan)

    sp_bt = sub.add_parser("backtest", help="Backtest the strategy")
    common(sp_bt)
    sp_bt.set_defaults(func=cmd_backtest)

    sp_pl = sub.add_parser("pipeline", help="Scan + backtest end-to-end")
    common(sp_pl)
    sp_pl.add_argument("--latest-only", action="store_true")
    sp_pl.set_defaults(func=cmd_pipeline)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
