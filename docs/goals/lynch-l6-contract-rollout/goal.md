# Goal: Lynch L6 Contract Rollout

Drive Lynch handoff-protocol producers (codex / claude live engines) to satisfy qua-trade's L6 acceptance contract end-to-end, so that fresh 100-turn sim-runs land at ≥95/100 PASS without ever lowering the qua-trade bar.

## Original Request

> 把 Lynch handoff-protocol 改造到满足 qua-trade L6 acceptance contract (df9b909)。spec + fixture 已经发布；driver 已经 PoC 跑通 69/69 PASS。现在要写 goal + 阶段 + 回归测试。

## Interpreted Outcome

A fresh codex 100-turn sim-run, ingested through `qua-trade.cli ingest-sim-run`, returns `summary.PASS >= 95`, `scorecard.x_data_authenticity >= 0.95`, `scorecard.y_decision_quality >= 0.95`. This must hold without modifying `derive_turn_verdict` and without weakening any MUST rule in `docs/quant_trading_acceptance/lynch_payload_acceptance.md`.

## Goal Oracle (Live Proof Signal)

```bash
PYTHONPATH=src python3 -m qua_trade.cli ingest-sim-run \
  --run-dir /Users/pedan/.kiro/skills/_shared/handoff-protocol/harness/sim-runs/<fresh-100-turn-run> \
  --out /tmp/oracle-verdicts.json
```

Pass condition: `summary.PASS >= 95 && summary.FAIL == 0 && scorecard.x_data_authenticity >= 0.95 && scorecard.y_decision_quality >= 0.95`.

This oracle re-runs at every phase boundary. The goal is not done until a NEW (not replayed via driver) codex sim-run clears it.

## Input Shape

`existing_plan` — three implementation paths (A=codex prompt rewrite / B=simulator routing chain / C=thesis-deepdive driver skill) are already enumerated in the spec doc. Path C reference implementation lives at `~/.kiro/skills/peter-lynch-thesis-deepdive/` and has been validated against the 70-turn run (69/69 PASS post-driver). The plan to preserve: don't rediscover the three paths; pick one and operationalize it.

## Audience / Beneficiary

- **Producer side**: handoff-protocol team owning `~/.kiro/skills/_shared/handoff-protocol/`. They will implement A, B, or C.
- **Consumer side**: qua-trade (us) owning `/Users/pedan/qua-trade/`. We hold the contract, fixture, and regression CI.

## Non-Goals

- **Do not lower the qua-trade bar.** L6-completion and external_* data_source remain non-negotiable. The spec doc's "Out-of-scope from qua-trade" section is binding.
- **Do not implement Path A/B/C from the qua-trade side.** The reference driver at `~/.kiro/skills/peter-lynch-thesis-deepdive/` is for handoff team to adopt or compare against — it is not a qua-trade deliverable.
- **Do not run another expensive 100-turn codex sim** unless the handoff team has shipped a fix to validate. The previous 70-turn cost is sunk; the next one should be the producer's acceptance test.
- **Do not block on handoff team's velocity.** qua-trade's regression scaffolding (tasks below) proceeds in parallel and does not require their delivery.

## Authority

`approved` — qua-trade is the spec owner and may publish contract / fixture / regression tests unilaterally. Handoff team's implementation choice (A/B/C) is theirs; we do not approve their code.

## Proof Type

`test` — automated regression. Specifically the ingest CLI on a sim-run directory.

## Likely Misfire

- Spending qua-trade cycles on driver code under `peter-lynch-*` instead of regression hardening on the qua-trade side.
- Treating Path C reference driver as "the fix" — it's a PoC, not a deployed producer. Real PASS only comes from handoff team shipping A, B, or C into the live codex / claude path.
- Marking the goal done after the spec + fixture commit (df9b909). That commit only publishes the contract; it does not yet have a real producer satisfying it.

## Blind Spots Worth Naming

- Y/X scorecard threshold (0.95) is qua-trade's first guess; if handoff team can only realistically deliver 0.80 on first iteration, we may need a graduated bar (P5 = 0.80, P6 = 0.95) — that's a separate spec versioning conversation, not a contract relaxation.
- Path B (simulator chain-routing) is qua-trade's architectural preference but multiplies handoff team's cost 3-6x per turn. Their decision.
- The 27/69 `internal_kb` fallback rate is suspicious — may indicate perplexity quota issues, not just prompt issues. If true, none of A/B/C alone fixes it.

## Existing Plan Facts (Preserve)

1. Spec at `docs/quant_trading_acceptance/lynch_payload_acceptance.md` (df9b909) lists rules MUST 1-5 + recommended SHOULDs.
2. Reference fixture at `tests/fixtures/lynch_l6_passing/turn-0001.payload.yaml` (df9b909) verified PASS=1, scorecard 1.0/1.0.
3. Three implementation paths documented in spec section "Required change on the handoff-protocol side": A (codex prompt), B (simulator routing), C (driver skill).
4. Path C PoC at `~/.kiro/skills/peter-lynch-thesis-deepdive/` SKILL.md + `data/lynch_layer_driver.py`. Batch-applied to 70-turn run: 69/69 PASS, x=1.0 y=1.0.
5. Historical context: 4 prior 100-turn sim-runs (June 16-17, 2026) showed similar failure mode; this is not a one-off codex regression.

## Tranche Definition

This tranche covers qua-trade's side of the rollout:

```text
Harden qua-trade's regression scaffolding for the L6 contract — CI ingest test against the reference fixture, ingest test against the published driver-replayed 70-turn run, snapshot the current scorecard floor, file a tracking issue against handoff team, and audit the spec/fixture for ambiguity before they implement. Stop when qua-trade can prove the contract automatically and the handoff team has the implementation brief.
```

The handoff team's own tranche (implement A/B/C, run fresh 100-turn) is tracked here but not executed in this tranche.

## Completion Definition

This tranche is complete when ALL hold:

1. qua-trade pytest suite includes a green test that re-ingests the reference fixture and asserts PASS=1, scorecard 1.0/1.0.
2. qua-trade pytest suite includes a green test that ingests the driver-replayed 70-turn run (or trimmed subset) and asserts PASS≥95% as the floor scorecard.
3. A tracking note `notes/handoff-team-brief.md` summarizes the three implementation paths and is ready to send to handoff team.
4. A final Judge audit confirms the spec doc has no ambiguity that would let handoff team ship A/B/C and still fail the oracle.
5. The Goal Oracle command above is documented as a one-liner the handoff team can run on their first fresh sim-run.

Full goal (cross-team) is complete only when a fresh codex 100-turn sim-run produced by handoff team clears the oracle. That is tracked but out of scope for this tranche.

## Constraints

- All qua-trade code changes go through pytest + the existing handoff_bridge regression tests at `tests/test_handoff_bridge.py` and `tests/test_sim_run_ingest.py`.
- No commits that touch `derive_turn_verdict` unless paired with a spec doc + fixture bump.
- Worker tasks may not write under `~/.kiro/skills/*` — that's the handoff team's repo. The reference driver at `peter-lynch-thesis-deepdive/` was a one-time PoC, frozen.
- All `allowed_files` lists must stay inside `/Users/pedan/qua-trade/`.
