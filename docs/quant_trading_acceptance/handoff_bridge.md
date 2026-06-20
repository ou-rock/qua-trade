# Handoff Protocol Bridge

`qua-trade` talks to handoff-protocol through an HTTP-only adapter boundary. It does not import handoff-protocol modules and does not read handoff-protocol caches.

Required adapter surface:

```text
GET  /health
POST /evaluate
POST /simulate-dialog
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

## Dialog Engine Bridge (`/simulate-dialog`)

The shim also wraps handoff-protocol's `conversation_simulator.py` so qua-trade can run any of its dialog engines (codex/claude/kiro/gemini/hermes/pydantic-claude) as a black-box and embed the resulting Lynch schema 2.0 payload in `AcceptanceVerdict.lynch_session_payload`.

Request body (POST `/simulate-dialog`):

```json
{
  "engine": "codex",
  "turns": 1,
  "label": "qua-trade-probe",
  "codex_timeout": 420,
  "codex_command": "codex exec --ephemeral --cd /Users/pedan/.kiro/skills --sandbox read-only -",
  "extra_flags": []
}
```

Response:

```json
{
  "status": "ok",
  "engine": "codex",
  "run_dir": ".../sim-runs/<ts>-qua-trade-probe",
  "valid_turns": 1,
  "invalid_turns": 0,
  "elapsed": "55.2s",
  "latest_payload": { "schema_version": "2.0", "session": {...}, ... }
}
```

The shim shells out to `<handoff-root>/harness/simulator/conversation_simulator.py run` with the given engine flags, then parses the highest-numbered `turn-NNNN.payload.yaml` from the resulting `sim-runs/<ts>-<label>/` directory and returns it as JSON. Use `--simulator-cwd` on the shim to override the working directory (defaults to handoff-root's grandparent, i.e. the skills root).

## Sim-Run Ingest (multi-turn)

For multi-turn campaigns (e.g. 100-turn release-gate runs) the `/simulate-dialog` round-trip returns only the latest payload. The `ingest-sim-run` subcommand walks an entire `sim-runs/<ts>-<label>/` directory and produces one `AcceptanceVerdict` per turn:

```bash
PYTHONPATH=src python3 -m qua_trade.cli ingest-sim-run \
  --run-dir /Users/pedan/.kiro/skills/_shared/handoff-protocol/harness/sim-runs/2026-06-19T23-10-27-qua-trade-100-full \
  --out verdicts.json
```

Per-turn verdict logic:

- **FAIL** — `classification.status != "known"`, or missing `classification.value`.
- **CONDITIONAL** — classified, but either `data_source` is not an `external_*` provider (e.g. `internal_kb`, `llm_inference`) or Lynch L6 was not reached (`current_layer < 6` and `len(confirmed_layers) < 6`).
- **PASS** — verified external `data_source` **and** Lynch L6 complete.

Per-turn scorecard fields:

- `x_data_authenticity`: 1 if `data_source` starts with `external_`, else 0
- `y_decision_quality`: 1 if Lynch L6 complete, else 0
- `z_prediction_vs_actual`: null (reserved for future P7/P8 wiring)

The run-level scorecard is the mean of per-turn values. CLI exit code is 0 unless any turn is FAIL (then 2). Full per-turn payloads (including the raw Lynch schema 2.0 dump in `lynch_session_payload`) go to `--out`; stdout always carries the summary.
