# Handoff Brief: Lynch L6 Acceptance Contract

Audience: handoff-protocol implementers owning the Lynch producer path.

qua-trade now has an automated L6 acceptance contract for
`turn-NNNN.payload.yaml` sim-run outputs. The producer-side target is a fresh
100-turn codex or Claude sim-run that qua-trade can ingest with at least
`95/100 PASS`, no `FAIL`, and x/y scorecards at or above `0.95`.

## Contract

Authoritative spec:

```text
/Users/pedan/qua-trade/docs/quant_trading_acceptance/lynch_payload_acceptance.md
```

Reference passing payload:

```text
/Users/pedan/qua-trade/tests/fixtures/lynch_l6_passing/turn-0001.payload.yaml
```

The validator logic lives in:

```text
/Users/pedan/qua-trade/src/qua_trade/suites/decision/sim_run_ingest.py
```

Key per-turn requirements:

- `schema_version` is `"2.0"`.
- `collected_facts.lynch.classification.status` is `"known"`.
- `collected_facts.lynch.classification.value` is a non-empty Lynch category.
- `collected_facts.lynch.classification.data_source` starts with `external_`.
- Lynch layer completion reaches `state.position.current_layer >= 6` or at
  least six entries in `state.position.confirmed_layers`.

`internal_kb` and `llm_inference` are not accepted as verified data sources.
All `external_*` sources are accepted equally by qua-trade today, including
`external_perplexity`, `external_longbridge`, `external_sec_edgar`,
`external_eastmoney`, and `external_other`.

Advisory from the qua-trade audit: the prose spec asks for the six Lynch enum
values (`stalwart`, `fast_grower`, `cyclical`, `turnaround`, `asset_play`,
`slow_grower`). The current validator only enforces non-empty classification
values, but producers should emit the enum values to satisfy the published
contract rather than relying on validator permissiveness.

## Current Failure Mode

The recent live producer runs generally satisfy classification presence, but
they fail the L6 acceptance bar because many turns still use unverified
classification sources and stop at L1:

- `classification.data_source: internal_kb` causes a conditional x score.
- `state.position.current_layer: 1` with incomplete confirmed layers causes a
  conditional y score.

Fixing only one side is insufficient. A turn needs both external data evidence
and Lynch L6 completion to become `PASS`.

## Implementation Paths

Pick one producer-side path. qua-trade will not lower the contract for any path.

### Path A: Inline Prompt Rewrite

Update the codex/Claude producer prompt so each turn emits all L1-L6 Lynch facts
in one response.

Required behavior:

- Do not set `routing.next_skill = null` while `current_layer < 6`.
- Do not use `internal_kb` as the classification source.
- If no external source is available, emit `status: unavailable` with a reason
  instead of inventing a verified fact.
- Update `state.position.current_layer` and `confirmed_layers` after writing
  each layer's facts.

This is the fastest path, but it may increase per-turn prompt size.

### Path B: Simulator Chain Routing

Teach the simulator to keep dispatching the same turn through the Lynch skill
chain while `routing.next_skill` is non-null, carrying the partially-filled
payload forward each time.

Required behavior:

- Add a `max_skills_per_turn` safety limit.
- Preserve the partial payload between skills.
- Route stock-screening onward through the existing Lynch layers until L6 is
  complete.

This is the cleanest long-term architecture, but it likely costs 3-6x more per
turn.

### Path C: Thesis Deepdive Driver Skill

Adopt a new `peter-lynch-thesis-deepdive` producer skill that fills L4-L6 facts
after stock-screening.

Reference PoC:

```text
~/.kiro/skills/peter-lynch-thesis-deepdive/
```

The PoC includes:

```text
SKILL.md
data/lynch_layer_driver.py
```

It was used to replay a 69-turn run to `69/69 PASS`, with x/y scorecards
`1.0/1.0`. Treat this as a reference, not a qua-trade-maintained dependency.

## Oracle Command

Run this from `/Users/pedan/qua-trade` against your first fresh 100-turn
producer sim-run:

```bash
PYTHONPATH=src python3 -m qua_trade.cli ingest-sim-run \
  --run-dir /Users/pedan/.kiro/skills/_shared/handoff-protocol/harness/sim-runs/<fresh-100-turn-run> \
  --out /tmp/lynch-l6-oracle-verdicts.json
```

Success criteria:

- `summary.PASS >= 95`
- `summary.FAIL == 0`
- `scorecard.x_data_authenticity >= 0.95`
- `scorecard.y_decision_quality >= 0.95`

For a quick local fixture check:

```bash
PYTHONPATH=src python3 -m qua_trade.cli ingest-sim-run \
  --run-dir tests/fixtures/lynch_l6_passing \
  --out /tmp/lynch-l6-fixture-verdicts.json
```

Expected fixture result: `PASS=1`, `CONDITIONAL=0`, `FAIL=0`, x/y scorecards
`1.0/1.0`.

## Qua-Trade Regression Coverage

qua-trade now tracks two regression surfaces:

- A single canonical L6 passing fixture.
- A trimmed 10-turn driver-replayed fixture copied from the verified 69-turn
  PoC replay.

These are not replacements for the producer acceptance run. They are guardrails
so qua-trade can keep the contract stable while the producer path changes.
