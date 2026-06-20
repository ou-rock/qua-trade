# Lynch Alpha Producer

## Objective

Create a production-ready Lynch Alpha Producer module under `/Users/pedan/.kiro/skills/peter-lynch-alpha-producer` that can generate alpha hypotheses, practice-validate selected candidates, preserve failures, package evidence, and emit at least one QUA-Trade V3-consumable `CandidateArtifact`.

## Original Request

Implement Lynch Alpha Producer under `/Users/pedan`, with the goal document at `/Users/pedan/qua-trade/docs/goals/lynch-alpha-producer/goal.md`, module files under `/Users/pedan/.kiro/skills/peter-lynch-alpha-producer`, at least 8 alpha ideas, 3 to 5 practiced small-account candidates, default `target_aum <= 100,000 USD`, at least one `CandidateArtifact` YAML, `ProducerSelfAssessment`, `AlphaLifecycleProposal`, preserved failures, and a final `report.md`.

## Intake Summary

- Input shape: `existing_plan`
- Audience: QUA-Trade V3 validator consumers and Lynch handoff maintainers
- Authority: `requested`
- Proof type: `artifact`
- Completion proof: Required files exist, the producer module documents boundaries and workflow, scripts/tests verify deterministic candidate packaging behavior, outputs include ideas, practiced candidates, candidate artifacts, self-assessment, lifecycle proposal, failed candidates, and final report.
- Goal oracle: A final audit maps current files and fresh verification commands to the required output paths and QUA-Trade V3 candidate-artifact evidence shape.
- Likely misfire: Creating an investment memo or trading executor instead of a non-executing producer that packages immutable evidence for QUA-Trade acceptance.
- Blind spots considered: QUA-Trade is not the alpha producer; `PASS` is not a trade instruction; failures must be retained; small-account capacity must be explicit; the module should not connect to brokers or place orders; current QUA-Trade contracts may still be prose-level for `CandidateArtifact`, so the producer should keep its schema explicit and self-contained.
- Existing plan facts: Preserve every absolute path and output requirement from the user request; read `/Users/pedan/codex.md` before edits; treat listed architecture docs and PDF as read-only references.

## Goal Oracle

The oracle for this goal is:

`The final audit confirms that /Users/pedan/.kiro/skills/peter-lynch-alpha-producer contains a documented non-executing producer workflow, data/script/output surfaces, at least 8 ideas, 3-5 practiced candidates with failures retained, at least one complete CandidateArtifact YAML, ProducerSelfAssessment, AlphaLifecycleProposal, and report.md; fresh validation commands pass or any unavailable PDF tooling is explicitly recorded.`

The PM must keep comparing task receipts to this oracle. Planning, discovery, a single generated memo, or a passing tiny script is not enough. The goal finishes only when a final Judge/PM audit maps receipts and verification back to this oracle and records `full_outcome_complete: true`.

## Goal Kind

`existing_plan`

## Current Tranche

Complete the first production tranche of Lynch Alpha Producer as a local, deterministic module with docs, config, scripts, practiced outputs, and final report. The tranche is intentionally non-executing: it produces candidate alpha artifacts and validation evidence for QUA-Trade, not broker orders or investment advice.

## Non-Negotiable Constraints

- Read `/Users/pedan/codex.md` before edits because this touches Lynch handoff skill scope.
- Use exact absolute paths from the user request.
- Do not modify the read-only architecture references.
- Do not place real trades, connect to brokers, output broker orders, or present artifacts as investment advice.
- Preserve failed alpha attempts with concrete failure reasons.
- Default `target_aum` must be `<= 100,000 USD`.
- Keep QUA-Trade boundary intact: producer owns alpha generation/evidence packaging; QUA-Trade owns acceptance verdicts and lifecycle eligibility.
- Avoid unrelated refactors or manifest/schema changes unless a later explicit task authorizes them.

## Stop Rule

Stop only when a final audit proves the full original outcome is complete.

Do not stop after planning, discovery, or Judge selection if a safe Worker task can be activated.

Do not stop after one verified artifact when the broader owner outcome still has safe local follow-up work.

## Slice Sizing

Safe means bounded, explicit, verified, and reversible. It does not mean tiny.

The main Worker package should create the full producer module and outputs as one coherent vertical slice because the required artifacts are tightly coupled: ideas feed practiced candidates, practiced candidates feed candidate artifacts, and final reporting must summarize both passes and failures.

## Canonical Board

Machine truth lives at:

`docs/goals/lynch-alpha-producer/state.yaml`

If this charter and `state.yaml` disagree, `state.yaml` wins for task status, active task, receipts, verification freshness, and completion truth.

## Run Command

```text
/goal Follow docs/goals/lynch-alpha-producer/goal.md.
```

## PM Loop

On every `/goal` continuation:

1. Read this charter.
2. Read `state.yaml`.
3. Run the GoalBuddy update checker when available and mention a newer version without blocking.
4. Re-check the original request, input shape, authority, proof, blind spots, existing plan facts, and likely misfire.
5. Work only on the active board task.
6. Write a compact task receipt.
7. Update the board.
8. If safe local work remains, choose the next largest reversible Worker package and continue unless blocked.
9. Finish only with a final audit receipt that maps generated artifacts and verification back to the original user outcome and records `full_outcome_complete: true`.
