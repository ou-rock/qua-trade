# Qua Trade Simulation Acceptance Report

Date: 2026-06-19

Verdict: **Accepted for the real-data, HTTP black-box simulation, and handoff-protocol channel tranche.**

This verdict means `qua-trade` now has a runnable local reference simulation surface over a source-tracked Yahoo daily-bar dataset covering `2021-01-04` through `2024-12-31` for SPY, QQQ, AAPL, and MSFT, plus a production HTTP black-box candidate suite for `/simulations/run`, and an HTTP-only handoff-protocol adapter path that has been exercised against the real external handoff-protocol checkout for AAPL/MSFT.

No real trades are placed. No brokerage or live-market connection is used. The sample output must not be interpreted as investment performance evidence.

## Reproducible Evidence

Run from the repository root:

```bash
python3 -m pytest
PYTHONPATH=src python3 -m qua_trade.cli run-simulation --config docs/quant_trading_acceptance/simulation_config.example.json
PYTHONPATH=src python3 -m qua_trade.cli accept-simulation-http --target http://127.0.0.1:8000 --config docs/quant_trading_acceptance/simulation_config.example.json
PYTHONPATH=src python3 -m qua_trade.contracts.jsonschema
python3 -m pytest tests/test_handoff_bridge.py -q
python3 -m pytest tests/test_handoff_protocol_adapter.py -q
```

Observed local results:

| Command | Result |
|---|---|
| `python3 -m pytest` | Pass: 29 tests passed |
| `python3 -m pytest tests/test_http_candidate_suite.py -q` | Pass: 3 HTTP black-box simulation tests passed |
| `python3 -m pytest tests/test_handoff_bridge.py -q` | Pass: 4 handoff bridge tests passed; local shim receives real Yahoo rows through `/evaluate` |
| `python3 -m pytest tests/test_handoff_protocol_adapter.py -q` | Pass: standalone adapter subprocess imports a handoff-protocol module and receives real Yahoo rows through HTTP |
| Real handoff-protocol adapter run | Pass: `evaluate-handoff` against `/Users/pedan/.kiro/skills/_shared/handoff-protocol` returned `verdict=PASS`; AAPL/MSFT business-profile caches were populated under `/Users/pedan/.kiro/cache/business_profile/` |
| `PYTHONPATH=src python3 -m qua_trade.cli run-simulation --config docs/quant_trading_acceptance/simulation_config.example.json` | Pass: writes `metrics.json`, `trades.csv`, and `equity_curve.csv`; `final_equity` in the full-window sample run is `100946.51` |
| `PYTHONPATH=src python3 -m qua_trade.contracts.jsonschema` | Pass: exports 13 JSON schema files to `docs/contracts/` |

## Deliverable Map

| Requirement | Evidence | Status |
|---|---|---|
| Simulation request JSON schema | `docs/contracts/simulation_config.schema.json`, `src/qua_trade/contracts/simulation.py` | Pass |
| Sample simulation request JSON | `docs/quant_trading_acceptance/simulation_config.example.json` | Pass |
| Historical market data | `data/quant_trading_acceptance/us_daily_2021_2024/us_daily_2021_2024.csv`, `manifest.json` | Pass for configured symbols: 4020 combined rows, 1005 rows per symbol, Yahoo source URLs and hashes recorded |
| Data schema | `docs/contracts/market_data_row.schema.json`, `src/qua_trade/contracts/market_data.py` | Pass |
| Executable entrypoint | `PYTHONPATH=src python3 -m qua_trade.cli run-simulation --config ...` | Pass |
| Output schemas | `docs/contracts/metrics.schema.json`, `trade_row.schema.json`, `equity_curve_row.schema.json` | Pass |
| Sample output | `docs/quant_trading_acceptance/simulation_runs/latest/` | Pass |
| Error codes and exceptions | `ErrorCode` in `src/qua_trade/contracts/simulation.py`, tests in `tests/test_simulation_acceptance.py` | Pass for local SIM cases |
| External candidate HTTP suite | `src/qua_trade/suites/simulation/http_suite.py`, `qua-trade accept-simulation-http`, `tests/test_http_candidate_suite.py` | Pass |
| Handoff-protocol bridge | `src/qua_trade/suites/decision/handoff_bridge.py`, `qua-trade evaluate-handoff`, `tests/test_handoff_bridge.py`, `docs/quant_trading_acceptance/handoff_bridge.md` | Pass for the `qua-trade` side against a local HTTP shim |
| External handoff-protocol adapter | `adapters/handoff_protocol_http_shim.py`, `docs/quant_trading_acceptance/handoff_config.example.json`, `tests/test_handoff_protocol_adapter.py` | Pass against the actual external handoff-protocol checkout for AAPL/MSFT |
| Handoff bridge schemas | `docs/contracts/decision_evaluate_request.schema.json`, `decision_evaluate_response.schema.json`, `acceptance_verdict.schema.json` | Pass |
| Version information | `pyproject.toml` package version exists | Partial: engine/data version is not yet emitted in `metrics.json` |
| Audit log | Not part of the local simulation output | Partial: audit schema exists, but run-level audit log is not emitted |

