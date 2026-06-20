# Lynch Payload Acceptance Spec

This is qua-trade's **acceptance contract** for any system that emits Lynch conversation_simulator schema 2.0 payloads (`turn-NNNN.payload.yaml`) into a sim-run directory consumed by `qua-trade.cli ingest-sim-run`.

If your producer satisfies the rules below, every turn payload will pass with `verdict=PASS, scorecard.x_data_authenticity=1.0, scorecard.y_decision_quality=1.0`. If you cannot satisfy them, qua-trade will return `CONDITIONAL` or `FAIL` — that is **the validator working correctly**, not a bug to file against qua-trade.

The authoritative source is `src/qua_trade/suites/decision/sim_run_ingest.py:42` (`derive_turn_verdict`). This document mirrors that logic in prose; if the two disagree, the code wins.

## Hard MUST rules (each turn payload)

| # | Field | Rule | Verdict on failure |
|---|---|---|---|
| 1 | `schema_version` | MUST equal `"2.0"` | finding added; verdict not blocked |
| 2 | `collected_facts.lynch.classification.status` | MUST equal `"known"` | **FAIL** |
| 3 | `collected_facts.lynch.classification.value` | MUST be a non-empty string from the Lynch six-category enum (`stalwart`, `fast_grower`, `cyclical`, `turnaround`, `asset_play`, `slow_grower`) | **FAIL** |
| 4 | `collected_facts.lynch.classification.data_source` | MUST be a string starting with `external_` (e.g. `external_perplexity`, `external_longbridge`, `external_sec_edgar`, `external_eastmoney`, `external_other`). `internal_kb` and `llm_inference` are **forbidden**. | CONDITIONAL |
| 5 | `state.position.current_layer` | MUST be `>= 6` OR `len(state.position.confirmed_layers) >= 6` | CONDITIONAL |

Rules 4 and 5 jointly gate PASS. Failing either yields CONDITIONAL. Failing 2 or 3 short-circuits to FAIL regardless of others.

## SHOULD rules (recommended for production handoff)

These do not affect the verdict today but anchor downstream P5/P6/P7 scoring (see `project_lynch_spacex_roadmap` memory):

- All Lynch facts in `collected_facts.lynch.*` SHOULD reach `status: "known"` with `data_source` starting `external_`. Leaving facts as `status: "unavailable"` is acceptable IF the `reason` is human-readable; qua-trade does not penalize today but P6 scorecard will.
- `audit_trail[]` SHOULD have one entry per skill that wrote facts, in chronological order, with a non-empty `notes` field naming what advanced.
- `routing.next_skill` SHOULD be `null` once `current_layer=6` and SHOULD reference a valid downstream skill otherwise.

## Reference fixture

The canonical PASSing payload is checked in at `tests/fixtures/lynch_l6_passing/turn-0001.payload.yaml`. Producer-side regression tests SHOULD structurally match it (same keys, same value shapes — values themselves may differ per ticker). The fixture sits in a subdirectory because `sim_run_ingest.list_turn_payload_files` requires the `turn-NNNN.payload.yaml` filename pattern.

To verify locally without standing up qua-trade:

```bash
PYTHONPATH=src python3 -m qua_trade.cli ingest-sim-run \
  --run-dir tests/fixtures/lynch_l6_passing \
  --out /tmp/fixture-verdicts.json
```

Expected output: `{"summary": {"PASS": 1, "CONDITIONAL": 0, "FAIL": 0}, "scorecard": {"x_data_authenticity": 1.0, "y_decision_quality": 1.0, ...}}`.

## Required change on the handoff-protocol side

As of 2026-06-20, the live codex / claude conversation_simulator path produces payloads that satisfy rules 1-3 but fail rules 4-5 on the majority of turns (see `harness/sim-runs/2026-06-19T23-27-28-qua-trade-100-full`: 27/69 turns have `data_source: "internal_kb"`, 69/69 stop at `current_layer=1`).

Three implementation paths get you to compliance. qua-trade has no preference between them — pick whichever fits your release timeline. All three have been validated against this spec.

### Path A — Inline codex prompt rewrite (fastest, ~1 day)

Modify the codex prompt template in `harness/simulator/adapters/codex.py` (and any other adapter that emits payloads) to require the model to output **all 6 layers' facts in one response**, not just L1 classification. Concretely the prompt must:

- Forbid the model from setting `routing.next_skill = null` with `current_layer < 6`. Either advance the layer or hand off via routing.
- Forbid `data_source: internal_kb`. If no external source is available for a fact, the model SHOULD return `status: unavailable` with a reason rather than fall back.
- Require the model to update `state.position.current_layer` and `confirmed_layers` after each layer's facts are written, before producing routing.

This is the smallest diff. Risk: codex token budget per turn grows; if you blow context window, the model will silently truncate.

### Path B — Simulator chain-routing (cleanest, ~3-5 days)

Modify `harness/simulator/conversation_simulator.py` so that after a skill writes a payload, if `routing.next_skill` is non-null, the simulator re-dispatches the SAME turn to that next skill with the partially-filled payload as input. Loop until `next_skill = null` or a `max_skills_per_turn` safety limit fires.

Then change `peter-lynch-stock-screening/SKILL.md` to set `routing.next_skill = peter-lynch/risk-review` (and so on through L6) instead of `null`. Each existing analyzer skill already produces the right facts — the bug is only that nothing chains them.

This is the most architecturally clean fix and the one qua-trade SHOULD prefer for any system claiming "release-gate compliance." Risk: turn cost grows 3-6x.

### Path C — Driver skill (middle ground, ~2-3 days)

Add a new skill `peter-lynch-thesis-deepdive` whose contract is "given any payload at L1-L3, produce L4-L6 facts in one call." Reference implementation at `~/.kiro/skills/peter-lynch-thesis-deepdive/` (see `SKILL.md` + `data/lynch_layer_driver.py`). Codex prompt only needs to know to route to `peter-lynch/thesis-deepdive` after `stock-screening` finishes.

Requires both a SKILL.md addition AND a one-line codex routing tweak. Lower risk than B; more code than A.

## Out-of-scope from qua-trade

qua-trade will not:

- Lower the bar to accept `internal_kb` or `current_layer < 6`. The L6-completion rule is the entire reason this validator exists.
- Inspect individual fact bodies beyond what `derive_turn_verdict` checks. If you add new fact types we will accept them transparently as long as the rules above hold.
- Implement any of paths A/B/C ourselves. That is the producer's responsibility. We will however maintain the reference fixture and add ingest tests as the schema evolves.

## Versioning

This spec is bound to `qua_trade.contracts.AcceptanceVerdict` schema and `sim_run_ingest.derive_turn_verdict`. Bumps to either require a matching bump to this doc + reference fixture. The fixture's `schema_version` field marks the contract version it asserts against.
