# External HTTP Adapters

Adapters live outside the `qua_trade` package because they may import candidate or reference systems.
Production code under `src/qua_trade` must keep using HTTP contracts only.

## Handoff Protocol

Run the handoff-protocol bridge against an external checkout:

```bash
python3 adapters/handoff_protocol_http_shim.py \
  --host 127.0.0.1 \
  --port 8000 \
  --handoff-root /Users/pedan/.kiro/skills/_shared/handoff-protocol
```

Then evaluate it from `qua-trade`:

```bash
PYTHONPATH=src python3 -m qua_trade.cli evaluate-handoff \
  --target http://127.0.0.1:8000 \
  --config docs/quant_trading_acceptance/handoff_config.example.json \
  --request-timestamp 2025-01-02T21:30:00Z \
  --data-cutoff-timestamp 2024-12-31T21:00:00Z
```
