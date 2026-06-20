# QUA-Trade Low-Coupling Acceptance Architecture

QUA-Trade means **Quality Unified Approval for Trade**. This document defines
the low-coupling architecture for `qua-trade`: a quality approval layer for
trade candidates.

`qua-trade` is an acceptance validator, not a trading orchestrator. It decides
whether producer output satisfies published contracts, then emits verdict and
audit artifacts that downstream systems can consume.

The v2 boundary is:

- `qua-trade` validates quality, integrity, reproducibility, and evidence
  closure.
- Producer systems own why an alpha was proposed and how candidate output is
  generated.
- Downstream trading systems own user confirmation, account risk, execution,
  reconciliation, and lifecycle archive.

The validator may run lightweight alpha-closure checks. It may verify that a
producer-declared `alpha_class` has the evidence shape required by the contract.
It must not judge the creativity of the alpha idea or take ownership of the
alpha logic.

## 1. Architectural Position

`qua-trade` sits between producer systems and downstream consumers.

```text
Producer System
  -> Candidate Artifact
  -> qua-trade Acceptance Validator
  -> AcceptanceVerdict + AuditArtifact
  -> Downstream Intent / Risk / Broker systems
```

The verdict is not an order. A `PASS` means the candidate output satisfies the
acceptance contract for the suite that evaluated it. It does not mean the
account may trade now, the user has approved the action, risk limits pass, or a
broker order should be sent.

An expired verdict is no longer eligible for downstream use. If
`AcceptanceVerdict.validity` is expired, downstream systems must treat the
verdict as invalid and require a fresh candidate submission and a new verdict.

`CONDITIONAL` has a strict ownership boundary. `qua-trade` owns the decision
that a candidate is conditionally acceptable and owns the wording of the
conditions. It does not own satisfying those conditions. If satisfying a
condition changes candidate content, the producer must resubmit the candidate
and receive a new verdict. If the condition is only downstream process
confirmation, downstream may satisfy it without a new validation run.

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

### Explicit non-executability

Acceptance output is intentionally non-executable. Downstream systems must still
perform user confirmation, account risk checks, broker translation, idempotency,
and reconciliation before any real order can exist.

### Audit-first failure handling

Every failure path produces durable evidence: schema errors, timing failures,
missing evidence, lookahead risk, output drift, timeout metadata, hash mismatch,
replay detection, or downstream lifecycle state. Nothing disappears silently.

### Deterministic verdicts

The same candidate artifact and the same contract version must produce the same
verdict and findings. Timestamps, unordered sets, concurrency, random seeds, and
external calls must not make verdict content drift. Determinism makes audit
replay, regression tests, and accountability meaningful.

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
    QT --> V[AcceptanceVerdict\nvalidity + findings]:::artifact
    QT --> A[AuditArtifact]:::archive
    V --> D{valid?}:::validator
    D -->|not expired| IB[Intent Inbox Boundary]:::downstream
    D -->|expired| ARC[(Artifact Archive)]:::archive
    IB --> R[Risk Gateway Boundary]:::downstream
    R --> B[Broker / Execution Boundary]:::downstream
    B --> REC[Reconciliation Boundary]:::downstream

    C -. immutable input .-> ARC
    V -. verdict evidence .-> ARC
    A -. audit evidence .-> ARC
```

The green downstream nodes are context, not `qua-trade` implementation scope.
They show why a validator verdict must remain distinct from an execution
instruction.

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
- parent or source artifact references
- evidence references
- raw response reference when applicable

Example:

```yaml
CandidateArtifact:
  schema_version: "2026.06"
  source: "producer-system"
  candidate_hash: "<hash>"
  alpha_class: structural | behavioral | statistical
  evidence:
    mechanism: "<short claim>"
    t_stat: <float | null>
    out_of_sample: <bool | null>
    backtest_window: "<range | null>"
    invalidation_monitor: "<rule | null>"
```

`alpha_class` is producer-declared. `qua-trade` does not infer why the alpha was
proposed. It checks that the declared class is supported by the contract's
required evidence shape.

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
| `structural` | forced buying/selling pressure or liquidity compensation | `t >= 2` | mechanism statement and source refs | PASS when all gates pass |
| `behavioral` | human bias such as underreaction or momentum | `t >= 3` | drawdown or crash scenario check | CONDITIONAL when crowded |
| `statistical` | historical relationship without mechanism | `t >= 4` plus multiple-testing correction | out-of-sample validation and invalidation monitor | CONDITIONAL by default |

The table is a contract-controlled configuration surface. Adding a new class or
changing thresholds is a contract change, not an implementation tweak hidden in
the verdict engine.

### 5.4 qua-trade Acceptance Validator

The validator has six internal responsibilities:

1. **Integrity validation**: verify candidate hash, provenance, and replay
   status before structural validation.
2. **Contract loading**: select the versioned suite, threshold table, and schema
   that apply to the candidate.
3. **Structural validation**: verify required fields, data types, enum values,
   and schema-level invariants.
4. **Alpha-closure validation**: verify that `alpha_class` and evidence shape
   are internally consistent without judging alpha creativity.
5. **Semantic validation**: verify suite rules such as provenance, timing,
   reproducibility, no-lookahead behavior, simulation output shape, and
   contract-specific findings.
6. **Verdict emission**: produce a structured verdict and audit artifact.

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
  contract_version: "2026.06"
  alpha_class: structural | behavioral | statistical
  validity:
    issued_at: "<timestamp>"
    expires_after: "<duration>"
    invalidate_if:
      - "live PnL deviates from backtest beyond threshold"
  findings: []
  candidate_hash: "<hash>"
  audit_ref: "audit://..."
```

