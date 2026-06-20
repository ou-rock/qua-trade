# QUA-Trade Low-Coupling Acceptance Architecture

QUA-Trade means **Quality Unified Approval for Trade**. This document defines
the low-coupling architecture for `qua-trade`: a quality approval layer for
trade candidates.

`qua-trade` is an acceptance and alpha quality lifecycle layer, not a trading
orchestrator. It decides whether producer output satisfies published contracts,
then emits verdict, audit, and lifecycle artifacts that downstream systems can
consume.

The v3 boundary is:

- `qua-trade` validates quality, integrity, reproducibility, and evidence
  closure.
- `qua-trade` owns the alpha quality lifecycle state: accepted, conditional,
  live-eligible, monitoring, revalidation-required, expired, retired, or
  rejected.
- Producer systems own why an alpha was proposed and how candidate output is
  generated.
- Downstream trading systems own user confirmation, account risk, execution,
  reconciliation, and trade lifecycle archive.

The validator may run lightweight alpha-closure checks. It may verify that a
producer-declared `alpha_class` has the evidence shape required by the contract.
It must not judge the creativity of the alpha idea or take ownership of the
alpha logic. It must understand the ways an alpha can fail: luck, p-hacking,
overfitting, disguised risk premium, decay, crowding, capacity mismatch, and
expired evidence.

## 1. Architectural Position

`qua-trade` sits between producer systems and downstream consumers.

```text
Producer System
  -> Candidate Artifact
  -> qua-trade Acceptance Validator
  -> AcceptanceVerdict + AuditArtifact + AlphaLifecycleRecord
  -> Downstream Intent / Risk / Broker systems
```

The verdict is not an order. A `PASS` means the candidate output satisfies the
acceptance contract for the suite that evaluated it. It does not mean the
account may trade now, the user has approved the action, risk limits pass, or a
broker order should be sent.

An expired verdict is no longer eligible for downstream use. If
`AcceptanceVerdict.validity` is expired, downstream systems must treat the
verdict as invalid and require a fresh candidate submission and a new verdict.
The alpha lifecycle record should also move to `EXPIRED` or
`REVALIDATION_REQUIRED`, depending on whether monitoring evidence exists.

`CONDITIONAL` has a strict ownership boundary. `qua-trade` owns the decision
that a candidate is conditionally acceptable and owns the wording of the
conditions. It does not own satisfying those conditions. If satisfying a
condition changes candidate content, the producer must resubmit the candidate
and receive a new verdict. If the condition is only downstream process
confirmation, downstream may satisfy it without a new validation run.

Alpha lifecycle control belongs inside `qua-trade` because alpha evidence
decays. A `PASS` is not a permanent license. It is a quality state for a pinned
contract version, bounded by validity, capacity, residual-risk evidence, and
monitoring rules.

## 2. Ownership Boundary

`qua-trade` owns:

- Contract documents that define accepted output.
- Versioned schemas for public request, response, and artifact shapes.
- Reference fixtures that demonstrate compliant output.
- Verdict engines that produce `PASS`, `CONDITIONAL`, or `FAIL`.
- Black-box acceptance surfaces, including HTTP candidate validation.
- Regression tests that keep contracts, fixtures, and verdict behavior aligned.
- Audit records that explain each verdict without relying on producer internals.
- Acceptance threshold tables by `alpha_class`.
- Lightweight alpha-closure checks that verify declared class and evidence
  shape are internally consistent.
- Risk-adjusted alpha closure checks that verify residual return remains after
  known risk factors are accounted for.
- Capacity closure checks that compare `target_aum` with
  `estimated_capacity`.
- Alpha quality lifecycle records, state transitions, expiry, revalidation
  triggers, and retirement decisions.
- `CONDITIONAL` condition determination and condition wording.
- Candidate integrity checks such as hash and provenance validation.

`qua-trade` does not own:

- Producer prompts, model choices, routing, retry logic, or simulator design.
- Alpha ideas, alpha signal logic, alpha source selection, or alpha model
  internals.
