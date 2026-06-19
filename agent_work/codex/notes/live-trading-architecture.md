# Live Trading Architecture

This document defines how a decision system may progress from validated recommendations to real brokerage execution.

Core rule: **the decision model must never connect directly to a broker API**. Real orders must pass through `qua-trade`, a risk gate, and an execution gateway.

## System Flow

```text
Decision System
  produces decision + evidence + rationale
  |
  v
qua-trade Acceptance Gate
  validates schema, evidence, timing, reproducibility, C1-C5 constraints
  |
  v
Risk Gate
  validates position size, cash, exposure, drawdown, duplicate orders, manual approval
  |
  v
Execution Gateway
  converts approved intent into broker-native orders
  |
  v
Broker / Trading System
  places real or paper orders
  |
  v
Reconciliation
  writes back fills, cash, positions, fees, slippage, and audit records
```

## Responsibility Split

```text
Decision System:
  says what it wants to do and why

qua-trade:
  decides whether the recommendation is eligible for trial

Risk Gate:
  decides whether this account is allowed to place this order now

Execution Gateway:
  handles order translation, idempotency, broker protocol, and order status

Broker:
  executes or rejects orders

Reconciliation:
  proves what actually happened
```

## Promotion Stages

### Stage 0: Read-Only Broker Connection

Allowed:

- Read cash.
- Read positions.
- Read market prices.
- Read historical orders and fills.

Forbidden:

- No order placement.
- No account mutation.

Goal: verify that account state is read accurately.

### Stage 1: Shadow / Paper Trading

The system emits order intent but does not submit real orders.

```json
{
  "symbol": "AAPL.US",
  "intent": "buy",
  "target_weight": 0.03,
  "max_notional": 500,
  "reason": "validated decision with acceptable risk",
  "approved_by_qua_trade": true
}
```

Goal: compare hypothetical orders against real later outcomes and simulated fills.

### Stage 2: Tiny Real Probes

Allowed only after shadow results are acceptable.

Default constraints:

- Small order size only, for example 50 to 100 USD per order.
- Total probe exposure capped, for example 1% of account equity.
- Long-only.
- No margin.
- No short selling.
- Limit orders only.
- Manual approval required.

Goal: measure real slippage, fees, failed fills, latency, and broker behavior.

### Stage 3: Controlled Automated Execution

Allowed only after probe evidence is stable.

Required controls:

- Daily loss limit.
- Max single-symbol exposure.
- Max sector or theme concentration.
- Cash must not go negative.
- Kill switch.
- Idempotent order IDs.
- Explicit trading-hours policy.
- Full audit trail for every decision and order.

Goal: execute approved orders automatically within strict account-level limits.

## Data Objects

Decision systems output recommendations:

```json
{
  "request_id": "eval-001",
  "decision": "buy",
  "symbol": "AAPL.US",
  "confidence": 0.72,
  "evidence": {},
  "risk": {}
}
```

The risk gate converts approved recommendations into bounded order intent:

```json
{
  "intent_id": "intent-001",
  "symbol": "AAPL.US",
  "side": "buy",
  "max_notional": 500,
  "order_type": "limit",
  "limit_price": 190.5,
  "requires_manual_approval": true
}
```

The execution gateway submits broker-native orders:

```json
{
  "order_id": "ord-001",
  "symbol": "AAPL.US",
  "side": "buy",
  "order_type": "limit",
  "quantity": 2,
  "limit_price": 190.5,
  "time_in_force": "day"
}
```

Reconciliation records actual execution:

```json
{
  "order_id": "ord-001",
  "status": "filled",
  "filled_quantity": 2,
  "average_price": 190.42,
  "fees": 1.0,
  "slippage_bps": 4.2,
  "cash_after": 12450.25,
  "position_after": 2
}
```

## Non-Negotiable Rules

- `qua-trade` is an acceptance gate, not a broker integration layer.
- A decision recommendation is not an order.
- Every real order must pass Risk Gate.
- Every broker submission must be idempotent.
- Every fill must be reconciled back into cash and position state.
- Unauthorized negative cash is a hard failure.
- Timeout, missing audit, or missing evidence blocks promotion to real execution.

## Summary

```text
Decision quality gets validated by qua-trade.
Account safety gets enforced by Risk Gate.
Broker execution gets isolated in Execution Gateway.
Real-world truth gets written back by Reconciliation.
```
