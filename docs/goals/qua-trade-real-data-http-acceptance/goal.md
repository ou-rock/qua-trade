# Qua Trade Real-Data and HTTP Black-Box Acceptance Goal

## Objective

Finish the remaining acceptance conditions left by the prior conditional verdict: prove `qua-trade` against a complete real 2021-2024 US equity daily dataset and provide an external candidate HTTP black-box simulation acceptance suite.

## Original Request

“本地 deterministic 仿真验收链路已经可证明跑通；但样例数据需要用 完整 2021-2024 真实美股数据集，和外部 candidate HTTP 黑盒验收套件”

## Goal Oracle

The goal is complete only when current repository evidence proves all of the following:

```text
1. A source-tracked or reproducibly generated real US daily dataset covers the documented 2021-2024 acceptance window for the configured symbols.
2. The local simulation sample uses that real dataset, not only the compact fixture.
3. The repo can run an external candidate over HTTP using the standard simulation_config contract and verify required outputs/errors.
4. Tests and commands demonstrate the real-data run and the HTTP black-box suite.
5. The acceptance report is updated from conditional fixture-only status to a current verdict that clearly maps real-data and HTTP-suite evidence.
```

Planning, a partial dataset, fixture-only tests, or a local-only simulator run is not completion.

## Current Tranche

Audit the current real-data and HTTP-suite surface, then implement the largest safe local slices needed to make both requirements reproducible. Prefer deterministic local tests and generated fixtures for HTTP candidates. Use network only for data acquisition when needed and record provenance.

## Non-Negotiable Constraints

- Do not place real trades.
- Do not connect to live brokerage accounts.
- Do not present backtest output as investment performance evidence.
- Do not import candidate trading-system code; validate candidates only through HTTP contracts.
- Preserve existing user/project changes; do not revert unrelated work.
- Worker edits must be bounded by `allowed_files`.
- Full completion requires final audit evidence, not just passing tests.

## Canonical Board

Machine truth lives at:

`docs/goals/qua-trade-real-data-http-acceptance/state.yaml`

## Run Command

```text
/goal Follow docs/goals/qua-trade-real-data-http-acceptance/goal.md.
```