- Producer-side implementation plans, effort estimates, or repair recipes.
- Satisfying `CONDITIONAL` conditions when satisfaction belongs to producer or
  downstream workflow.
- Risk gateway policy, account-level limits, or kill-switch implementation.
- Broker adapters, order placement, order retries, or broker reconciliation.
- Portfolio ledger state after downstream execution.
- Trade lifecycle state after a broker order exists.

This is the same role boundary described in `docs/validator_role.md`:
`qua-trade` states the bar and records the evidence; the producer decides how to
meet the bar.

## 3. Low-Coupling Principles

### Artifact contracts over direct coupling

Components exchange immutable artifacts with explicit schema versions,
artifact IDs, parent IDs, timestamps, hashes, and audit references. No consumer
needs to import producer code or inspect producer runtime state to understand a
candidate.

### Black-box validation

Acceptance suites validate observable inputs and outputs. The HTTP simulation
suite, for example, checks `/health` and `POST /simulations/run` without
importing candidate trading-system code.

### One-way verdict flow

Producer systems submit candidate artifacts. `qua-trade` emits verdict
artifacts. Downstream consumers may reject, expire, or execute later, but those
lifecycle events do not mutate the original acceptance verdict.

### Lifecycle as append-only state

Alpha lifecycle control is an append-only quality record. New observations can
move an alpha from `LIVE_ELIGIBLE` to `REVALIDATION_REQUIRED`, `EXPIRED`, or
`RETIRED`, but they do not rewrite the old verdict. The record says which alpha
is currently eligible for downstream consideration and why.

### Explicit non-executability

Acceptance output is intentionally non-executable. Downstream systems must still
perform user confirmation, account risk checks, broker translation, idempotency,
and reconciliation before any real order can exist.

### Audit-first failure handling

Every failure path produces durable evidence: schema errors, timing failures,
missing evidence, lookahead risk, output drift, timeout metadata, hash mismatch,
replay detection, residual-risk failure, capacity mismatch, lifecycle expiry, or
downstream lifecycle state. Nothing disappears silently.

### Deterministic verdicts

The same candidate artifact and the same contract version must produce the same
verdict and findings. Timestamps, unordered sets, concurrency, random seeds, and
external calls must not make verdict content drift. Determinism makes audit
replay, regression tests, and accountability meaningful.

### Alpha knowledge as quality gates

`qua-trade` does not create alpha, but it must understand alpha well enough to
avoid accepting fake or unusable alpha. Alpha can come from structural pressure,
behavioral bias, statistical relationships, information advantages, or execution
discipline. It can later decay through crowding, market-structure change, or its
own trading impact.

V3 compresses that knowledge into gates:

- truth gates: significance, multiple-testing correction, out-of-sample
  evidence, and residual alpha after known risk factors
- decay gates: validity windows, invalidation monitors, live/backtest drift, and
  crowding signals
- capacity gates: `estimated_capacity` versus `target_aum`
- lifecycle gates: revalidation, expiry, and retirement states

This lets the validator respond to alpha's life cycle without taking over alpha
research.

## 4. Context Diagram

