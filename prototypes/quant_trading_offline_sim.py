#!/usr/bin/env python3
"""Offline simulation over normalized daily OHLCV data.

The default strategy is deliberately simple: long symbols whose previous-day
20-day SMA is above their previous-day 60-day SMA. Trades are executed at the
next session open, which keeps the sample free of obvious lookahead.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


REQUIRED_COLUMNS = {"date", "symbol", "open", "high", "low", "close", "volume"}
DEFAULT_DATA = "data/quant_trading_acceptance/us_daily_2021_2024/us_daily_2021_2024.csv"
DEFAULT_OUT_DIR = "docs/quant_trading_acceptance/simulation_runs/latest"
DEFAULT_SYMBOLS = ["SPY", "QQQ", "AAPL", "MSFT", "AMZN", "NVDA", "TSLA", "JPM", "XOM", "UNH"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an offline daily-bar trading simulation.")
    parser.add_argument(
        "--config",
        help="Simulation request JSON. CLI arguments override values in this file.",
    )
    parser.add_argument(
        "--data",
        default=None,
        help="Normalized combined CSV path.",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Directory for equity curve, trades, and metrics.",
    )
    parser.add_argument("--start-date", default=None)
    parser.add_argument("--end-date", default=None)
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols.")
    parser.add_argument("--initial-cash", type=float, default=None)
    parser.add_argument("--short-window", type=int, default=None)
    parser.add_argument("--long-window", type=int, default=None)
    parser.add_argument("--commission-bps", type=float, default=None)
    parser.add_argument("--slippage-bps", type=float, default=None)
    parser.add_argument("--max-position-pct", type=float, default=None)
    raw_args = parser.parse_args()
    return resolve_args(raw_args)


def resolve_args(raw_args: argparse.Namespace) -> argparse.Namespace:
    config = load_config(raw_args.config) if raw_args.config else {}

    resolved = argparse.Namespace(
        config=raw_args.config,
        data=get_nested(config, ["data", "path"], DEFAULT_DATA),
        out_dir=get_nested(config, ["output", "dir"], DEFAULT_OUT_DIR),
        start_date=get_nested(config, ["data", "start_date"], None),
        end_date=get_nested(config, ["data", "end_date"], None),
        symbols=get_nested(config, ["data", "symbols"], DEFAULT_SYMBOLS),
        initial_cash=get_nested(config, ["portfolio", "initial_cash"], 100000.0),
        max_position_pct=get_nested(config, ["portfolio", "max_position_pct"], 0.20),
        short_window=get_nested(config, ["strategy", "short_window"], 20),
        long_window=get_nested(config, ["strategy", "long_window"], 60),
        commission_bps=get_nested(config, ["costs", "commission_bps"], 1.0),
        slippage_bps=get_nested(config, ["costs", "slippage_bps"], 5.0),
        strategy_type=get_nested(config, ["strategy", "type"], "sma_crossover"),
        fill_price=get_nested(config, ["execution", "fill_price"], "next_open"),
        signal_timing=get_nested(config, ["execution", "signal_timing"], "previous_close"),
    )

    for name in (
        "data",
        "out_dir",
        "start_date",
        "end_date",
        "initial_cash",
        "short_window",
        "long_window",
        "commission_bps",
        "slippage_bps",
        "max_position_pct",
    ):
        value = getattr(raw_args, name)
        if value is not None:
            setattr(resolved, name, value)

    if raw_args.symbols is not None:
        resolved.symbols = parse_symbols(raw_args.symbols)
    else:
        resolved.symbols = parse_symbols(resolved.symbols)

    validate_config(resolved)
    return resolved


def load_config(path: str) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_nested(config: dict[str, Any], path: list[str], default: Any) -> Any:
    current: Any = config
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]
    return current


def parse_symbols(value: str | list[str]) -> list[str]:
    if isinstance(value, str):
        symbols = [item.strip().upper() for item in value.split(",") if item.strip()]
    else:
        symbols = [str(item).strip().upper() for item in value if str(item).strip()]
    if not symbols:
        raise ValueError("symbols must not be empty")
    return symbols


def validate_config(args: argparse.Namespace) -> None:
    if args.strategy_type != "sma_crossover":
        raise ValueError("Only strategy.type='sma_crossover' is supported by this simulator.")
    if args.signal_timing != "previous_close":
        raise ValueError("Only execution.signal_timing='previous_close' is supported.")
    if args.fill_price != "next_open":
        raise ValueError("Only execution.fill_price='next_open' is supported.")
    if args.initial_cash <= 0:
        raise ValueError("portfolio.initial_cash must be > 0")
    if not 0 < args.max_position_pct <= 1:
        raise ValueError("portfolio.max_position_pct must be in (0, 1]")
    if args.commission_bps < 0 or args.slippage_bps < 0:
        raise ValueError("costs must be non-negative")
    if args.start_date:
        dt.date.fromisoformat(args.start_date)
    if args.end_date:
        dt.date.fromisoformat(args.end_date)


def load_bars(
    path: Path,
    symbols: set[str],
    start_date: str | None,
    end_date: str | None,
) -> dict[str, list[dict[str, Any]]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(set(reader.fieldnames)):
            raise ValueError(f"missing required columns in {path}: {reader.fieldnames}")

        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in reader:
            symbol = row["symbol"].upper()
            date = row["date"]
            if symbol not in symbols:
                continue
            if start_date and date < start_date:
                continue
            if end_date and date > end_date:
                continue
            bar = {
                "date": date,
                "symbol": symbol,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(float(row["volume"])),
            }
            validate_bar(bar)
            grouped[bar["symbol"]].append(bar)

    for symbol, rows in grouped.items():
        rows.sort(key=lambda item: item["date"])
        seen = set()
        for row in rows:
            if row["date"] in seen:
                raise ValueError(f"{symbol}: duplicate date {row['date']}")
            seen.add(row["date"])

    missing_symbols = sorted(symbols - set(grouped))
    if missing_symbols:
        raise ValueError(f"no data found for symbols: {', '.join(missing_symbols)}")
    return dict(grouped)


def validate_bar(bar: dict[str, Any]) -> None:
    if min(bar["open"], bar["high"], bar["low"], bar["close"]) <= 0:
        raise ValueError(f"{bar['symbol']} {bar['date']}: non-positive OHLC")
    if bar["low"] > min(bar["open"], bar["close"]):
        raise ValueError(f"{bar['symbol']} {bar['date']}: low exceeds open/close")
    if bar["high"] < max(bar["open"], bar["close"]):
        raise ValueError(f"{bar['symbol']} {bar['date']}: high below open/close")
    if bar["volume"] < 0:
        raise ValueError(f"{bar['symbol']} {bar['date']}: negative volume")


def add_indicators(grouped: dict[str, list[dict[str, Any]]], short_window: int, long_window: int) -> None:
    if short_window <= 0 or long_window <= 0 or short_window >= long_window:
        raise ValueError("Require 0 < short_window < long_window.")

    for rows in grouped.values():
        closes: list[float] = []
        for row in rows:
            closes.append(row["close"])
            row["sma_short"] = mean_tail(closes, short_window)
            row["sma_long"] = mean_tail(closes, long_window)


def mean_tail(values: list[float], window: int) -> float | None:
    if len(values) < window:
        return None
    return sum(values[-window:]) / window


def build_date_index(grouped: dict[str, list[dict[str, Any]]]) -> tuple[list[str], dict[tuple[str, str], int]]:
    dates = sorted({row["date"] for rows in grouped.values() for row in rows})
    index: dict[tuple[str, str], int] = {}
    for symbol, rows in grouped.items():
        for idx, row in enumerate(rows):
            index[(symbol, row["date"])] = idx
    return dates, index


def signal_for_previous_day(rows: list[dict[str, Any]], current_idx: int) -> bool:
    previous_idx = current_idx - 1
    if previous_idx < 0:
        return False
    previous = rows[previous_idx]
    return (
        previous["sma_short"] is not None
        and previous["sma_long"] is not None
        and previous["sma_short"] > previous["sma_long"]
    )


def run_simulation(args: argparse.Namespace) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    grouped = load_bars(Path(args.data), set(args.symbols), args.start_date, args.end_date)
    add_indicators(grouped, args.short_window, args.long_window)
    dates, index = build_date_index(grouped)

    cash = float(args.initial_cash)
    positions = {symbol: 0.0 for symbol in grouped}
    cost_rate = (args.commission_bps + args.slippage_bps) / 10000.0
    equity_curve: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []

    for date in dates:
        tradable: dict[str, dict[str, Any]] = {}
        for symbol, rows in grouped.items():
            idx = index.get((symbol, date))
            if idx is not None:
                tradable[symbol] = rows[idx]

        if not tradable:
            continue

        open_value = cash + sum(positions[symbol] * bar["open"] for symbol, bar in tradable.items())
        active_symbols = [
            symbol
            for symbol, bar in tradable.items()
            if signal_for_previous_day(grouped[symbol], index[(symbol, date)])
        ]

        target_weights = {}
        if active_symbols:
            equal_weight = min(args.max_position_pct, 1.0 / len(active_symbols))
            target_weights = {symbol: equal_weight for symbol in active_symbols}

        # Sell first to free cash, then buy/rebalance to target.
        desired_shares: dict[str, float] = {}
        for symbol, bar in tradable.items():
            target_notional = open_value * target_weights.get(symbol, 0.0)
            desired_shares[symbol] = target_notional / bar["open"]

        for side in ("sell", "buy"):
            for symbol, bar in tradable.items():
                delta_shares = desired_shares[symbol] - positions[symbol]
                if side == "sell" and delta_shares >= -1e-9:
                    continue
                if side == "buy" and delta_shares <= 1e-9:
                    continue

                notional = abs(delta_shares) * bar["open"]
                cost = notional * cost_rate
                cash -= delta_shares * bar["open"]
                cash -= cost
                positions[symbol] += delta_shares
                trades.append(
                    {
                        "date": date,
                        "symbol": symbol,
                        "side": side,
                        "shares": round(abs(delta_shares), 8),
                        "price": round(bar["open"], 6),
                        "notional": round(notional, 2),
                        "cost": round(cost, 4),
                    }
                )

        close_value = cash + sum(positions[symbol] * bar["close"] for symbol, bar in tradable.items())
        equity_curve.append(
            {
                "date": date,
                "equity": round(close_value, 2),
                "cash": round(cash, 2),
                "active_positions": sum(1 for shares in positions.values() if abs(shares) > 1e-9),
            }
        )

    metrics = calculate_metrics(equity_curve, trades, args)
    return equity_curve, trades, metrics


def calculate_metrics(
    equity_curve: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    args: argparse.Namespace,
) -> dict[str, Any]:
    if len(equity_curve) < 2:
        raise ValueError("not enough equity points for metrics")

    equities = [float(row["equity"]) for row in equity_curve]
    returns = [equities[i] / equities[i - 1] - 1 for i in range(1, len(equities))]
    peak = equities[0]
    max_drawdown = 0.0
    for value in equities:
        peak = max(peak, value)
        drawdown = value / peak - 1
        max_drawdown = min(max_drawdown, drawdown)

    start_date = dt.date.fromisoformat(equity_curve[0]["date"])
    end_date = dt.date.fromisoformat(equity_curve[-1]["date"])
    years = max((end_date - start_date).days / 365.25, 1e-9)
    total_return = equities[-1] / equities[0] - 1
    cagr = (equities[-1] / equities[0]) ** (1 / years) - 1
    daily_mean = sum(returns) / len(returns)
    variance = sum((item - daily_mean) ** 2 for item in returns) / max(len(returns) - 1, 1)
    daily_vol = math.sqrt(variance)
    sharpe = (daily_mean / daily_vol * math.sqrt(252)) if daily_vol > 0 else 0.0

    return {
        "strategy": "sma20_gt_sma60_equal_weight_long_only",
        "config_path": args.config,
        "data_path": args.data,
        "symbols": args.symbols,
        "start_date": equity_curve[0]["date"],
        "end_date": equity_curve[-1]["date"],
        "initial_cash": args.initial_cash,
        "final_equity": round(equities[-1], 2),
        "total_return": round(total_return, 6),
        "cagr": round(cagr, 6),
        "max_drawdown": round(max_drawdown, 6),
        "annualized_sharpe": round(sharpe, 4),
        "trades": len(trades),
        "short_window": args.short_window,
        "long_window": args.long_window,
        "commission_bps": args.commission_bps,
        "slippage_bps": args.slippage_bps,
        "max_position_pct": args.max_position_pct,
    }


def write_outputs(out_dir: Path, equity_curve: list[dict[str, Any]], trades: list[dict[str, Any]], metrics: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    write_rows(out_dir / "equity_curve.csv", equity_curve, ["date", "equity", "cash", "active_positions"])
    write_rows(out_dir / "trades.csv", trades, ["date", "symbol", "side", "shares", "price", "notional", "cost"])
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8")


def write_rows(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    args = parse_args()
    equity_curve, trades, metrics = run_simulation(args)
    write_outputs(Path(args.out_dir), equity_curve, trades, metrics)
    print(json.dumps(metrics, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
