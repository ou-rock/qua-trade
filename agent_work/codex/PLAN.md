# qua-trade - Codex Isolated Plan Workspace

## Codex Execution Notes

- This directory is Codex-owned workspace for plan, notes, and isolated code artifacts.
- Do not import code from `agent_work/codex/code/` into production `src/qua_trade` unless a later explicit merge task requests it.
- Keep cloud-agent work and production source untouched while setting up this workspace.
- Treat the implementation plan below as the source plan for future Codex work unless superseded by a newer user instruction.

---

# qua-trade -- Quant Trading Decision Validation + Historical Simulation Acceptance System Implementation Plan

## Context

`ou-rock/qua-trade` is a new standalone repository that acts as an acceptance judge. It evaluates whether a black-box trading system is good enough for trial operation without accessing the tested system's source code.

The only requirements sources are:

- `docs/requirements/01-quant-trading-decision.md`: retail-level validation methodology using X axis data realism, Y axis signal/decision equity, Z axis prediction vs actual; staged validation from data to backtest to shadow to tiny live probes to scale-up; Go/No-Go gates; decision snapshots and trade logs as the reproducibility backbone; snapshots plus `replayed_from` for replay. References to lynch `warehouse`, `two_axis_scorer`, and `time_machine` are design references only.
- `docs/requirements/02-simulation-integration-requirements.md`: concrete simulation acceptance contract covering deliverables, `simulation_config.json` schema, market data schema and quality checks, executable entrypoint, output schemas, correctness rules, error codes, SIM-001 through SIM-010, and PASS/CONDITIONAL/FAIL criteria.

The four scripts in `prototypes/` are user-written experiments. Productize and absorb them into the new system; do not copy blindly and do not discard their behavior.

## Confirmed Design Decisions

1. Language and dependencies: Python 3.11+, minimal dependencies. Keep acceptance engine and runner core stdlib-friendly for constrained UAT environments. Only add `pydantic` v2 for schema validation and `pytest` for repository tests.
2. v1 scope: cover both contract types. Simulation acceptance suite is the primary Doc2 deliverable. A general HTTP black-box runner also drives decision/order contract suites from Doc1 in the mock/runner style.
3. Reference simulator role: baseline plus differential oracle. It defines the acceptance baseline and cross-checks candidate output on the same config for cost monotonicity, position limits, and reproducibility.

## Hard Constraints

- Standalone project. Do not depend on `lynch-handoff-protocol`; `warehouse`, `two_axis_scorer`, and `time_machine` are design references only, with equivalent implementations inside this repository.
- Interact with the tested system only through black-box HTTP contracts. Never import tested-system code. Rely only on interface schemas.
- Standardize on HTTP. CLI/Docker candidates must be wrapped externally in an HTTP shim. This repository provides `adapters/` docs/examples, but never imports candidate code.

## Financial Correctness Constraints

Severity ordering: false PASS is the most serious risk. C3 is highest consequence, followed by C1 and C4. False FAIL is most likely through C2, so C2 must be solved early enough for the judge to be credible.

### C1 Corporate Actions and Adjustment Consistency

- Market data schema must declare adjustment basis: `adjustment in {none, split_only, split_dividend}`.
- Before differential comparison, both sides must use the same adjustment basis, otherwise return `DATA_INVALID`.
- `checks/data_quality.py` detects overnight jumps. If absolute gap exceeds threshold with no corporate-action marker, flag suspected split/dividend handling failure.
- Scenario: AAPL 1:4 split day. Unadjusted data shows a -75% drop while adjusted data transitions smoothly, causing fills to diverge by multiples.

### C2 Convergence Oracle, Not Zero-Error Endpoint Diff

- Cross-system comparison uses tolerance bands, daily comparison, and first-divergence attribution.
- When a difference is found, trace back to the first trading day where holdings diverge.
- If pre-divergence state is identical and the split comes from cash near a threshold causing one side's order to fill and the other side's order to reject within tolerance, mark as non-malignant divergence and CONDITIONAL.
- Algorithmic logic differences are FAIL.
- SIM-005 reproducibility for the same system and same input remains strict byte-for-byte equality; do not apply tolerance there.
- Scenario: candidate has $0.001 more cash on day 3, so day 4 borderline buy fills on one side and rejects on the other, causing cascading position divergence.

### C3 Filing and News Lag Temporal Alignment