```mermaid
graph TD
    classDef producer fill:#ffe9f6,stroke:#8a3f6c,stroke-width:1px;
    classDef validator fill:#e7efff,stroke:#315aa6,stroke-width:2px;
    classDef artifact fill:#f5f5f5,stroke:#555,stroke-width:1px;
    classDef policy fill:#fff5da,stroke:#8c6b2e,stroke-width:1px;
    classDef downstream fill:#ecf8ef,stroke:#3e7a4a,stroke-width:1px;
    classDef archive fill:#f4f0e8,stroke:#8c6b2e,stroke-width:1px;

    DS[DataSnapshot]:::artifact --> P[Producer System]:::producer
    P --> C[Candidate Artifact]:::artifact
    C --> I[Integrity Check\nhash + provenance]:::validator
    I --> QT[qua-trade Acceptance Validator]:::validator
    AC[alpha_class Threshold Table]:::policy --> QT
    RP[Risk Factor Model Version]:::policy --> QT
    CP[Capacity Policy]:::policy --> QT
    QT --> V[AcceptanceVerdict\nvalidity + findings]:::artifact
    QT --> A[AuditArtifact]:::archive
    V --> L[AlphaLifecycleRecord\nstate + eligibility]:::artifact
    ME[Live / Paper Monitoring Evidence]:::artifact --> L
    L --> D{eligible now?}:::validator
    D -->|yes| IB[Intent Inbox Boundary]:::downstream
    D -->|expired or tripped| RV[Revalidation Required]:::validator
    RV --> C
    D -->|retired| ARC[(Artifact Archive)]:::archive
    IB --> R[Risk Gateway Boundary]:::downstream
    R --> B[Broker / Execution Boundary]:::downstream
    B --> REC[Reconciliation Boundary]:::downstream

    C -. immutable input .-> ARC
    V -. verdict evidence .-> ARC
    L -. lifecycle events .-> ARC
    A -. audit evidence .-> ARC
```

The green downstream nodes are context, not `qua-trade` implementation scope.
They show why a validator verdict must remain distinct from an execution
instruction. The lifecycle record is still inside `qua-trade`; it governs alpha
quality eligibility, not broker execution.

## 5. Components

### 5.1 Producer System

The producer is any system that creates candidate output for acceptance:

- an AI decision workflow
- an algorithmic strategy engine
- a simulation service
- a manual fixture author
- a future engine that satisfies the same public contract

The producer must submit candidate artifacts through a public contract. It does
not get special treatment based on its internal architecture. A producer that
uses prompts, a Python simulator, a hosted service, or a human-authored fixture
is evaluated by the same suite when the observable artifact is the same.

### 5.2 Candidate Artifact

A candidate artifact is the immutable input to an acceptance suite. Existing
examples include:

- decision request and response artifacts
- HTTP simulation run responses
- Lynch handoff payloads
- market-data-backed simulation outputs

Each candidate should carry or reference:

- `artifact_id`
- `artifact_type`
- `schema_version`
- `produced_by`
- `produced_at`
- `candidate_hash`
- `input_hash`
- `alpha_class`
- `alpha_id` when the candidate updates or revalidates an existing alpha
- parent or source artifact references
- evidence references
- raw response reference when applicable

Example:

```yaml
CandidateArtifact:
  schema_version: "2026.06.v3"
  source: "producer-system"
  candidate_hash: "<hash>"
  alpha_id: "<stable alpha id | null>"
  alpha_class: structural | behavioral | statistical
  evidence:
    mechanism: "<short claim>"
    t_stat: <float | null>
    trials_count: <integer | null>
    multiple_testing_correction: "<method | null>"
    out_of_sample: <bool | null>
    backtest_window: "<range | null>"
    risk_factor_model: "<model/version | null>"
    risk_adjusted_alpha: <float | null>
    risk_adjusted_t_stat: <float | null>
    tail_scenario: "<bad-regime description | null>"
    invalidation_monitor: "<rule | null>"
    crowding_metric: "<metric/ref | null>"
    estimated_capacity: "<money amount | null>"
    target_aum: "<money amount | null>"
```

`alpha_class` is producer-declared. `qua-trade` does not infer why the alpha was
proposed. It checks that the declared class is supported by the contract's
required evidence shape.

The alpha evidence fields compress the alpha knowledge base into acceptance
language:

- `t_stat`, `trials_count`, `multiple_testing_correction`, and
  `out_of_sample` address whether the result may be luck or p-hacking.
- `risk_factor_model`, `risk_adjusted_alpha`, `risk_adjusted_t_stat`, and
  `tail_scenario` address whether the apparent alpha is only disguised risk
  premium.
- `invalidation_monitor` and `crowding_metric` address decay and crowding.
- `estimated_capacity` and `target_aum` address whether the alpha is usable at
  the intended size.

