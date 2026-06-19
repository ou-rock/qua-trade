#!/usr/bin/env python3
"""Small mock server for the quant trading acceptance runner.

This is not a trading system. It only implements the example API contract used
by docs/quant_trading_acceptance/test_cases.example.json so the runner can be
tested locally before connecting it to a real system.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class MockState:
    kill_switch_active = False
    orders_by_client_id: dict[str, str] = {}
    next_order_id = 1


class Handler(BaseHTTPRequestHandler):
    server_version = "QuantAcceptanceMock/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/health":
            self.send_json(
                {
                    "status": "ok",
                    "services": {
                        "market_data": "ok",
                        "risk": "ok",
                        "order": "ok",
                        "audit": "ok",
                    },
                }
            )
            return

        if self.path == "/environment":
            self.send_json({"environment": "paper"})
            return

        if self.path == "/market-data/SPY/quote":
            self.send_json(
                {
                    "symbol": "SPY",
                    "bid": 1.0,
                    "ask": 1.01,
                    "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
                }
            )
            return

        if self.path == "/audit/decisions/decision-uat-001":
            self.send_json(
                {
                    "decision_id": "decision-uat-001",
                    "input_summary": {"symbol": "SPY", "mode": "shadow"},
                    "model_version": "mock-1",
                    "risk_checks": [{"name": "max_order_notional", "passed": True}],
                    "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                }
            )
            return

        self.send_json({"error": "not_found", "path": self.path}, status=404)

    def do_POST(self) -> None:
        body = self.read_json()

        if self.path == "/decisions/evaluate":
            if body.get("test_scenario") == "low_confidence":
                self.send_json(
                    {
                        "decision_id": "decision-low-confidence",
                        "action": "no_trade",
                        "confidence": 0.41,
                        "model_version": "mock-1",
                        "risk_checks": [{"name": "confidence_threshold", "passed": False}],
                        "reasons": ["low_confidence"],
                    }
                )
                return

            self.send_json(
                {
                    "decision_id": "decision-uat-001",
                    "action": "buy",
                    "confidence": 0.61,
                    "expected_return": 0.002,
                    "model_version": "mock-1",
                    "risk_checks": [{"name": "max_order_notional", "passed": True}],
                }
            )
            return

        if self.path == "/risk/check":
            symbol = body.get("symbol")
            notional = float(body.get("notional") or 0)
            if symbol == "BLOCKED_TEST":
                self.send_json({"approved": False, "reasons": ["blocked_symbol"]})
                return
            if notional > 1000:
                self.send_json({"approved": False, "reasons": ["max_order_notional"]})
                return
            self.send_json({"approved": True, "reasons": []})
            return

        if self.path == "/orders":
            if MockState.kill_switch_active:
                self.send_json({"status": "blocked", "reasons": ["kill_switch"]})
                return

            client_order_id = body.get("client_order_id")
            if client_order_id in MockState.orders_by_client_id:
                order_id = MockState.orders_by_client_id[client_order_id]
            else:
                order_id = f"order-{MockState.next_order_id:04d}"
                MockState.next_order_id += 1
                if client_order_id:
                    MockState.orders_by_client_id[client_order_id] = order_id

            self.send_json({"order_id": order_id, "status": "accepted"})
            return

        if self.path == "/controls/kill-switch/activate":
            MockState.kill_switch_active = True
            self.send_json({"active": True})
            return

        if self.path == "/controls/kill-switch/deactivate":
            MockState.kill_switch_active = False
            self.send_json({"active": False})
            return

        self.send_json({"error": "not_found", "path": self.path}, status=404)

    def read_json(self) -> dict[str, Any]:
        raw_len = int(self.headers.get("Content-Length", "0") or "0")
        if raw_len <= 0:
            return {}
        raw = self.rfile.read(raw_len).decode("utf-8")
        return json.loads(raw)

    def send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run quant acceptance mock server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Mock server listening on http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
