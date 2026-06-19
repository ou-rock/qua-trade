# Data Flow Acceptance Chain

This document is the top-level data-flow contract for the trading workflow.

The problem it solves: downstream stages must not accept arbitrary JSON from upstream systems. Every stage accepts only one explicit artifact type, validates it, and emits the next artifact type.

## Core Chain

```text
Data Snapshot
  -> Decision Candidate
  -> Acceptance Verdict
  -> Intent Draft
  -> User Decision
  -> Order Ticket
  -> Execution Report
  -> Reconciled Intent
  -> Archived Review
```

No stage may skip the previous stage.

## Common Artifact Fields

Every artifact in the chain must carry these fields:

```text
artifact_id
artifact_type
parent_artifact_id
schema_version
produced_by
produced_at
input_hash
status
reject_reason
audit_ref
```

Meaning:

- `artifact_id`: stable unique ID for this object.
- `artifact_type`: one of the artifact names in this chain.
- `parent_artifact_id`: previous accepted artifact.
- `schema_version`: contract version used to validate the object.
- `produced_by`: component that produced it.
- `produced_at`: physical timestamp.
- `input_hash`: hash of the accepted parent input.
- `status`: `accepted`, `rejected`, `expired`, or `terminal`.
- `reject_reason`: explicit reason when not accepted.
- `audit_ref`: pointer to detailed evidence or audit record.

## Stage 1: Data Snapshot

Input:

```text
market data
financial filings
news or events
account read-only state
configuration
```

Accepted only if:

- source is recorded
- timestamps are recorded
- `data_cutoff_timestamp` exists
- no data is later than cutoff
- market-data adjustment basis is declared
- content hash is stable

Output:

```text
DataSnapshot
```

Reject examples:

```text
missing source
missing cutoff
future-dated filing
unknown adjustment basis
hash mismatch
```

## Stage 2: Decision Candidate

Input:

```text
DataSnapshot
```

Accepted only if:

- candidate uses only data from the snapshot
- decision includes action, symbol, confidence, evidence, risk, and rationale
- evidence references snapshot IDs or source refs
- request/response schema is valid
- response is within latency limit

Output:

```text
DecisionCandidate
```

Reject examples:

```text
schema invalid
missing rationale
missing evidence
uses data outside snapshot
timeout
```

## Stage 3: Acceptance Verdict

Input:

```text
DecisionCandidate
```

Accepted only if `qua-trade` can validate:

- schema
- evidence provenance
- C1 adjustment consistency
- C2 differential or reproducibility rules where applicable
- C3 no lookahead
- C4 no unauthorized negative cash
- C5 timeout behavior

Output:

```text
AcceptanceVerdict
```

The verdict can be:

```text
PASS
CONDITIONAL
FAIL
```

Reject examples:

```text
LOOKAHEAD_RISK
DATA_INVALID
SCHEMA_INVALID
TIMEOUT
UNREPRODUCIBLE
NEGATIVE_CASH
```

## Stage 4: Intent Draft

Input:

```text
AcceptanceVerdict
```

Accepted only if:

- verdict is `PASS`, or an explicitly allowed `CONDITIONAL`
- decision has not expired
- expected outcome is present
- proposed action has bounded size and expiry
- evidence and risks are displayable to a human

Output:

```text
IntentDraft
```

Reject examples:

```text
verdict is FAIL
missing expected outcome
missing expiry
unbounded notional
not human-readable
```

## Stage 5: User Decision

Input:

```text
IntentDraft
```

Accepted only if:

- Intent is still active
- user action is one of the allowed actions
- modification creates a new lifecycle event
- rejected or expired Intents are still archived

Allowed user actions:

```text
confirm
reject
reduce_size
snooze
expire_now
request_more_evidence
```

Output:

```text
UserDecision
```

Reject examples:

```text
Intent expired
unknown action
missing user timestamp
modification without lifecycle event
```

## Stage 6: Order Ticket

Input:

```text
confirmed UserDecision
```

Accepted only if Risk Gate passes a fresh check:

- cash is sufficient
- max position is respected
- max sector/theme exposure is respected
- daily loss limit not breached
- kill switch is off
- no duplicate active order exists
- price and expiry are still valid

Output:

```text
OrderTicket
```

Reject examples:

```text
cash insufficient
position limit exceeded
kill switch active
duplicate order
Intent expired
limit price stale
```

## Stage 7: Execution Report

Input:

```text
OrderTicket
```

Accepted only if:

- broker response references the exact `order_id`
- `order_id` maps to exactly one `intent_id`
- status is one of accepted broker states
- fills include quantity, average price, fees, and timestamp

Output:

```text
ExecutionReport
```

Reject examples:

```text
unknown order_id
order_id maps to multiple Intents
missing fill price
missing fees
unsupported broker status
```

## Stage 8: Reconciled Intent

Input:

```text
ExecutionReport
```

Accepted only if:

- cash is updated
- position is updated
- fees and slippage are recorded
- realized/unrealized P&L fields are updated when applicable
- unauthorized negative cash is impossible

Output:

```text
ReconciledIntent
```

Reject examples:

```text
cash mismatch
position mismatch
fees missing
negative cash
fill cannot be tied to Intent
```

## Stage 9: Archived Review

Input:

```text
ReconciledIntent
or any terminal rejected/expired/blocked artifact
```

Accepted only if:

- terminal status is explicit
- archive reason is explicit
- expected outcome snapshot is preserved
- actual outcome snapshot is present when available
- review compares expected vs actual

Output:

```text
ArchivedReview
```

Archive reasons:

```text
filled
rejected_by_user
expired
blocked_by_risk
failed_acceptance
broker_rejected
cancelled
superseded
paper_only
manual_no_action
```

## End-to-End Trace

Every final archive must be able to answer:

```text
Which DataSnapshot did this originate from?
Which DecisionCandidate proposed it?
Why did qua-trade pass or fail it?
Why did Risk Gate pass or block it?
What did the user decide?
Was an order submitted?
What did the broker return?
How did cash and position change?
Did actual outcome match expected outcome?
What was learned?
```

## Hard Anti-Patterns

These flows are invalid:

```text
DecisionCandidate -> IntentDraft without AcceptanceVerdict
IntentDraft -> OrderTicket without UserDecision
UserDecision -> Broker without fresh Risk Gate
ExecutionReport -> Archive without Reconciliation
Any artifact -> next stage with missing parent_artifact_id
Any failed artifact disappearing without archive
```

## Summary

```text
Each stage accepts exactly one upstream artifact type.
Each stage validates before emitting the next artifact.
Each emitted artifact points back to its parent.
Each terminal path ends in Archive.
```