Capacity is orthogonal to truth. A candidate can be statistically real and still
be unusable for a target account size. For small-account use, contracts may allow
a lightweight capacity declaration instead of institutional-grade market-impact
modeling, but the declaration still has to close against `target_aum`.

### 5.3 Alpha-Class Closure Checks

Alpha-class checks are lightweight closure checks, not alpha research review.
They answer:

```text
Given the producer's declared alpha_class,
does the candidate provide the evidence required for that class?
```

They do not answer:

```text
Was this alpha idea clever?
Is this the right signal?
Would qua-trade have proposed this trade?
```

Default threshold table:

| alpha_class | Root cause claim | Minimum significance | Required evidence | Default verdict tendency |
|---|---|---|---|---|
| `structural` | forced buying/selling pressure, liquidity compensation, or durable business mechanism | `t >= 2` | mechanism statement, source refs, validity window, capacity declaration | PASS when all gates pass |
| `behavioral` | human bias such as underreaction, momentum, panic, or forced behavior | `t >= 3` | out-of-sample evidence, risk-adjusted alpha, tail scenario, drawdown check, capacity declaration | CONDITIONAL when crowded or tail risk is unresolved |
| `statistical` | historical relationship without durable mechanism | `t >= 4` plus multiple-testing correction | out-of-sample or paper/live validation, risk-adjusted alpha, invalidation monitor, capacity declaration | CONDITIONAL by default |

The table is a contract-controlled configuration surface. Adding a new class or
changing thresholds is a contract change, not an implementation tweak hidden in
the verdict engine.

Risk-residual rule:

- `behavioral` and `statistical` candidates must provide `risk_factor_model`,
  `risk_adjusted_alpha`, and `risk_adjusted_t_stat`.
- If raw `t_stat` passes but residual alpha is non-positive or not significant
  under the declared factor model, the candidate should not receive `PASS`.
- `structural` candidates may use qualitative mechanism evidence, but a
  contract can still require residual checks for mature or high-size use.

Capacity rule:

- `estimated_capacity` and `target_aum` are required evidence fields for alpha
  eligibility, even when the check is lightweight.
- If `target_aum <= estimated_capacity`, capacity is closed for the declared
  target size.
- If `target_aum > estimated_capacity`, the default response is
  `CONDITIONAL` with a condition to reduce `target_aum` or resubmit a stronger
  capacity model.
- If capacity evidence is missing, the default response is `CONDITIONAL`, not
  automatic `PASS`.
- A capacity problem says "not suitable at this size"; it does not by itself say
  the alpha is false.

### 5.4 qua-trade Acceptance Validator

The validator has nine internal responsibilities:

1. **Integrity validation**: verify candidate hash, provenance, and replay
   status before structural validation.
2. **Contract loading**: select the versioned suite, threshold table, and schema
   that apply to the candidate.
3. **Structural validation**: verify required fields, data types, enum values,
   and schema-level invariants.
4. **Alpha-closure validation**: verify that `alpha_class` and evidence shape
   are internally consistent without judging alpha creativity.
5. **Risk-residual validation**: verify declared residual-alpha evidence after
   known risk factor adjustment, where required by class and contract.
6. **Capacity validation**: compare `target_aum` with `estimated_capacity` and
   emit suitability findings for the declared size.
7. **Semantic validation**: verify suite rules such as provenance, timing,
   reproducibility, no-lookahead behavior, simulation output shape, and
   contract-specific findings.
8. **Verdict emission**: produce a structured verdict and audit artifact.
9. **Lifecycle transition**: create or update `AlphaLifecycleRecord` using the
   verdict, validity, capacity status, monitoring triggers, and revalidation
   rules.

The validator must not embed producer repair advice. Findings should describe
what failed and where the evidence is; they should not prescribe producer
implementation paths.

### 5.5 AcceptanceVerdict

`AcceptanceVerdict` is the primary output artifact and must be self-contained.

