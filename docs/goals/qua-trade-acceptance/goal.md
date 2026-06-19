# Qua Trade 项目验收 Goal

## Objective

把 `qua-trade` 项目验收到“可证明满足量化交易仿真系统集成验收需求”的状态：先审计现有 contracts、requirements、prototype、CLI 和 tests，再补齐安全且必要的本地缺口，最后用可复现命令和验收报告证明系统是否达到客户验收标准。

## Original Request

“如果要验收这个项目,写一个 goal 出来 /goal”

## Intake Summary

- Input shape: `specific`
- Audience: 项目 owner / 客户验收方
- Authority: `requested`
- Proof type: `test | artifact | review`
- Completion proof: 本项目的测试、样例仿真/验收命令通过，并有一份验收报告或最终审计 receipt 明确映射需求、证据、缺口和结论。
- Goal oracle: 以项目内需求文档、contract schema、测试套件、样例仿真/验收输出和最终验收报告为准；任何“看起来差不多”的口头结论都不算完成。
- Likely misfire: 只整理 checklist 或只跑测试，却没有把结果映射到“另一个系统需要提供什么才能被仿真验收”的需求和可复现证据。
- Blind spots considered: 数据来源可追踪性、未来函数、交易成本、输出 schema、错误处理、CLI/API 执行入口、测试覆盖、复现性、客户验收结论格式。
- Existing plan facts: 用户此前要求量化交易系统验收 checklist、脚本、测试用例、2021-2024 美股真实数据、JSON 仿真输入、需求文档；当前项目已有 `docs/requirements/`、`docs/contracts/`、`prototypes/`、`tests/` 等候选验收面。

## Goal Oracle

The oracle for this goal is:

`A final Judge/PM audit proves, with file paths and command outputs, whether qua-trade satisfies the simulation integration acceptance requirements: schemas exist and are coherent, sample config/data execution works or documented blockers exist, tests pass, and an acceptance report maps requirements to evidence and verdict.`

The PM must keep comparing task receipts to this oracle. Planning, discovery, a passing tiny slice, or a clean-looking board is not enough. The goal finishes only when a final Judge/PM audit maps receipts and verification back to this oracle and records `full_outcome_complete: true`.

## Goal Kind

`specific`

## Current Tranche

Current tranche: perform a customer-acceptance audit of `qua-trade`, then complete the largest safe local fixes needed to make the acceptance surface coherent and verifiable. Continue through verification and final audit unless the project is blocked by missing data, credentials, or an explicit owner decision.

The expected end state is not “all possible trading features are done.” It is:

```text
qua-trade has a clear simulation acceptance contract,
the local scripts/tests/docs demonstrate that contract,
known gaps are either fixed or recorded with explicit no-go/conditional-go rationale,
and the final verdict is reproducible from commands in the repo.
```

## Non-Negotiable Constraints

- Do not place real trades.
- Do not connect to live brokerage accounts.
- Do not present sample backtest performance as an investment claim.
- Keep Scout and Judge tasks read-only.
- Worker edits must be bounded by `allowed_files`.
- Preserve existing user/project changes; do not revert unrelated work.
- Prefer local deterministic tests over network-dependent checks.
- If external data or credentials are required, block that task and continue with local proof where possible.
- Completion requires a final audit receipt, not just implementation or tests.

## Stop Rule

Stop only when a final audit proves the full original outcome is complete.

Do not stop after planning, discovery, or Judge selection if a safe Worker task can be activated.

Do not stop after a single verified Worker package when the broader owner outcome still has safe local follow-up work. Advance the board to the next highest-leverage safe Worker package and continue unless a phase, risk, rejected-verification, ambiguity, or final-completion review is due.

## Slice Sizing

Safe means bounded, explicit, verified, and reversible. It does not mean tiny.

A good task is the largest safe useful slice: for this goal, that usually means one coherent acceptance surface such as schema/test alignment, CLI simulation proof, or final acceptance reporting, not one file at a time.

## Canonical Board

Machine truth lives at:

`docs/goals/qua-trade-acceptance/state.yaml`

If this charter and `state.yaml` disagree, `state.yaml` wins for task status, active task, receipts, verification freshness, and completion truth.

## Run Command

```text
/goal Follow docs/goals/qua-trade-acceptance/goal.md.
```

## PM Loop

On every `/goal` continuation:

1. Read this charter.
2. Read `state.yaml`.
3. Re-check the oracle and likely misfire.
4. Work only on the active board task.
5. Keep Scout/Judge read-only and Worker bounded.
6. Write a compact task receipt.
7. Run or record verification for completed Worker slices.
8. Advance to the next largest safe useful task until final audit.
9. Finish only with a Judge/PM audit receipt mapping evidence back to the original验收 outcome and recording `full_outcome_complete: true`.

