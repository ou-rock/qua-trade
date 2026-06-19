from __future__ import annotations

import csv
import datetime as dt
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from qua_trade.contracts.simulation import ErrorCode, SimulationConfig


REQUIRED_COLUMNS = {"date", "symbol", "open", "high", "low", "close", "volume"}


class SimulationRunError(Exception):
    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SimulationRun:
    output_dir: Path
    metrics: dict[str, Any]
    trades: list[dict[str, Any]]
    equity_curve: list[dict[str, Any]]


def load_config(path: Path) -> SimulationConfig:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SimulationRunError(ErrorCode.INVALID_CONFIG, f"config file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SimulationRunError(ErrorCode.INVALID_CONFIG, f"config is not valid JSON: {exc}") from exc

    try:
        return SimulationConfig.model_validate(payload)
    except ValidationError as exc:
        raise SimulationRunError(ErrorCode.INVALID_CONFIG, exc.errors()[0]["msg"]) from exc


def run_from_config_path(config_path: Path, output_dir_override: Path | None = None) -> SimulationRun:
    config = load_config(config_path)
    output_dir = output_dir_override or Path(config.output.dir)
    return run_simulation(config, output_dir)


def run_simulation(config: SimulationConfig, output_dir: Path) -> SimulationRun:
    settings = resolve_strategy(config)
    grouped = load_bars(
        Path(config.data.path),
        set(config.data.symbols),
        config.data.start_date,
        config.data.end_date,
    )
    add_indicators(grouped, settings["short_window"], settings["long_window"])
    dates = validate_complete_date_grid(grouped)

    cash = float(config.portfolio.initial_cash)
    positions = {symbol: 0 for symbol in config.data.symbols}
    cost_rate = (config.costs.commission_bps + config.costs.slippage_bps) / 10000.0
    equity_curve: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []
    max_position_pct_observed = 0.0

    for date in dates:
        bars = {symbol: rows_by_date(grouped[symbol])[date] for symbol in config.data.symbols}
        open_value = cash + sum(positions[symbol] * bars[symbol]["open"] for symbol in config.data.symbols)

        active_symbols = [
            symbol
            for symbol in config.data.symbols
            if signal_for_previous_day(grouped[symbol], date)
        ]
        target_weights: dict[str, float] = {}
        if active_symbols:
            equal_weight = min(config.portfolio.max_position_pct, 1.0 / len(active_symbols))
            target_weights = {symbol: equal_weight for symbol in active_symbols}

        desired_shares = {
            symbol: int((open_value * target_weights.get(symbol, 0.0)) // bars[symbol]["open"])
            for symbol in config.data.symbols
        }

        for symbol in config.data.symbols:
            shares_to_sell = positions[symbol] - desired_shares[symbol]
            if shares_to_sell <= 0:
                continue
            notional = shares_to_sell * bars[symbol]["open"]
            cost = notional * cost_rate
            positions[symbol] -= shares_to_sell
            cash += notional - cost
            trades.append(make_trade(date, symbol, "sell", shares_to_sell, bars[symbol]["open"], cost))

        for symbol in config.data.symbols:
            shares_to_buy = desired_shares[symbol] - positions[symbol]
            if shares_to_buy <= 0:
                continue
            max_affordable = int(cash // (bars[symbol]["open"] * (1.0 + cost_rate)))
            shares_to_buy = min(shares_to_buy, max_affordable)
            if shares_to_buy <= 0:
                continue
            notional = shares_to_buy * bars[symbol]["open"]
            cost = notional * cost_rate
            positions[symbol] += shares_to_buy
            cash -= notional + cost
            trades.append(make_trade(date, symbol, "buy", shares_to_buy, bars[symbol]["open"], cost))

        close_values = {symbol: positions[symbol] * bars[symbol]["close"] for symbol in config.data.symbols}
        close_value = cash + sum(close_values.values())
        if close_value > 0:
            max_position_pct_observed = max(
                max_position_pct_observed,
                max(value / close_value for value in close_values.values()),
            )
        equity_curve.append(
            {
                "date": date,
                "equity": round(close_value, 2),
                "cash": round(cash, 2),
                "active_positions": sum(1 for shares in positions.values() if shares > 0),
            }
        )

    if not equity_curve:
        raise SimulationRunError(ErrorCode.DATA_MISSING, "no bars in requested date range")

    metrics = calculate_metrics(config, equity_curve, trades, max_position_pct_observed)
    write_outputs(output_dir, metrics, trades, equity_curve)
    return SimulationRun(output_dir=output_dir, metrics=metrics, trades=trades, equity_curve=equity_curve)


def resolve_strategy(config: SimulationConfig) -> dict[str, int]:
    if config.strategy.type != "sma_crossover":
        raise SimulationRunError(
            ErrorCode.UNSUPPORTED_STRATEGY,
            f"unsupported strategy.type: {config.strategy.type}",
        )
    if config.execution.signal_timing != "previous_close" or config.execution.fill_price != "next_open":
        raise SimulationRunError(
            ErrorCode.LOOKAHEAD_RISK,
            "only previous_close signals with next_open fills are supported",
        )

    short_window = config.strategy.short_window or config.strategy.parameters.get("short_window", 20)
    long_window = config.strategy.long_window or config.strategy.parameters.get("long_window", 60)
    try:
        short_window = int(short_window)
        long_window = int(long_window)
    except (TypeError, ValueError) as exc:
        raise SimulationRunError(ErrorCode.INVALID_CONFIG, "strategy windows must be integers") from exc

    if short_window <= 0 or long_window <= 0 or short_window >= long_window:
        raise SimulationRunError(ErrorCode.INVALID_CONFIG, "require 0 < short_window < long_window")
    return {"short_window": short_window, "long_window": long_window}


def load_bars(path: Path, symbols: set[str], start_date: str, end_date: str) -> dict[str, list[dict[str, Any]]]:
    try:
        fh = path.open("r", encoding="utf-8", newline="")
    except FileNotFoundError as exc:
        raise SimulationRunError(ErrorCode.DATA_NOT_FOUND, f"data file not found: {path}") from exc

    with fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not REQUIRED_COLUMNS.issubset(set(reader.fieldnames)):
            raise SimulationRunError(
                ErrorCode.DATA_INVALID,
                f"missing required market data columns: {sorted(REQUIRED_COLUMNS)}",
            )
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        seen: set[tuple[str, str]] = set()
        for row in reader:
            symbol = (row.get("symbol") or "").strip().upper()
            date = row.get("date") or ""
            if symbol not in symbols:
                continue
            if date < start_date or date > end_date:
                continue
            key = (symbol, date)
            if key in seen:
                raise SimulationRunError(ErrorCode.DATA_INVALID, f"duplicate market data row: {symbol} {date}")
            seen.add(key)
            grouped[symbol].append(parse_bar(row, symbol, date))

    missing_symbols = sorted(symbols - set(grouped))
    if missing_symbols:
        raise SimulationRunError(ErrorCode.DATA_MISSING, f"no data found for symbols: {', '.join(missing_symbols)}")

    for rows in grouped.values():
        rows.sort(key=lambda item: item["date"])
    return {symbol: grouped[symbol] for symbol in sorted(grouped)}


def parse_bar(row: dict[str, str], symbol: str, date: str) -> dict[str, Any]:
    try:
        dt.date.fromisoformat(date)
        bar = {
            "date": date,
            "symbol": symbol,
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": int(float(row["volume"])),
        }
    except (TypeError, ValueError) as exc:
        raise SimulationRunError(ErrorCode.DATA_INVALID, f"{symbol} {date}: invalid market data value") from exc

    if min(bar["open"], bar["high"], bar["low"], bar["close"]) <= 0:
        raise SimulationRunError(ErrorCode.DATA_INVALID, f"{symbol} {date}: non-positive OHLC")
    if bar["low"] > min(bar["open"], bar["close"]) or bar["high"] < max(bar["open"], bar["close"]):
        raise SimulationRunError(ErrorCode.DATA_INVALID, f"{symbol} {date}: inconsistent OHLC")
    if bar["volume"] < 0:
        raise SimulationRunError(ErrorCode.DATA_INVALID, f"{symbol} {date}: negative volume")
    return bar


def validate_complete_date_grid(grouped: dict[str, list[dict[str, Any]]]) -> list[str]:
    dates_by_symbol = {symbol: {row["date"] for row in rows} for symbol, rows in grouped.items()}
    all_dates = sorted(set().union(*dates_by_symbol.values()))
    for symbol, dates in dates_by_symbol.items():
        missing = sorted(set(all_dates) - dates)
        if missing:
            raise SimulationRunError(
                ErrorCode.DATA_MISSING,
                f"{symbol} missing market data for dates: {', '.join(missing[:5])}",
            )
    return all_dates


def rows_by_date(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {row["date"]: row for row in rows}


def add_indicators(grouped: dict[str, list[dict[str, Any]]], short_window: int, long_window: int) -> None:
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


def signal_for_previous_day(rows: list[dict[str, Any]], date: str) -> bool:
    for idx, row in enumerate(rows):
        if row["date"] != date:
            continue
        previous_idx = idx - 1
        if previous_idx < 0:
            return False
        previous = rows[previous_idx]
        return (
            previous["sma_short"] is not None
            and previous["sma_long"] is not None
            and previous["sma_short"] > previous["sma_long"]
        )
    return False


def make_trade(date: str, symbol: str, side: str, shares: int, price: float, cost: float) -> dict[str, Any]:
    return {
        "date": date,
        "symbol": symbol,
        "side": side,
        "shares": shares,
        "price": round(price, 6),
        "notional": round(shares * price, 2),
        "cost": round(cost, 4),
    }


def calculate_metrics(
    config: SimulationConfig,
    equity_curve: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    max_position_pct_observed: float,
) -> dict[str, Any]:
    equities = [float(row["equity"]) for row in equity_curve]
    returns = [equities[i] / equities[i - 1] - 1 for i in range(1, len(equities)) if equities[i - 1] > 0]
    peak = equities[0]
    max_drawdown = 0.0
    for equity in equities:
        peak = max(peak, equity)
        max_drawdown = min(max_drawdown, equity / peak - 1)

    start = dt.date.fromisoformat(equity_curve[0]["date"])
    end = dt.date.fromisoformat(equity_curve[-1]["date"])
    years = max((end - start).days / 365.25, 1e-9)
    total_return = equities[-1] / equities[0] - 1
    cagr = (equities[-1] / equities[0]) ** (1 / years) - 1
    if len(returns) > 1:
        daily_mean = sum(returns) / len(returns)
        variance = sum((item - daily_mean) ** 2 for item in returns) / (len(returns) - 1)
        daily_vol = math.sqrt(variance)
        sharpe = daily_mean / daily_vol * math.sqrt(252) if daily_vol > 0 else 0.0
    else:
        sharpe = 0.0

    return {
        "request_id": config.request_id or "",
        "strategy": config.strategy.type,
        "start_date": equity_curve[0]["date"],
        "end_date": equity_curve[-1]["date"],
        "symbols": config.data.symbols,
        "initial_cash": round(config.portfolio.initial_cash, 2),
        "final_equity": round(equities[-1], 2),
        "total_return": round(total_return, 6),
        "cagr": round(cagr, 6),
        "max_drawdown": round(max_drawdown, 6),
        "annualized_sharpe": round(sharpe, 4),
        "trades": len(trades),
        "commission_bps": config.costs.commission_bps,
        "slippage_bps": config.costs.slippage_bps,
        "max_position_pct_observed": round(max_position_pct_observed, 6),
    }


def write_outputs(
    output_dir: Path,
    metrics: dict[str, Any],
    trades: list[dict[str, Any]],
    equity_curve: list[dict[str, Any]],
) -> None:
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        write_csv(output_dir / "equity_curve.csv", equity_curve, ["date", "equity", "cash", "active_positions"])
        write_csv(output_dir / "trades.csv", trades, ["date", "symbol", "side", "shares", "price", "notional", "cost"])
        (output_dir / "metrics.json").write_text(
            json.dumps(metrics, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise SimulationRunError(ErrorCode.OUTPUT_WRITE_FAILED, f"could not write outputs: {exc}") from exc


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