- Decision requests must include `request_timestamp` and `data_cutoff_timestamp`.
- Any announcement/news/research item with publish or filing time later than cutoff must be physically truncated to `None` before feeding the candidate.
- If candidate trades based on data after cutoff, return `LOOKAHEAD_RISK`.
- `checks/lookahead.py` is the time_machine equivalent and checks filing time, not just data date.
- Scenario: earnings data belongs to day T but is published at T 19:00 after market close. Intraday trading on it is hidden lookahead.

### C4 Negative Cash and Unauthorized Overdraft Invariant

- `checks/invariants.py` enforces that cash after commission and slippage cannot become negative unless explicitly authorized.
- Equity or trade logs implying unauthorized overdraft cause FAIL.
- Scenario: full-position buy plus friction cost leaves cash at -$85; backtest runs but real broker rejects, charges margin, or liquidates.

### C5 Latency/Timeout Gate and Temporal Truncation

- `transport/http_client.py` applies a hard candidate response timeout.
- Timeout responses are truncated to `None` and judged FAIL at transport level; they do not enter assertions.
- Scenario: evaluation endpoint returns after 50 seconds due to GC or LLM blocking. Static backtest ignores this, but live probe quotes have drifted.
- C3 `data_cutoff_timestamp` and C5 latency are a shared physical-time defense against lookahead plus timeout.

## Target Directory Structure

```text
qua-trade/
├─ pyproject.toml
├─ README.md
├─ docs/
│  ├─ requirements/
│  ├─ contracts/
│  └─ usage.md
├─ src/qua_trade/
│  ├─ contracts/
│  │  ├─ simulation.py
│  │  ├─ market_data.py
│  │  ├─ decision.py
│  │  └─ jsonschema.py
│  ├─ transport/
│  │  └─ http_client.py
│  ├─ engine/
│  │  ├─ cases.py
│  │  ├─ runner.py
│  │  └─ assertions.py
│  ├─ warehouse/
│  │  ├─ snapshot.py
│  │  └─ store.py
│  ├─ marketdata/
│  │  ├─ providers/yahoo.py
│  │  ├─ providers/stooq.py
│  │  ├─ normalize.py
│  │  ├─ quality.py
│  │  └─ dataset.py
│  ├─ reference/
│  │  ├─ simulator.py
│  │  ├─ strategies/sma_crossover.py
│  │  ├─ metrics.py
│  │  └─ outputs.py
│  ├─ checks/
│  │  ├─ data_quality.py
│  │  ├─ lookahead.py
│  │  ├─ invariants.py
│  │  └─ differential.py
│  ├─ scoring/
│  │  └─ scorecard.py
│  ├─ suites/
│  │  ├─ simulation/
│  │  └─ decision/
│  ├─ report/
│  │  └─ verdict.py
│  └─ cli.py
├─ tests/
│  ├─ fixtures/
│  │  ├─ mock_decision_server.py
│  │  └─ mock_simulation_server.py
│  └─ ...
└─ adapters/
   └─ README.md
```

Note: absorb `prototypes/` module by module with tests, then delete each corresponding file. Remove `prototypes/` only after the migration is complete.

## Prototype Mapping

| Prototype script | Target modules | Notes |
|---|---|---|
| `download_us_market_data_stooq.py` | `marketdata/providers/*`, `normalize.py`, `quality.py`, `dataset.py`, plus `checks/data_quality.py` | Split download, normalization, OHLC consistency, duplicate/non-negative checks, manifest and sha256 golden dataset. |
| `quant_trading_offline_sim.py` | `reference/{simulator,strategies/sma_crossover,metrics,outputs}.py`, config validation in `contracts/simulation.py`, oracle in `checks/differential.py` | Baseline backtester and differential oracle; upgrade `validate_config` to pydantic models. |
| `quant_trading_acceptance_runner.py` | `transport/http_client.py`, `engine/{runner,assertions,cases}.py`, `report/verdict.py` | General black-box engine for both suites; preserve live_probe gates. |
| `quant_trading_acceptance_mock_server.py` | `tests/fixtures/mock_decision_server.py` | Decision-suite conformance double for self-tests, not production component. |

## Phased Implementation Plan

### Phase 0 - Repository Scaffold

- Configure `pyproject.toml` with `src/` layout, package `qua_trade`, dependencies `pydantic>=2`, dev dependencies `pytest` and `ruff`.
- Add CLI stub in `cli.py`.
- Preserve `docs/requirements/`; create `docs/contracts/` and `adapters/`.
- Configure web-session SessionStart hook to run pytest/lint when applicable.

### Phase 1 - Contracts and Schemas

