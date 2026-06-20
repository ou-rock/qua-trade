# Qua-Trade Low-Coupling Acceptance Architecture

This document defines the low-coupling architecture for `qua-trade`.
`qua-trade` is an acceptance validator, not a trading orchestrator. Its job is
to decide whether producer output satisfies published contracts, then emit
verdict and audit artifacts that downstream systems can consume.

The design is intentionally narrow:

- `qua-trade` owns WHAT passes acceptance.
- Producer systems own HOW candidate output is generated.
- Downstream trading systems own HOW accepted output is reviewed, risk-checked,
  executed, reconciled, and archived.

The boundary matters because an acceptance validator loses leverage when it
starts prescribing producer implementation paths or broker execution behavior.
The clean contract is: produce a candidate artifact, submit it through a black
box acceptance surface, receive a verdict artifact.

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

## 2. Ownership Boundary

`qua-trade` owns:

- Contract documents that define accepted output.
- Versioned schemas for public request, response, and artifact shapes.
- Reference fixtures that demonstrate compliant output.
- Verdict engines that produce `PASS`, `CONDITIONAL`, or `FAIL`.
- Black-box acceptance surfaces, including HTTP candidate validation.
- Regression tests that keep contracts, fixtures, and verdict behavior aligned.
- Audit records that explain each verdict without relying on producer internals.

`qua-trade` does not own:

- Producer prompts, model choices, routing, retry logic, or simulator design.
- Producer-side implementation plans, effort estimates, or repair recipes.
- Risk gateway policy, account-level limits, or kill-switch implementation.
- Broker adapters, order placement, order retries, or broker reconciliation.
- Portfolio ledger state after downstream execution.

This is the same role boundary described in
`docs/validator_role.md`: `qua-trade` states the bar and records the evidence;
the producer decides how to meet the bar.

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
perform user confirmation, account risk checks, broker translation,
idempotency, and reconciliation before any real order can exist.

### Audit-first failure handling

Every failure path produces durable evidence: schema errors, timing failures,
missing evidence, lookahead risk, output drift, timeout metadata, or downstream
lifecycle state. Nothing disappears silently.

## 4. Context Diagram