`validity.expires_after` is required. When a verdict expires, it is invalid for
downstream eligibility. Downstream systems must request a new validation run
instead of treating the old verdict as a warning.

The verdict is immutable. If a downstream system rejects an accepted intent
because of account risk, that creates a downstream lifecycle artifact; it does
not rewrite the `qua-trade` verdict.

### 5.6 AuditArtifact

An audit artifact is the durable explanation for a verdict. It should make the
verdict reproducible without requiring access to producer internals.

Typical contents:

- input hash and raw input reference
- candidate hash validation result
- schema version, contract version, and suite version
- alpha-class threshold table version
- command or HTTP request metadata
- validation findings
- timing and timeout metadata
- determinism replay evidence where relevant
- reference fixture comparison where relevant
- exported schema or fixture paths where relevant

### 5.7 Downstream Consumers

Downstream consumers begin after `AcceptanceVerdict`.

They may include:

- `Intent Inbox`: human review and confirmation
- `Risk Gateway`: account, product, exposure, and kill-switch approval
- `Broker / Execution Gateway`: broker-specific order translation
- `Reconciliation`: fills, fees, cash, positions, and archive state

These systems must treat `AcceptanceVerdict` as eligibility evidence only. They
must not treat it as user consent, account approval, or broker authority.

Downstream consumers must check verdict validity before use. Expired verdicts
must stop the flow and return to producer resubmission.

## 6. Data Flow

The full trading workflow may include many stages, but `qua-trade` owns only the
acceptance portion.

```text
DataSnapshot
  -> Candidate Artifact
  -> Integrity Check
  -> Alpha-Class Closure Check
  -> AcceptanceVerdict
  -> Validity Check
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
  -> AcceptanceVerdict
  -> AuditArtifact
```

It may read or validate references to `DataSnapshot` when a suite requires
provenance or lookahead checks. It does not own the later intent, risk, broker,
or reconciliation lifecycle.

## 7. Failure Handling

Failures are first-class outputs.

| Failure class | Validator response | Ownership |
|---|---|---|
| Tampered or replayed artifact | `FAIL` with hash/provenance finding | `qua-trade` |
| Schema invalid | `FAIL` with schema finding | `qua-trade` |
| Alpha-class evidence not closed | `FAIL` or `CONDITIONAL` with alpha-closure finding | `qua-trade` |
| Missing evidence | `FAIL` or `CONDITIONAL` with evidence finding | `qua-trade` |
| Lookahead risk | `FAIL` with timing/provenance finding | `qua-trade` |
| Simulation output drift | `FAIL` with output-shape finding | `qua-trade` |
| Candidate timeout | `FAIL` with timeout metadata | `qua-trade` |
| Non-deterministic verdict | `FAIL` or CI failure with determinism finding | `qua-trade` |
| Producer cannot meet bar | Contract/versioning discussion, not repair plan | shared negotiation |
| Verdict expired | downstream must stop and request new validation | downstream |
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

`qua-trade` does not trust:

- a producer's claim that a candidate is already compliant
- producer internals beyond the declared public artifact
- producer-declared `alpha_class` without matching evidence shape
- candidate artifact integrity before hash and provenance validation
- downstream events as a reason to rewrite an emitted verdict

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
- validity semantics
- reference fixtures
- verdict engines
- regression tests

If prose and code disagree, the verdict engine is the source of truth for the
current observed behavior and the documentation must be corrected. To prevent
silent drift, this rule should become enforceable:

- schema or engine changes must bump contract version and update a changelog
- CI must verify exported JSON Schema matches pydantic models
- prose contracts must cite concrete version numbers
- prose contracts must not refer to rules as "latest" or "current"
- threshold table changes must be reviewed as contract changes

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

This keeps each suite small enough to understand independently and stable
enough for multiple producers to target without coupling to one producer stack.

## 12. Non-Goals

This architecture does not design:

- prompt templates
- producer repair workflows
- alpha discovery logic
- alpha model internals
- broker-specific order payloads
- account policy configuration
- live trading approval UX
- portfolio reconciliation storage
- automated order placement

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
- How are hash, provenance, and replay failures handled?
- How are failures preserved?
- Which repo files implement or document the current acceptance surfaces?

If a future section starts telling a producer how to modify prompts, routing,
simulators, broker adapters, account policy, or alpha logic, it belongs outside
this architecture document.