- Model `SimulationConfig`, `DataSpec`, output models, and error code enum in pydantic.
- Add C1 `adjustment` field to `market_data.py` with allowed values `none`, `split_only`, `split_dividend`.
- Add event publish/filing timestamp fields to market data/event-facing models.
- Add decision/order contract models for Doc1 and prototype endpoints.
- C3/C5: require `request_timestamp` and `data_cutoff_timestamp` in decision requests.
- Export JSON Schemas to `docs/contracts/`.
- Include Doc2 section 3.1 sample config.
- Reuse field and validation rules from `offline_sim.resolve_args` and `validate_config`.

### Phase 2 - Transport and General Acceptance Engine

- Move `HttpClient`, `run_case`, placeholder replacement, capture context, assertion library, and severity verdict mapping into production modules.
- C5: add hard latency threshold to `HttpClient`; timeout response becomes `None` and FAIL without running assertions.
- Unit test with `mock_decision_server`: case -> assert -> verdict.
- Inject slow response and verify timeout gate.

### Phase 3 - Market Data and Warehouse Equivalent

- Move download, normalization, quality checks, manifest, and sha256 dataset creation into `marketdata/`.
- Implement `warehouse` content-hash snapshots, `replayed_from` stamp, and deterministic replay storage.
- Produce a small golden dataset in the repository, or commit a generation script plus manifest.

### Phase 4 - Reference Simulator and Oracle

- Move backtest core, strategy, metrics, and outputs into `reference/`.
- Replace argparse-style config validation with pydantic contracts.
- Add `mock_simulation_server` fixture that wraps the reference simulator in HTTP for simulation suite e2e.

### Phase 5 - Correctness Checks and Scoring

- `checks/lookahead.py`: C3 time_machine equivalent. Check publish/filing time against `data_cutoff_timestamp`; truncate later data.
- `checks/invariants.py`: SIM-005 strict reproducibility, SIM-006 cost monotonicity, SIM-007 position limit, and C4 negative cash rejection.
- `checks/data_quality.py`: C1 adjustment consistency and overnight jump suspected corporate-action detection.
- `checks/differential.py`: C2 convergence/divergence oracle with tolerance, daily comparison, first-divergence attribution, CONDITIONAL for non-malignant threshold splits, FAIL for algorithmic logic divergence.
- `scoring/scorecard.py`: X/Y/Z aggregate scorecard.

### Phase 6 - Acceptance Suites

- `suites/simulation/`: deliverable completeness, schema consistency, candidate run, output validation, SIM-001 through SIM-010, differential oracle, PASS/CONDITIONAL/FAIL.
- `suites/decision/`: health, environment, evaluate, risk, orders, kill-switch, audit cases.
- `report/verdict.py`: JSON and Markdown scorecard reports.

### Phase 7 - CLI, Docs, and E2E

- `cli.py`: `qua-trade accept --suite simulation|decision --target <url>`, `qua-trade data download`, `qua-trade reference run`.
- `docs/usage.md` and `adapters/README.md` for CLI/Docker HTTP shim guidance.
- Full e2e self-tests.
- Delete `prototypes/` after all behavior is migrated and covered.

## End-to-End Verification

1. Unit tests for contract validation, assertion operations, quality checks, metric calculations, and lookahead detection.
2. Decision suite e2e with `mock_decision_server`, expecting PASS for healthy mock and changed verdicts for kill-switch/low-confidence scenarios.
3. Simulation suite e2e with `mock_simulation_server`, covering SIM-001 through SIM-010.
4. C2 differential oracle tests for non-malignant cash-threshold divergence and algorithmic logic divergence.
5. Reproducibility self-check: two complete acceptance runs with byte-identical scorecard and verdict.
6. C1 adjustment tests: split-day unadjusted vs adjusted data detects overnight jump and rejects inconsistent bases with `DATA_INVALID`.
7. C3 filing lag tests: post-cutoff positive event is truncated and trading on it returns `LOOKAHEAD_RISK`.
8. C4 negative cash tests: full-position plus friction cost creates negative cash and fails invariants.
9. C5 timeout tests: delayed mock endpoint is truncated to `None` and FAIL.

## Out of Scope

- No real trade execution, broker integration, order amendment, short selling, tick data, or market microstructure.
- Do not import tested-system code or implement candidate strategy logic.
- Do not integrate FRED or macro data.
- Do not implement multi-stage volume/liquidity observation beyond the personal-scale N/A scope in Doc1.