```mermaid
graph TD
    classDef producer fill:#ffe9f6,stroke:#8a3f6c,stroke-width:1px;
    classDef validator fill:#e7efff,stroke:#315aa6,stroke-width:2px;
    classDef artifact fill:#f5f5f5,stroke:#555,stroke-width:1px;
    classDef downstream fill:#ecf8ef,stroke:#3e7a4a,stroke-width:1px;
    classDef archive fill:#f4f0e8,stroke:#8c6b2e,stroke-width:1px;

    DS[DataSnapshot]:::artifact --> P[Producer System]:::producer
    P --> C[Candidate Artifact]:::artifact
    C --> QT[qua-trade Acceptance Validator]:::validator
    QT --> V[AcceptanceVerdict]:::artifact
    QT --> A[AuditArtifact]:::archive
    V --> I[Intent Inbox Boundary]:::downstream
    I --> R[Risk Gateway Boundary]:::downstream
    R --> B[Broker / Execution Boundary]:::downstream
    B --> REC[Reconciliation Boundary]:::downstream

    C -. immutable input .-> ARC[(Artifact Archive)]:::archive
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
- `input_hash`
- parent or source artifact references
- evidence references
- raw response reference when applicable

### 5.3 qua-trade Acceptance Validator

The validator has four internal responsibilities:

1. **Contract loading**: select the versioned suite and schema that apply to the
   candidate.
2. **Structural validation**: verify required fields, data types, enum values,
   and schema-level invariants.
3. **Semantic validation**: verify suite rules such as provenance, timing,
   reproducibility, no-lookahead behavior, simulation output shape, and
   contract-specific findings.
4. **Verdict emission**: produce a structured verdict and audit artifact.

The validator must not embed producer repair advice. Findings should describe
what failed and where the evidence is; they should not prescribe producer
implementation paths.

### 5.4 AcceptanceVerdict

`AcceptanceVerdict` is the primary output artifact.

Allowed verdict states:

```text
PASS
CONDITIONAL
FAIL
```

The verdict should include:

- accepted contract and schema versions
- candidate artifact reference
- verdict state
- finding codes
- human-readable finding summaries
- machine-readable failure metadata
- audit reference
- generated timestamp

The verdict is immutable. If a downstream system rejects an accepted intent
because of account risk, that creates a downstream lifecycle artifact; it does
not rewrite the `qua-trade` verdict.

### 5.5 AuditArtifact

An audit artifact is the durable explanation for a verdict. It should make the
verdict reproducible without requiring access to producer internals.

Typical contents:

- input hash and raw input reference
- schema version and suite version
- command or HTTP request metadata
- validation findings
- timing and timeout metadata
- reference fixture comparison where relevant
- exported schema or fixture paths where relevant

### 5.6 Downstream Consumers

Downstream consumers begin after `AcceptanceVerdict`.

They may include:

- `Intent Inbox`: human review and confirmation
- `Risk Gateway`: account, product, exposure, and kill-switch approval
- `Broker / Execution Gateway`: broker-specific order translation
- `Reconciliation`: fills, fees, cash, positions, and archive state

These systems must treat `AcceptanceVerdict` as eligibility evidence only. They
must not treat it as user consent, account approval, or broker authority.

## 6. Data Flow

The full trading workflow may include many stages, but `qua-trade` owns only the
acceptance portion.

```text
DataSnapshot
  -> Candidate Artifact
  -> AcceptanceVerdict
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
| Schema invalid | `FAIL` with schema finding | `qua-trade` |
| Missing evidence | `FAIL` or `CONDITIONAL` with evidence finding | `qua-trade` |
| Lookahead risk | `FAIL` with timing/provenance finding | `qua-trade` |
| Simulation output drift | `FAIL` with output-shape finding | `qua-trade` |
| Candidate timeout | `FAIL` with timeout metadata | `qua-trade` |
| Producer cannot meet bar | Contract/versioning discussion, not repair plan | shared negotiation |
| User rejects intent | downstream lifecycle artifact | downstream |
| Risk gateway blocks trade | downstream lifecycle artifact | downstream |
| Broker rejects order | downstream lifecycle artifact | downstream |

The important invariant is that every rejection has an artifact trail. A failed
candidate should be inspectable later with enough metadata to reproduce the
verdict or explain why reproduction is impossible.

## 8. Contract Versioning

Contracts must be versioned because acceptance criteria are part of the public
surface. A candidate is evaluated against the contract version selected by the
suite invocation, not against whatever rules happen to exist later.

Versioned material includes:

- prose contract documents
- pydantic models
- exported JSON Schemas
- reference fixtures
- verdict engines
- regression tests

If prose and code disagree, the verdict engine is the source of truth and the
documentation must be corrected. If the acceptance bar itself changes, publish a
new contract version or a clearly marked revision.

## 9. Repository Mapping

Current `qua-trade` files already map to this architecture:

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

## 10. Acceptance Surface Requirements

Every new suite added to `qua-trade` should provide:

1. A contract document that states MUST and SHOULD rules.
2. A versioned schema or model for public input and output.
3. A reference fixture that passes the suite.
4. A verdict engine that emits structured findings.
5. Regression tests covering pass, fail, and high-risk drift cases.
6. An audit path that preserves input references and finding evidence.
7. A clear out-of-scope statement that avoids producer implementation advice.

This keeps each suite small enough to understand independently and stable
enough for multiple producers to target without coupling to one producer stack.

## 11. Non-Goals

This architecture does not design:

- prompt templates
- producer repair workflows
- broker-specific order payloads
- account policy configuration
- live trading approval UX
- portfolio reconciliation storage
- automated order placement

Those may be designed in their owning systems. `qua-trade` should only define
the acceptance artifacts those systems may consume.

## 12. Completion Criteria for This Architecture

The architecture is complete when future readers can answer:

- What does `qua-trade` own?
- What does it explicitly not own?
- What artifact enters the validator?
- What artifact leaves the validator?
- Why is a `PASS` not a trade instruction?
- How are failures preserved?
- Which repo files implement or document the current acceptance surfaces?

If a future section starts telling a producer how to modify prompts, routing,
simulators, broker adapters, or account policy, it belongs outside this
architecture document.
