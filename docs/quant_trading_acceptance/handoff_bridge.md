# Handoff Protocol Bridge

`qua-trade` talks to handoff-protocol through an HTTP-only adapter boundary. It does not import handoff-protocol modules and does not read handoff-protocol caches.

Required adapter surface:

```text
GET  /health
POST /evaluate
```

The bridge CLI builds a decision-evaluation request from a simulation-config-shaped JSON and normalized market-data CSV. Use the company-symbol sample for handoff-protocol business-profile classification:

```bash
PYTHONPATH=src python3 -m qua_trade.cli evaluate-handoff \
  --target http://127.0.0.1:8000 \
  --config docs/quant_trading_acceptance/handoff_config.example.json \
  --request-timestamp 2025-01-02T21:30:00Z \
  --data-cutoff-timestamp 2024-12-31T21:00:00Z
```

The payload includes:

```text
request_id
suite=decision
mode
request_timestamp
data_cutoff_timestamp
symbols
market_data
```

`market_data` is grouped by symbol and contains real Yahoo OHLCV rows from:

```text
data/quant_trading_acceptance/us_daily_2021_2024/us_daily_2021_2024.csv
```

`docs/quant_trading_acceptance/handoff_config.example.json` limits the handoff run to AAPL and MSFT, which are operating-company tickers suitable for handoff-protocol business-profile classification. The broader simulation config also includes ETFs for simulation acceptance.

The adapter response is validated before `qua-trade` emits its own verdict. Current checks reject:

- missing or malformed `/evaluate` responses
- evidence timestamps after `data_cutoff_timestamp`
- non-Lynch classification values
- empty classification criteria
- Perplexity evidence above `low` confidence
- EDGAR evidence above `medium` confidence
- `/health` or `/evaluate` timeouts

Focused verification:

```bash
python3 -m pytest tests/test_handoff_bridge.py -q
```

The tests run a local HTTP shim and assert that `qua-trade` posts real Yahoo market-data rows to `/evaluate` before returning a PASS verdict.

## External Adapter

Run the actual handoff-protocol adapter process:

```bash
python3 adapters/handoff_protocol_http_shim.py \
  --host 127.0.0.1 \
  --port 8000 \
  --handoff-root /Users/pedan/.kiro/skills/_shared/handoff-protocol
```

Then run:

```bash
PYTHONPATH=src python3 -m qua_trade.cli evaluate-handoff \
  --target http://127.0.0.1:8000 \
  --config docs/quant_trading_acceptance/handoff_config.example.json \
  --request-timestamp 2025-01-02T21:30:00Z \
  --data-cutoff-timestamp 2024-12-31T21:00:00Z \
  --timeout-sec 120
```

Fresh proof on 2026-06-19 returned:

```json
{"findings": [], "scorecard": {"x_data_authenticity": 1.0, "y_decision_quality": 1.0, "z_prediction_vs_actual": null}, "verdict": "PASS"}
```

The external handoff-protocol run populated:

```text
/Users/pedan/.kiro/cache/business_profile/AAPL.json
/Users/pedan/.kiro/cache/business_profile/MSFT.json
```

Both cached records used `data_source: external_perplexity`, `classification: stalwart`, and `confidence: low`, which satisfies the bridge acceptance rules.