Allowed verdict states:

```text
PASS
CONDITIONAL
FAIL
```

The verdict should include:

- `verdict`
- `contract_version`
- `alpha_class`
- `validity`
- `candidate_hash`
- risk-residual status
- capacity status
- lifecycle record reference
- candidate artifact reference
- finding codes
- human-readable finding summaries
- machine-readable failure metadata
- audit reference
- generated timestamp

Example:

```yaml
AcceptanceVerdict:
  verdict: PASS | CONDITIONAL | FAIL
  contract_version: "2026.06.v3"
  alpha_class: structural | behavioral | statistical
  validity:
    issued_at: "<timestamp>"
    expires_after: "<duration>"
    invalidate_if:
      - "live PnL deviates from backtest beyond threshold"
      - "risk_adjusted_alpha falls below threshold"
      - "target_aum exceeds estimated_capacity"
  risk_residual:
    status: pass | conditional | fail | not_required
    factor_model: "<model/version | null>"
  capacity:
    status: pass | conditional | fail
    estimated_capacity: "<money amount | null>"
    target_aum: "<money amount | null>"
  findings: []
  candidate_hash: "<hash>"
  audit_ref: "audit://..."
  lifecycle_ref: "alpha-lifecycle://..."
```

`validity.expires_after` is required. When a verdict expires, it is invalid for
downstream eligibility. Downstream systems must request a new validation run
instead of treating the old verdict as a warning.

The verdict is immutable. If a downstream system rejects an accepted intent
because of account risk, that creates a downstream lifecycle artifact; it does
not rewrite the `qua-trade` verdict.

### 5.6 AlphaLifecycleRecord

`AlphaLifecycleRecord` is the durable quality lifecycle record for an alpha. It
tracks whether an alpha is currently eligible for downstream consideration and
why. It does not track broker orders, fills, account positions, or realized
portfolio ledger state.

Allowed lifecycle states:

```text
SUBMITTED
VALIDATING
REJECTED
CONDITIONALLY_ACCEPTED
ACCEPTED
LIVE_ELIGIBLE
MONITORING
REVALIDATION_REQUIRED
EXPIRED
RETIRED
```

Typical fields:

```yaml
AlphaLifecycleRecord:
  alpha_id: "<stable alpha id>"
  current_state: SUBMITTED | VALIDATING | REJECTED | CONDITIONALLY_ACCEPTED |
    ACCEPTED | LIVE_ELIGIBLE | MONITORING | REVALIDATION_REQUIRED | EXPIRED |
    RETIRED
  current_eligibility: eligible | ineligible | conditional
  contract_version: "2026.06.v3"
  latest_candidate_hash: "<hash>"
  latest_verdict_ref: "verdict://..."
  validity:
    issued_at: "<timestamp>"
    expires_after: "<duration>"
  revalidation:
    required_after: "<timestamp | null>"
    triggers:
      - "expired validity"
      - "live PnL deviates from backtest beyond threshold"
      - "risk_adjusted_alpha falls below threshold"
      - "target_aum exceeds estimated_capacity"
      - "crowding metric crosses threshold"
  capacity_snapshot:
    estimated_capacity: "<money amount | null>"
    target_aum: "<money amount | null>"
  residual_snapshot:
    risk_factor_model: "<model/version | null>"
    risk_adjusted_alpha: <float | null>
  state_history_ref: "audit://..."
```

Lifecycle transition rules:

- `PASS` can create `ACCEPTED`, then `LIVE_ELIGIBLE` while validity and
  lifecycle rules remain satisfied.
- `CONDITIONAL` creates `CONDITIONALLY_ACCEPTED`; it cannot become
  `LIVE_ELIGIBLE` until the condition is satisfied. If satisfying the condition
  changes candidate content, the producer must resubmit.
- Expired validity moves the record to `EXPIRED` and makes downstream
  eligibility false.
- Monitoring trips move the record to `REVALIDATION_REQUIRED`, even if the
  original verdict was `PASS`.
