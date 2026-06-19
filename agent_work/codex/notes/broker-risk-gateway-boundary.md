# Broker and Risk Gateway Boundary

This document records how the future broker system fits into the `qua-trade` trading workflow.

Existing broker concept location:

```text
/Users/pedan/hermes-agent/broker
```

Observed existing components:

```text
broker/domain.py          domain models such as TradeIntent, ExecutionPlan, ExecutionResult
broker/risk.py            broker-local RiskEngine and RiskConfig
broker/orchestrator.py    BrokerOrchestrator for planning and executing broker actions
broker/adapters/base.py   adapter contract for get_cash, get_positions, get_quote, place_order
broker/adapters/*         concrete broker adapters such as Longbridge and IBKR
broker/journal.py         event logging / trade journal
```

## Core Rule

There must be a **Risk Gateway before the broker system**.

```text
Intent Draft
  -> User Decision
  -> Risk Gateway
  -> Order Ticket
  -> Broker System
  -> Execution Report
  -> Reconciliation
```

The broker must not accept raw decisions or raw Intents. It accepts only an `OrderTicket` that has passed the external Risk Gateway.

## Two Risk Layers

Use two separate risk layers with different responsibilities.

```text
Risk Gateway:
  account-level and product-level approval before broker handoff

Broker-local RiskEngine:
  last-mile safety check inside broker orchestration before place_order
```

The broker-local `RiskEngine` in `/Users/pedan/hermes-agent/broker/risk.py` is useful, but it is not enough by itself. The external Risk Gateway is the authoritative gate that decides whether a confirmed Intent may become an Order Ticket.

## Risk Gateway Input

Risk Gateway accepts:

```text
confirmed UserDecision
IntentDraft
latest account snapshot
latest market quote snapshot
policy configuration
kill-switch state
```

It must verify:

- Intent is confirmed by the user.
- Intent is not expired.
- `qua-trade` verdict is acceptable.
- cash is sufficient after fees and slippage buffer.
- position limits are respected.
- sector/theme concentration is respected.
- daily order amount and daily loss limits are respected.
- no duplicate active order exists for the same Intent.
- kill switch is off.
- order type is allowed.
- margin, short selling, options, and market orders are allowed only if explicitly enabled.

## Risk Gateway Output

If approved, Risk Gateway emits:

```json
{
  "artifact_type": "OrderTicket",
  "artifact_id": "ticket-20260619-001",
  "parent_artifact_id": "user-decision-20260619-001",
  "intent_id": "intent-20260619-001",
  "produced_by": "risk_gateway",
  "status": "accepted",
  "symbol": "AAPL.US",
  "side": "BUY",
  "market": "US",
  "currency": "USD",
  "asset_type": "STOCK",
  "quantity": 2,
  "order_type": "LIMIT",
  "limit_price": 190.5,
  "max_notional": 500,
  "expires_at": "2026-06-19T20:00:00Z",
  "risk_checks": {
    "cash": "passed",
    "position_limit": "passed",
    "daily_limit": "passed",
    "kill_switch": "passed",
    "duplicate_order": "passed"
  },
  "audit_ref": "audit://risk/ticket-20260619-001"
}
```

If rejected, Risk Gateway emits a rejected artifact:

```json
{
  "artifact_type": "OrderTicket",
  "artifact_id": "ticket-20260619-001",
  "parent_artifact_id": "user-decision-20260619-001",
  "intent_id": "intent-20260619-001",
  "produced_by": "risk_gateway",
  "status": "rejected",
  "reject_reason": "cash insufficient after reserve and fee buffer",
  "audit_ref": "audit://risk/ticket-20260619-001"
}
```

Rejected tickets do not reach the broker. The Intent must move toward archive with `archive_reason=blocked_by_risk`.

## Broker System Input

The broker system accepts only an accepted `OrderTicket`.

It maps `OrderTicket` into broker-domain objects such as:

```text
TradeIntent
ExecutionPlan
ExecutionResult
```

The existing `/Users/pedan/hermes-agent/broker` design already has similar concepts:

```text
TradeIntent      user/order intent shape
ExecutionPlan    selected broker + quantity + order type + dry_run flag
ExecutionResult  broker execution result
```

For this workflow, the broker should treat `OrderTicket` as the upstream source of truth and preserve `intent_id` through all journal and execution records.

## Broker System Output

Broker emits:

```json
{
  "artifact_type": "ExecutionReport",
  "artifact_id": "exec-20260619-001",
  "parent_artifact_id": "ticket-20260619-001",
  "intent_id": "intent-20260619-001",
  "order_id": "broker-order-123",
  "broker": "longbridge",
  "status": "filled",
  "filled_quantity": 2,
  "average_price": 190.42,
  "fees": 1.0,
  "submitted_at": "2026-06-19T14:30:01Z",
  "filled_at": "2026-06-19T14:30:04Z",
  "raw_response_ref": "audit://broker/broker-order-123"
}
```

ExecutionReport must be passed to Reconciliation before archive.

## Broker Must Not Do These

Invalid flows:

```text
DecisionCandidate -> Broker
IntentDraft -> Broker
UserDecision -> Broker without Risk Gateway
OrderTicket rejected -> Broker
Broker ExecutionReport -> Archive without Reconciliation
```

The broker must not:

- create an order without `intent_id`.
- accept expired tickets.
- accept rejected tickets.
- silently retry in a way that creates duplicate orders.
- hide raw broker response from audit.
- update positions without reconciliation.

## Dry Run and Real Execution

Default broker mode should be dry run.

Promotion path:

```text
dry_run execution plan
  -> paper/shadow execution
  -> tiny real probe with manual confirmation
  -> controlled automated execution
```

Risk Gateway must explicitly mark whether an `OrderTicket` is:

```text
dry_run
paper
tiny_probe
live
```

The broker-local `RiskConfig.dry_run` should remain a second safety switch.

## Integration Summary

```text
qua-trade validates decision quality.
Intent Inbox gets human confirmation.
Risk Gateway converts confirmed Intent into accepted/rejected OrderTicket.
Broker System converts accepted OrderTicket into ExecutionReport.
Reconciliation converts ExecutionReport into account truth.
Archive records the full chain.
```
