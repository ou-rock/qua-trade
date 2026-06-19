# Simulation Acceptance Input Spec

This sample is a deterministic local acceptance run for `qua-trade`.
It proves that a standard simulation JSON can move real normalized market data through the production CLI and produce replayable outputs.

## Command

```bash
PYTHONPATH=src python3 -m qua_trade.cli run-simulation --config docs/quant_trading_acceptance/simulation_config.example.json
```

The CLI writes:

```text
docs/quant_trading_acceptance/simulation_runs/latest/metrics.json
docs/quant_trading_acceptance/simulation_runs/latest/trades.csv
docs/quant_trading_acceptance/simulation_runs/latest/equity_curve.csv
```

## HTTP Candidate Acceptance

An external candidate can be validated without importing its code when it exposes:

```text
GET /health
POST /simulations/run
```

The candidate `GET /health` response must include `status: ok` and capability `simulation.run`.

Run:

```bash
PYTHONPATH=src python3 -m qua_trade.cli accept-simulation-http --target http://127.0.0.1:8000 --config docs/quant_trading_acceptance/simulation_config.example.json
```

The HTTP suite posts the standard simulation config to `/simulations/run` and validates inline `metrics`, `trades`, and `equity_curve` artifacts in the candidate response.

## Real Data Fixture

The checked-in CSV is a real Yahoo daily-bar dataset for the configured acceptance symbols. It is still not a market-data entitlement substitute, and the sample output must not be treated as investment performance evidence.

```text
path: data/quant_trading_acceptance/us_daily_2021_2024/us_daily_2021_2024.csv
source: Yahoo chart API
symbols: SPY, QQQ, AAPL, MSFT
range: 2021-01-04 through 2024-12-31
rows: 4020
columns: date, symbol, open, high, low, close, adjusted_close, volume, source
```

Each configured symbol has 1005 daily rows spanning 2021-01-04 through 2024-12-31.

## Provenance

Generation command:

```bash
python3 prototypes/download_us_market_data_stooq.py --source yahoo --start 2021-01-04 --end 2024-12-31 --symbols SPY,QQQ,AAPL,MSFT --out-dir data/quant_trading_acceptance/us_daily_2021_2024
```

Source URLs and hashes are recorded in:

```text
data/quant_trading_acceptance/us_daily_2021_2024/manifest.json
```
