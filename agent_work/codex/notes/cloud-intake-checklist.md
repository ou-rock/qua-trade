# Cloud-Agent Intake Checklist

Use this checklist when the cloud-agent implementation becomes visible locally.

## 1. Branch Intake

- [ ] Confirm cloud work is on a separate branch or PR.
- [ ] Record branch name and latest commit hash.
- [ ] Confirm no direct overwrite of local `main` occurred.
- [ ] Run `git status --short` before checkout or merge.

Suggested commands:

```bash
git fetch --all --prune
git branch --all
git status --short
```

## 2. Scope Scan

- [ ] List files changed by the cloud branch.
- [ ] Separate production changes from docs, generated schemas, fixtures, and prototypes.
- [ ] Confirm `agent_work/codex/` remains Codex-owned and is not treated as production source.

Suggested commands:

```bash
git diff --name-status main...cloud/qua-trade-implementation
git diff --stat main...cloud/qua-trade-implementation
```

## 3. Baseline Verification

- [ ] Run the repository test suite on the cloud branch.
- [ ] Record pass/fail count and first failing test if any.
- [ ] Do not fix failures before classifying whether they are environment, dependency, contract, or implementation failures.

Suggested command:

```bash
python3 -m pytest
```

## 4. Phase Coverage Matrix

Create `agent_work/codex/notes/phase-coverage.md` with this structure:

```markdown
# Phase Coverage

| Phase | Expected | Cloud status | Evidence | Gap | Priority |
|---|---|---|---|---|---|
| Phase 0 | Scaffold | unknown |  |  |  |
| Phase 1 | Contracts and schemas | unknown |  |  |  |
| Phase 2 | Transport and engine | unknown |  |  |  |
| Phase 3 | Market data and warehouse | unknown |  |  |  |
| Phase 4 | Reference simulator and oracle | unknown |  |  |  |
| Phase 5 | Correctness checks and scoring | unknown |  |  |  |
| Phase 6 | Acceptance suites | unknown |  |  |  |
| Phase 7 | CLI, docs, e2e, prototype removal | unknown |  |  |  |
```

## 5. Hard-Constraint Review

- [ ] No dependency on `lynch-handoff-protocol`.
- [ ] No import of tested-system implementation code.
- [ ] Candidate interaction is HTTP-only.
- [ ] CLI/Docker candidate support is documented as an external HTTP shim.
- [ ] `prototypes/` files are removed only after migration and tests prove coverage.

## 6. Financial Correctness Review

- [ ] C1: market data declares `adjustment` and rejects inconsistent adjustment basis.
- [ ] C1: overnight jump/corporate-action suspicion is detected.
- [ ] C2: differential oracle uses tolerance, daily comparison, and first-divergence attribution.
- [ ] C2: SIM-005 same-system reproducibility remains strict byte-for-byte.
- [ ] C3: decision requests require `request_timestamp` and `data_cutoff_timestamp`.
- [ ] C3: publish/filing time after cutoff is truncated and lookahead trading fails.
- [ ] C4: unauthorized negative cash fails invariants.
- [ ] C5: HTTP latency timeout truncates response and fails before assertions.

## 7. Fix Triage

Classify every gap as one of:

- `BLOCKER`: can cause false PASS or violates hard constraints.
- `HIGH`: required by v1 acceptance flow or breaks e2e suite.
- `MEDIUM`: missing useful coverage or reporting detail.
- `LOW`: docs polish or non-blocking cleanup.

Do not begin fixes until the gap list is written and prioritized.
