# Safety Boundary

This repository currently has three independent sources of truth:

1. Local baseline visible in this checkout.
2. Cloud-agent implementation that is not pushed locally yet.
3. Codex-owned coordination documents under `agent_work/codex/`.

The goal of this boundary is to prevent accidental overwrite, duplicated implementation, and unclear ownership while the cloud-agent work is still invisible.

## Ownership Rules

- `agent_work/codex/`: Codex-owned coordination workspace.
- `src/qua_trade/`, `tests/`, `docs/contracts/`, `adapters/`, and production docs: implementation-owned areas; do not edit until the cloud branch is visible and reviewed.
- Cloud-agent branch or PR: cloud-owned implementation until reviewed locally.
- `prototypes/`: migration source material; do not delete until each prototype behavior is absorbed and covered by tests.

## Allowed Before Cloud Push

- Add or update Codex notes under `agent_work/codex/notes/`.
- Add scratch/reference material under `agent_work/codex/code/` if explicitly requested.
- Run read-only inspection commands and tests.
- Prepare review checklists and merge criteria.

## Forbidden Before Cloud Push

- Do not edit production source under `src/qua_trade/`.
- Do not edit repository tests under `tests/`.
- Do not regenerate `docs/contracts/*.schema.json`.
- Do not delete or move `prototypes/`.
- Do not normalize, reformat, or bulk-edit cloud-agent target files preemptively.
- Do not assume the local baseline reflects the cloud-agent implementation.

## Cloud Branch Intake Rule

The cloud agent should push to a separate branch or PR, not directly overwrite local `main`.

Recommended branch name:

```bash
cloud/qua-trade-implementation
```

After the branch is available, review it against:

- `agent_work/codex/PLAN.md`
- `docs/requirements/01-quant-trading-decision.md`
- `docs/requirements/02-simulation-integration-requirements.md`
- Existing local baseline

## Merge Policy

- Prefer review before edits.
- If cloud work and local baseline conflict, preserve cloud implementation until a concrete failing test, missing requirement, or contract mismatch proves a change is needed.
- If Codex creates production fixes later, keep them in a separate branch or clearly scoped patch.
- Do not mix coordination-doc changes with production implementation changes in the same commit unless explicitly requested.

## Review Order After Cloud Push

1. Confirm branch and diff scope.
2. Run baseline tests on the cloud branch.
3. Build a phase coverage matrix against the implementation plan.
4. Identify contract/schema drift first.
5. Identify financial correctness gaps C1 through C5.
6. Identify missing e2e suites and fixtures.
7. Only then propose or implement fixes.
