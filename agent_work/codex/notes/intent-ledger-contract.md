# Intent Ledger Contract

This document defines `Intent` as the final human-facing output of the trading workflow.

An Intent is a **trade application**, not a broker order. Humans review Intents; systems validate, route, execute, reconcile, and archive them.

## Position in the System

```text
Decision System
  produces recommendation + evidence
  |
  v
qua-trade
  validates recommendation
  |
  v
Risk Gate
  bounds size and account risk
  |
  v
Intent Inbox
  shows human-readable Intent Cards
  |
  v
Execution Gateway
  submits approved broker orders
  |
  v
Intent Ledger / Archive
  records lifecycle, actual outcome, and review
```

## Core Rule

Every Intent must answer:

```text
Where did it come from?
What does it propose?
Why does it exist?
What is the expected gain and loss?
Which gates did it pass or fail?
What did the human decide?
Was it executed?
What actually happened?
Why and when was it archived?
```

No Intent may disappear. Every Intent ends in the archive.

## Minimal Intent Object

```json
{
  "intent_id": "intent-20260619-001",
  "created_at": "2026-06-19T10:00:00Z",
  "source": {
    "system": "handoff-protocol",
    "strategy": "business-profile-value-v1",
    "trigger": "daily_scan",
    "request_id": "eval-001",
    "input_snapshot_id": "snap-abc123"
  },
  "proposal": {
    "action": "buy",
    "symbol": "AAPL.US",
    "max_notional": 500,
    "target_weight": 0.03,
    "order_type": "limit",
    "limit_price": 190.5,
    "expires_at": "2026-06-19T20:00:00Z"
  },
  "expected_outcome": {
    "base_case_return_pct": 8.0,
    "bull_case_return_pct": 18.0,
    "bear_case_return_pct": -6.0,
    "max_loss_pct": -8.0,
    "time_horizon_days": 60,
    "invalidation": "fundamental thesis weakens or price breaks the risk limit"
  },
  "evidence": {
    "qua_trade_verdict": "PASS",
    "confidence": 0.72,
    "reasons": ["valuation acceptable", "risk gate passed"],
    "risks": ["earnings volatility", "sector concentration"],
    "references": []
  },
  "gates": {
    "qua_trade": {
      "status": "passed",
      "checked_at": "2026-06-19T10:01:10Z",
      "findings": []
    },
    "risk_gate": {
      "status": "passed",
      "checked_at": "2026-06-19T10:01:20Z",
      "constraints": {
        "max_notional": 500,
        "cash_required": 500,
        "cash_after_min": 1000
      }
    }
  },
  "lifecycle": {
    "status": "waiting_user_confirmation",
    "history": [
      {
        "timestamp": "2026-06-19T10:01:00Z",
        "status": "generated",
        "actor": "decision_system"
      },
      {
        "timestamp": "2026-06-19T10:01:10Z",
        "status": "qua_trade_passed",
        "actor": "qua-trade"
      },
      {
        "timestamp": "2026-06-19T10:01:20Z",
        "status": "risk_gate_passed",
        "actor": "risk_gate"
      }
    ]
  },
  "user_decision": {
    "decision": null,
    "decided_at": null,
    "note": null
  },
  "execution": {
    "order_id": null,
    "broker": null,
    "submitted_at": null,
    "status": null
  },
  "actual_outcome": {
    "filled_quantity": null,
    "average_price": null,
    "fees": null,
    "realized_pnl": null,
    "unrealized_pnl": null,
    "return_pct": null,
    "max_drawdown_pct": null
  },
  "archive": {
    "archived_at": null,
    "archive_reason": null,
    "review": null
  }
}
```

## Lifecycle States

```text
generated
qua_trade_passed
qua_trade_failed
risk_gate_passed
risk_gate_blocked
waiting_user_confirmation
user_confirmed
user_rejected
user_modified
expired
submitted_to_broker
partially_filled
filled
broker_rejected
cancelled
reconciled
archived
```

Allowed high-level path:

```text
generated
  -> qua_trade_passed | qua_trade_failed
  -> risk_gate_passed | risk_gate_blocked
  -> waiting_user_confirmation
  -> user_confirmed | user_rejected | user_modified | expired
  -> submitted_to_broker
  -> partially_filled | filled | broker_rejected | cancelled
  -> reconciled
  -> archived
```

Failed, rejected, blocked, expired, and cancelled Intents still go to `archived`.

## Archive Reasons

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

Archive records must include:

- final status
- archive reason
- timestamp
- expected outcome snapshot
- actual outcome snapshot when available
- review note or machine-generated review summary

## Expected vs Actual Review

Every archived Intent should produce a review object.

```json
{
  "intent_id": "intent-20260619-001",
  "expected": {
    "base_case_return_pct": 8.0,
    "bear_case_return_pct": -6.0,
    "max_loss_pct": -8.0,
    "time_horizon_days": 60
  },
  "actual": {
    "realized_pnl": 32.5,
    "return_pct": 6.2,
    "max_drawdown_pct": -3.1,
    "holding_days": 43
  },
  "review": {
    "matched_expectation": true,
    "error_type": null,
    "lesson": "return was near base case and drawdown stayed inside expected range"
  }
}
```

Useful `error_type` values:

```text
overestimated_upside
underestimated_downside
bad_timing
bad_execution
risk_gate_too_loose
risk_gate_too_strict
human_rejected_winner
human_approved_loser
data_quality_issue
thesis_invalidated
```

## Human Actions

Intent Inbox should expose only bounded actions:

```text
confirm
reject
reduce_size
snooze
expire_now
request_more_evidence
```

`confirm` does not submit directly to the broker. It triggers a fresh Risk Gate check, then Execution Gateway submission if still valid.

## Safety Invariants

- Intent is not an order.
- Order is not created until user confirmation and fresh Risk Gate pass.
- Expired Intent cannot be confirmed.
- Modified Intent must receive a new lifecycle event.
- Broker submission must reference exactly one `intent_id`.
- Reconciliation must write fills, fees, cash, and position state back to the Intent.
- Negative cash without explicit authorization is a hard failure.
- Missing source, missing gates, missing expected outcome, or missing lifecycle history makes the Intent invalid.

## Product Surfaces

```text
Intent Inbox:
  active cards waiting for user decision

Intent Ledger:
  complete searchable history of all Intents

Intent Archive:
  terminal records with expected-vs-actual review
```

## Summary

```text
Decision systems generate Intents.
qua-trade and Risk Gate validate Intents.
Humans approve or reject Intents.
Execution Gateway turns approved Intents into orders.
Reconciliation and Archive prove what happened.
```
