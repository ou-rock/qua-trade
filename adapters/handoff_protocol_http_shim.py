#!/usr/bin/env python3
"""HTTP shim for connecting qua-trade to an external handoff-protocol checkout.

This file intentionally lives outside ``src/qua_trade``. The qua-trade package
continues to treat handoff-protocol as a black-box HTTP target; this shim is the
adapter process that owns importing handoff-protocol internals.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Serve handoff-protocol /health and /evaluate over HTTP.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--handoff-root",
        required=True,
        help="Path to the external handoff-protocol root containing providers/market_data/business_profile.py.",
    )
    parser.add_argument(
        "--capture-path",
        help="Optional debug/test path where the last /evaluate request payload is written.",
    )
    parser.add_argument("--force-refresh", action="store_true", help="Ask handoff-protocol to bypass caches.")
    return parser


class HandoffAdapter:
    def __init__(self, handoff_root: Path, *, force_refresh: bool = False):
        self.handoff_root = handoff_root
        self.force_refresh = force_refresh
        sys.path.insert(0, str(handoff_root))
        self.business_profile = importlib.import_module("providers.market_data.business_profile")

    def evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        symbols = [str(symbol).strip().upper() for symbol in payload.get("symbols", []) if str(symbol).strip()]
        evidence: dict[str, Any] = {}
        decisions: dict[str, str] = {}
        sources: set[str] = set()
        for symbol in symbols:
            classification = self.business_profile.classify(symbol, force_refresh=self.force_refresh)
            classification_evidence = self._normalize_classification_evidence(classification)
            evidence[symbol] = {"classification_evidence": classification_evidence}
            decisions[symbol] = "hold"
            data_source = classification_evidence.get("data_source")
            if data_source:
                sources.add(str(data_source))

        ok_count = sum(
            1
            for symbol_evidence in evidence.values()
            if symbol_evidence["classification_evidence"].get("status") == "ok"
        )
        confidence = round(ok_count / len(symbols), 6) if symbols else 0.0
        return {
            "status": "success",
            "decisions": decisions,
            "confidence": confidence,
            "evidence": evidence,
            "audit": {
                "request_id": payload.get("request_id"),
                "schema_version": "1.0",
                "mode": payload.get("mode"),
                "data_cutoff_timestamp": payload.get("data_cutoff_timestamp"),
                "sources": sorted(sources),
                "replayed_from": None,
                "market_data_rows": self._market_data_row_counts(payload.get("market_data")),
                "handoff_root": str(self.handoff_root),
            },
        }

    @staticmethod
    def _normalize_classification_evidence(raw: dict[str, Any]) -> dict[str, Any]:
        if raw.get("status") != "ok":
            return {
                "status": "unavailable",
                "reason": str(raw.get("reason") or "handoff classification unavailable"),
                "criteria": [],
            }
        return {
            "status": "ok",
            "classification": raw.get("classification"),
            "data_source": raw.get("data_source"),
            "reference": raw.get("reference"),
            "confidence": raw.get("confidence") or "low",
            "criteria": list(raw.get("criteria") or []),
            "filing_timestamp": raw.get("filing_timestamp"),
            "publish_timestamp": raw.get("publish_timestamp"),
            "cached_at": raw.get("cached_at"),
            "replayed_from": raw.get("replayed_from"),
        }

    @staticmethod
    def _market_data_row_counts(market_data: Any) -> dict[str, int]:
        if not isinstance(market_data, dict):
            return {}
        return {
            str(symbol): len(rows)
            for symbol, rows in market_data.items()
            if isinstance(rows, list)
        }


class Handler(BaseHTTPRequestHandler):
    adapter: HandoffAdapter
    capture_path: Path | None = None

    def do_GET(self) -> None:
        if self.path != "/health":
            self.send_error(404)
            return
        self._send_json(
            {
                "status": "ok",
                "service": "handoff-protocol-adapter",
                "schema_version": "1.0",
                "capabilities": ["decision.evaluate"],
            }
        )

    def do_POST(self) -> None:
        if self.path != "/evaluate":
            self.send_error(404)
            return
        payload = self._read_json()
        if self.capture_path is not None:
            self.capture_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self._send_json(self.adapter.evaluate(payload))

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("content-length", "0"))
        raw = self.rfile.read(length).decode("utf-8")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("expected JSON object")
        return payload

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(args: argparse.Namespace) -> None:
    Handler.adapter = HandoffAdapter(Path(args.handoff_root), force_refresh=args.force_refresh)
    Handler.capture_path = Path(args.capture_path) if args.capture_path else None
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"handoff-protocol adapter listening on http://{args.host}:{server.server_port}", flush=True)
    server.serve_forever()


def main() -> int:
    args = build_parser().parse_args()
    serve(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
