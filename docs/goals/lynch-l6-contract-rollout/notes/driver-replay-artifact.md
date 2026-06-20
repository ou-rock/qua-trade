# Driver-Replay Materialized Artifact

A full 69-turn `peter-lynch-thesis-deepdive` replay of the original codex 70-turn run, materialized as a sim-run directory on the handoff-protocol side. Use this as the "what L6-complete looks like" demonstration for the handoff team.

## Location

```text
~/.kiro/skills/_shared/handoff-protocol/harness/sim-runs/2026-06-20T04-55-54-qua-trade-deepdive-driver-replay-70-full/
├── turn-0001.payload.yaml ... turn-0069.payload.yaml   (69 driver-completed payloads)
├── _provenance.md                                       (chain + caveats)
├── _qua-trade-verdicts.json                             (full per-turn verdicts, 2.5MB)
└── _summary.json                                        (one-line stats)
```

Total size: 2.6 MB.

## qua-trade ingest verdict

```json
{
  "summary": {"PASS": 69, "CONDITIONAL": 0, "FAIL": 0},
  "scorecard": {"x_data_authenticity": 1.0, "y_decision_quality": 1.0, "z_prediction_vs_actual": null},
  "total_turns": 69
}
```

## Integrity anchors (sha256)

For tamper detection. If anyone modifies the artifact and you want to verify it's still the original demo, compare against:

| File | sha256 |
|---|---|
| `turn-0001.payload.yaml` | `f0384b28c8501f7d254670dbef8468ec57b5f59c691bbac80f080b748c0f1a7e` |
| `turn-0035.payload.yaml` | `1ff7a22c4251a868778556e89c55d5b8b7ebfbc386a1b6a155e4ca61b36b69ae` |
| `turn-0069.payload.yaml` | `f7310bf74933515cc7dfc89894473683005d49246b0d4d1aaedbb9f6b6270dd0` |
| `_qua-trade-verdicts.json` | `a7c992bb8b6579af53202c433710f2bbb320fa768711b2374aa28c85352f6052` |

## What this artifact does / does not prove

**Does prove:**
- `derive_turn_verdict` accepts a fully-completed Lynch payload — the L6 bar is reachable, not unrealistic.
- The Path C reference driver at `~/.kiro/skills/peter-lynch-thesis-deepdive/` can be applied as a post-processor to any existing sim-run.
- The L6 contract's 4 MUST rules are jointly satisfiable from real longbridge + eastmoney data.

**Does NOT prove:**
- That a live codex / claude / pydantic-claude engine can produce L6-complete payloads on its own. They currently can't — the 70-turn source run stopped at L1.
- That post-processing is the right answer. It is a demonstration, not a production substitute. Handoff team should still pick a Path A / B / C from the spec doc.
- That the driver's L4-L6 facts match what a Lynch persona would write. The driver uses deterministic formulas (PEG / classification / Magellan library lookups). A real persona would add narrative judgment.

## Why outside qua-trade's git tree

The artifact lives in `~/.kiro/skills/_shared/handoff-protocol/harness/sim-runs/` because:
- That's where sim-runs natively live; handoff team's tooling (summarizers, viewers, diff scripts) expects them there.
- The original run is its natural neighbor for A/B comparison.
- The artifact is reproducible from `/tmp/lynch-deepdive-batch` (volatile) or by re-running the driver loop in `_provenance.md`, so we don't need to mirror 2.6 MB into qua-trade's repo.

This note is the qua-trade-side durable pointer. If the artifact gets deleted, re-run the reproducer in `_provenance.md` — the result is deterministic (driver is pure given the same source + sidecar).
