# Handoff-Protocol Bridge I/O Flow

This document defines the core integration shape between `qua-trade` and the external `handoff-protocol` project.

The rule is simple: **one health endpoint, one business endpoint, one verdict output**. Internal handoff-protocol capabilities such as business-profile classification, audit collection, EDGAR access, Perplexity fallback, and replay evidence must stay behind the adapter boundary.

## Boundary

```text
qua-trade
  -> HTTP only
handoff-protocol HTTP shim
  -> internal calls
handoff-protocol
```

`qua-trade` must not import handoff-protocol modules or read its cache as runtime state. Handoff-protocol is a candidate/reference donor, not a Python dependency.

## Endpoint Surface

Only these endpoints are part of the bridge:

```text
GET  /health
POST /evaluate
```

Do not expose these as public acceptance endpoints:

```text
/classify-business
/environment
/audit
```

Those are internal concerns. Their outputs are folded into `/evaluate` response fields.

## Main Flow

```text
qua-trade
  builds DecisionRequest
  includes request_timestamp + data_cutoff_timestamp
  |
  | POST /evaluate
  v
handoff-protocol HTTP shim
  validates request
  maps request into handoff-protocol internal call
  |
  v
handoff-protocol
  optionally classifies business profile
  builds decision
  records evidence and audit trail
  |
  v
handoff-protocol HTTP shim
  returns one schema-conformant JSON response
  |
  v
qua-trade
  validates schema
  checks C1-C5 correctness constraints
  computes X/Y/Z scorecard
  emits PASS / CONDITIONAL / FAIL
```

## `/health` Output

`/health` is intentionally small. It proves that the target is reachable and identifies its bridge capabilities.

```json
{
  "status": "ok",
  "service": "handoff-protocol-adapter",
  "schema_version": "1.0",
  "capabilities": ["decision.evaluate"]
}
```

## `/evaluate` Input

```json
{
  "request_id": "eval-001",
  "suite": "decision",
  "mode": "mock",
  "request_timestamp": "2026-06-19T10:00:00Z",
  "data_cutoff_timestamp": "2026-06-18T20:00:00Z",
  "symbols": ["MARA.US", "AAPL.US"],
  "market_data": {}
}
```

Required timing fields:

- `request_timestamp`: physical time when the decision is requested.
- `data_cutoff_timestamp`: latest physical time of data the candidate may use.

Mode rule:

- `mock` and `scripted`: no live EDGAR or Perplexity calls.
- `live`: external research may run, but all evidence must respect `data_cutoff_timestamp`.

## `/evaluate` Output

```json
{
  "status": "success",
  "decisions": {
    "MARA.US": "hold"
  },
  "confidence": 0.72,
  "evidence": {
    "MARA.US": {
      "classification_evidence": {
        "status": "ok",
        "classification": "cyclical",
        "data_source": "external_sec_edgar",
        "reference": "https://www.sec.gov/Archives/...",
        "confidence": "medium",
        "criteria": [
          "bitcoin mining is capital-intensive and exposed to commodity-like cycles"
        ],
        "filing_timestamp": "2025-03-01T21:30:00Z",
        "cached_at": "2026-06-19",
        "replayed_from": null
      }
    }
  },
  "audit": {
    "request_id": "eval-001",
    "schema_version": "1.0",
    "mode": "live",
    "data_cutoff_timestamp": "2026-06-18T20:00:00Z",
    "sources": ["external_sec_edgar"],
    "replayed_from": null
  }
}
```

## Evidence Mapping

```text
handoff-protocol field      qua-trade field
------------------------------------------------
classification              classification
data_source                 data_source
reference                   reference
confidence                  confidence
criteria                    criteria
cached_at                   cached_at
replayed_from               replayed_from
scenario_as_of              data_cutoff_timestamp
filing date                 filing_timestamp
publish date                publish_timestamp
status=unavailable          status=unavailable + reason
```

## Qua-Trade Verdict Output

The bridge response is not the final answer. `qua-trade` is the judge and emits the final verdict.

```json
{
  "verdict": "PASS",
  "findings": [],
  "scorecard": {
    "x_data_authenticity": 1.0,
    "y_decision_quality": 0.6,
    "z_prediction_vs_actual": null
  }
}
```

## Acceptance Rules

- If `/evaluate` times out, `qua-trade` fails it at transport level before assertions.
- If evidence uses data after `data_cutoff_timestamp`, return `LOOKAHEAD_RISK`.
- If classification is not one of the Lynch six categories, reject it.
- If classification rationale is empty, reject it.
- If Perplexity is used, confidence must be `low`.
- If EDGAR Item 1 is used, confidence must be no higher than `medium`.
- If replayed data is used, `replayed_from` must be explicit.

## Design Summary

```text
handoff-protocol produces: decision + evidence + audit
qua-trade verifies: schema + timing + provenance + scorecard
bridge exposes: GET /health + POST /evaluate only
```