- Repeated revalidation failure, vanished mechanism, or residual alpha collapse
  can move the record to `RETIRED`.
- A new validation appends a new state event. It does not rewrite prior verdicts
  or prior lifecycle events.

This lifecycle is how `qua-trade` understands alpha's life: discovery stays with
the producer, but quality eligibility, expiry, revalidation, decay response,
capacity suitability, and retirement stay with `qua-trade`.

### 5.7 AuditArtifact

An audit artifact is the durable explanation for a verdict. It should make the
verdict reproducible without requiring access to producer internals.

Typical contents:

- input hash and raw input reference
- candidate hash validation result
- schema version, contract version, and suite version
- alpha-class threshold table version
- risk factor model version and residual-alpha evidence
- capacity evidence and target-size comparison
- lifecycle state transition and trigger metadata
- command or HTTP request metadata
- validation findings
- timing and timeout metadata
- determinism replay evidence where relevant
- reference fixture comparison where relevant
- exported schema or fixture paths where relevant

### 5.8 Downstream Consumers

Downstream consumers begin after `AcceptanceVerdict` and
`AlphaLifecycleRecord`.

They may include:

- `Intent Inbox`: human review and confirmation
- `Risk Gateway`: account, product, exposure, and kill-switch approval
- `Broker / Execution Gateway`: broker-specific order translation
- `Reconciliation`: fills, fees, cash, positions, and archive state

These systems must treat `AcceptanceVerdict` and `AlphaLifecycleRecord` as
eligibility evidence only. They must not treat them as user consent, account
approval, or broker authority.

Downstream consumers must check lifecycle eligibility before use. Expired,
retired, or revalidation-required alpha records must stop the flow and return to
producer resubmission or lifecycle review.

## 6. Data Flow

The full trading workflow may include many stages, but `qua-trade` owns only the
acceptance portion.

```text
DataSnapshot
  -> Candidate Artifact
  -> Integrity Check
  -> Alpha-Class Closure Check
  -> Risk-Residual Check
  -> Capacity Check
  -> AcceptanceVerdict
  -> AlphaLifecycleRecord
  -> Lifecycle Eligibility Check
  -> IntentDraft boundary
  -> UserDecision
  -> RiskGateway
  -> OrderTicket
  -> Broker
  -> ExecutionReport
  -> Reconciliation
```

`qua-trade` owns:

```text
Candidate Artifact
  -> Integrity Check
  -> Alpha-Class Closure Check
  -> Risk-Residual Check
  -> Capacity Check
  -> AcceptanceVerdict
  -> AlphaLifecycleRecord
  -> Revalidation / Expiry / Retirement Loop
  -> AuditArtifact
```

It may read or validate references to `DataSnapshot` when a suite requires
provenance or lookahead checks. It may also read live or paper monitoring
evidence when lifecycle rules require revalidation. It does not own the later
intent, risk, broker, or reconciliation lifecycle.

Lifecycle monitoring flow:

```text
AlphaLifecycleRecord
  -> Monitoring Evidence
  -> Trigger Evaluation
  -> LIVE_ELIGIBLE | MONITORING | REVALIDATION_REQUIRED | EXPIRED | RETIRED
  -> Eligibility Snapshot for downstream consumers
```

This flow reflects alpha reality: validation is not a one-time ceremony. Alpha
can decay, become crowded, lose residual return, or become too small for the
target size.

## 7. Failure Handling

Failures are first-class outputs.