## Acceptance Case Map

| Case | Evidence | Status |
|---|---|---|
| SIM-001 sample JSON runs full simulation | `test_run_simulation_from_standard_json_writes_required_outputs` and sample CLI command | Pass |
| SIM-002 missing `data.path` | `test_invalid_config_missing_data_path_returns_invalid_config` | Pass |
| SIM-003 symbol with no data | `test_missing_symbol_returns_data_missing` | Pass |
| SIM-004 negative price | `test_negative_market_price_returns_data_invalid` | Pass |
| SIM-005 repeated run reproducibility | `test_repeated_runs_are_reproducible` | Pass |
| SIM-006 higher fees/slippage do not improve result | `test_higher_costs_do_not_improve_final_equity` | Pass |
| SIM-007 lower position cap reduces observed exposure | `test_lower_position_limit_reduces_observed_exposure` | Pass |
| SIM-008 shorter date range changes output range | `test_shorter_date_range_changes_output_range` | Pass |
| SIM-009 unsupported strategy | `test_unsupported_strategy_returns_unsupported_strategy` | Pass |
| SIM-010 unwritable output directory | `test_output_dir_under_file_returns_output_write_failed` | Pass |

## Correctness Notes

- Signal timing is constrained to `previous_close` and fills are constrained to `next_open`, which avoids the obvious daily-bar lookahead failure mode for this reference strategy.
- The simulator applies commission and slippage bps to every trade and tests that larger costs do not improve fixture results.
- The simulator sizes integer shares and enforces available cash, so the local reference path does not require an unbounded negative cash balance.
- Output files are deterministic for the same input config and fixture data.
- The sample data source is labeled `yahoo`; the manifest records source URLs, symbol coverage, date range, row counts, and the checked-in CSV hash.
- The HTTP black-box suite posts the standard simulation config to a candidate `/simulations/run` endpoint, validates inline `metrics`, `trades`, and `equity_curve` artifacts, and fails candidates whose output does not match the request contract.
- The handoff bridge is HTTP-only. It validates `/health`, posts real Yahoo market-data rows to `/evaluate`, fails timeouts before assertions, and rejects evidence whose filing or publish timestamp exceeds `data_cutoff_timestamp`.
- The external adapter lives outside `src/qua_trade`, imports handoff-protocol internals there, and exposes only `/health` and `/evaluate` back to `qua-trade`.

## Residual Risks

These are residual hardening items, not blockers for the requested real-data plus HTTP-suite tranche:

1. Emit run-level engine/data/schema version metadata in `metrics.json` or a sidecar audit file.
2. Add explicit adjustment-basis/corporate-action handling before using split/dividend-sensitive real-data acceptance beyond the current Yahoo adjusted-close fixture.
3. Expand the HTTP suite to cover every negative SIM case against a remote candidate, not only the local mock candidate paths covered by current tests.
4. Package or supervise the external adapter as a long-running local service if repeated manual handoff runs are needed; current proof starts it as a foreground process.

## Final Verdict

`qua-trade` is **accepted** for the requested real-data, HTTP black-box simulation, and handoff-protocol channel tranche. The repo now has full configured-symbol 2021-2024 Yahoo daily data coverage/provenance, reproducible local simulation outputs, production HTTP black-box candidate validation evidence, and an HTTP-only `evaluate-handoff` channel that has passed against the actual external handoff-protocol checkout.