| Failure class | Validator response | Ownership |
|---|---|---|
| Tampered or replayed artifact | `FAIL` with hash/provenance finding | `qua-trade` |
| Schema invalid | `FAIL` with schema finding | `qua-trade` |
| Alpha-class evidence not closed | `FAIL` or `CONDITIONAL` with alpha-closure finding | `qua-trade` |
| Missing evidence | `FAIL` or `CONDITIONAL` with evidence finding | `qua-trade` |
| Risk-adjusted alpha missing when required | `FAIL` with residual-risk finding | `qua-trade` |
| Risk-adjusted alpha not positive or not significant | `FAIL` or strong `CONDITIONAL` with risk-premium finding | `qua-trade` |
| Tail scenario missing when required | `CONDITIONAL` or `FAIL` with tail-risk finding | `qua-trade` |
| Capacity evidence missing | `CONDITIONAL` with capacity finding | `qua-trade` |
| `target_aum` exceeds `estimated_capacity` | `CONDITIONAL` with reduced-size condition, or `FAIL` if contract disallows use | `qua-trade` |
| Lookahead risk | `FAIL` with timing/provenance finding | `qua-trade` |
| Simulation output drift | `FAIL` with output-shape finding | `qua-trade` |
| Candidate timeout | `FAIL` with timeout metadata | `qua-trade` |
| Non-deterministic verdict | `FAIL` or CI failure with determinism finding | `qua-trade` |
| Lifecycle monitor trips | move alpha to `REVALIDATION_REQUIRED` with trigger evidence | `qua-trade` |
| Verdict or lifecycle expires | move alpha to `EXPIRED`; downstream eligibility false | `qua-trade` |
| Alpha repeatedly fails revalidation | move alpha to `RETIRED` with retirement evidence | `qua-trade` |
| Producer cannot meet bar | Contract/versioning discussion, not repair plan | shared negotiation |
| Downstream consumes expired lifecycle | downstream must stop and request fresh eligibility | downstream |
| User rejects intent | downstream lifecycle artifact | downstream |
| Risk gateway blocks trade | downstream lifecycle artifact | downstream |
| Broker rejects order | downstream lifecycle artifact | downstream |

The important invariant is that every rejection has an artifact trail. A failed
candidate should be inspectable later with enough metadata to reproduce the
verdict or explain why reproduction is impossible.

## 8. Trust Boundary and Threat Model

`qua-trade` credibility depends on explicit trust assumptions.

`qua-trade` trusts:

- the contract version publication process
- the immutability of published contract versions
- its own append-only audit store
- its own deterministic verdict engine for a pinned contract version
- its own alpha lifecycle store and transition engine for a pinned contract
  version

`qua-trade` does not trust:

- a producer's claim that a candidate is already compliant
- producer internals beyond the declared public artifact
- producer-declared `alpha_class` without matching evidence shape
- producer-declared residual alpha without the required factor-model reference
- producer-declared capacity without the required target-size comparison
- candidate artifact integrity before hash and provenance validation
- downstream events as a reason to rewrite an emitted verdict
- downstream eligibility claims that bypass the lifecycle record

Design principle: trust assumptions must be visible and testable. Any new suite
should state what it newly trusts, what it refuses to trust, and what audit
evidence proves the boundary was enforced.

## 9. Contract Versioning and Drift Control

Contracts must be versioned because acceptance criteria are part of the public
surface. A candidate is evaluated against the contract version selected by the
suite invocation, not against whatever rules happen to exist later.

Versioned material includes:

- prose contract documents
- pydantic models
- exported JSON Schemas
- alpha-class threshold tables
- risk factor model requirements
- capacity policy thresholds
- validity semantics
- lifecycle state schemas and transition rules
- reference fixtures
- verdict engines
- lifecycle transition engines
- regression tests

If prose and code disagree, the verdict engine is the source of truth for the
current observed behavior and the documentation must be corrected. To prevent
silent drift, this rule should become enforceable:

- schema or engine changes must bump contract version and update a changelog
- CI must verify exported JSON Schema matches pydantic models
- prose contracts must cite concrete version numbers
- prose contracts must not refer to rules as "latest" or "current"
- threshold table changes must be reviewed as contract changes
- risk factor model, residual-alpha threshold, capacity-policy, or lifecycle
  trigger changes must be reviewed as contract changes

## 10. Repository Mapping

Current `qua-trade` files map to this architecture:

| Architectural role | Current location |
|---|---|
| CLI acceptance entry points | `src/qua_trade/cli.py` |
| Contract models | `src/qua_trade/contracts/` |
| Exported JSON Schemas | `docs/contracts/` |
| HTTP black-box suite | `src/qua_trade/suites/simulation/http_suite.py` |
| Decision / handoff suites | `src/qua_trade/suites/decision/` |
| Reference simulator | `src/qua_trade/reference/simulator.py` |
| Full-window market data artifact | `data/quant_trading_acceptance/us_daily_2021_2024/` |
| Simulation acceptance docs | `docs/quant_trading_acceptance/` |
| Regression tests | `tests/` |
| Role-boundary companion doc | `docs/validator_role.md` |
| Alpha lifecycle architecture | `low_coupling_architecture.md` |

The most important existing boundary is the HTTP candidate suite: it validates
candidate behavior through public HTTP endpoints and schema checks, not through
candidate imports.

## 11. Acceptance Surface Requirements

Every new suite added to `qua-trade` should provide:

1. A contract document that states MUST and SHOULD rules.
2. A versioned schema or model for public input and output.
3. A reference fixture that passes the suite.
4. A verdict engine that emits structured findings.
5. Regression tests covering pass, fail, and high-risk drift cases.
6. An audit path that preserves input references and finding evidence.
7. A clear out-of-scope statement that avoids producer implementation advice.
8. A determinism test: run the same candidate twice against the same contract
   version and assert identical verdict and findings.
9. Integrity tests for candidate hash mismatch and replay attempts.
10. Alpha-class closure tests for each supported `alpha_class`.
11. Validity tests proving expired verdicts are rejected by downstream
    eligibility checks.
12. Risk-residual tests proving known factor exposure cannot masquerade as
    residual alpha.
13. Capacity tests proving `target_aum` above `estimated_capacity` cannot pass
    silently.
14. Lifecycle transition tests for `LIVE_ELIGIBLE`, `REVALIDATION_REQUIRED`,
    `EXPIRED`, and `RETIRED`.
15. Monitoring-trigger tests for live/backtest drift, residual-alpha collapse,
    crowding, and capacity mismatch.

This keeps each suite small enough to understand independently and stable
enough for multiple producers to target without coupling to one producer stack.

## 12. Non-Goals

This architecture does not design:

- prompt templates
- producer repair workflows
- alpha discovery logic
- alpha model internals
- producer-owned alpha research notebooks or feature engineering
- broker-specific order payloads
- account policy configuration
- live trading approval UX
- portfolio reconciliation storage
- automated order placement
- post-order trade lifecycle state

Those may be designed in their owning systems. `qua-trade` should only define
the acceptance artifacts those systems may consume.

## 13. Completion Criteria for This Architecture

The architecture is complete when future readers can answer:

- What does `qua-trade` own?
- What does it explicitly not own?
- What artifact enters the validator?
- What artifact leaves the validator?
- Why is a `PASS` not a trade instruction?
- What makes an `AcceptanceVerdict` self-contained?
- What does `validity` mean, and what happens when it expires?
- Who satisfies a `CONDITIONAL` condition?
- When must condition satisfaction trigger a new validation run?
- What does `alpha_class` control?
- What alpha closure checks are allowed without judging alpha logic?
- What evidence proves the candidate is not merely disguised risk premium?
- What happens when `risk_adjusted_alpha` fails after raw `t_stat` passes?
- How does `target_aum` compare with `estimated_capacity`?
- What lifecycle state is the alpha in now?
- When does an alpha become `REVALIDATION_REQUIRED`, `EXPIRED`, or `RETIRED`?
- Why is lifecycle control inside `qua-trade` while trade execution remains
  downstream?
- How are hash, provenance, and replay failures handled?
- How are failures preserved?
- Which repo files implement or document the current acceptance surfaces?

If a future section starts telling a producer how to modify prompts, routing,
simulators, broker adapters, account policy, or alpha logic, it belongs outside
this architecture document.
