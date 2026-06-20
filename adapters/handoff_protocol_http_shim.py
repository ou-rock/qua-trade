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
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml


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
    parser.add_argument(
        "--simulator-cwd",
        help="Working directory used when spawning conversation_simulator. Defaults to handoff-root's grandparent (skills root).",
    )
    return parser


class HandoffAdapter:
    def __init__(
        self,
        handoff_root: Path,
        *,
        force_refresh: bool = False,
        simulator_cwd: Path | None = None,
    ):
        self.handoff_root = handoff_root
        self.force_refresh = force_refresh
        self.simulator_cwd = simulator_cwd or handoff_root.parent.parent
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

    def simulate_dialog(self, payload: dict[str, Any]) -> dict[str, Any]:
        engine = str(payload.get("engine") or "codex")
        turns = int(payload.get("turns") or 1)
        label = str(payload.get("label") or "qua-trade-dialog")
        codex_timeout = int(payload.get("codex_timeout") or 420)
        codex_command = str(
            payload.get("codex_command")
            or f"codex exec --ephemeral --cd {self.simulator_cwd} --sandbox read-only -"
        )
        extra_flags = [str(flag) for flag in (payload.get("extra_flags") or [])]

        simulator = self.handoff_root / "harness" / "simulator" / "conversation_simulator.py"
        if not simulator.is_file():
            return {"status": "failed", "reason": f"conversation_simulator not found at {simulator}"}

        argv = [
            sys.executable,
            str(simulator),
            "run",
            "--engine",
            engine,
            "--turns",
            str(turns),
            "--label",
            label,
        ]
        if engine == "codex":
            argv += ["--codex-command", codex_command, "--codex-timeout", str(codex_timeout)]
        argv += extra_flags

        try:
            proc = subprocess.run(
                argv,
                cwd=str(self.simulator_cwd),
                capture_output=True,
                text=True,
                timeout=codex_timeout * max(turns, 1) + 60,
            )
        except subprocess.TimeoutExpired as exc:
            return {
                "status": "failed",
                "reason": "conversation_simulator timed out",
                "stderr": (exc.stderr or "") if isinstance(exc.stderr, str) else "",
            }

        run_dir, valid_turns, invalid_turns, elapsed = self._parse_simulator_stdout(proc.stdout)
        if proc.returncode != 0 or run_dir is None:
            return {
                "status": "failed",
                "reason": f"simulator exit={proc.returncode}",
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "run_dir": run_dir,
            }

        latest_payload = self._load_latest_payload(Path(run_dir))
        return {
            "status": "ok",
            "engine": engine,
            "run_dir": run_dir,
            "valid_turns": valid_turns,
            "invalid_turns": invalid_turns,
            "elapsed": elapsed,
            "latest_payload": latest_payload,
        }

    @staticmethod
    def _parse_simulator_stdout(
        stdout: str,
    ) -> tuple[str | None, int, int, str | None]:
        run_dir: str | None = None
        valid = invalid = 0
        elapsed: str | None = None
        for line in stdout.splitlines():
            if line.startswith("run="):
                run_dir = line.split("=", 1)[1].strip()
            if line.startswith("summary "):
                parts: dict[str, str] = {}
                for token in line.split()[1:]:
                    if "=" in token:
                        key, value = token.split("=", 1)
                        parts[key] = value
                valid = int(parts.get("valid", "0"))
                invalid = int(parts.get("invalid", "0"))
                elapsed = parts.get("elapsed")
                if "run" in parts:
                    run_dir = parts["run"]
        return run_dir, valid, invalid, elapsed

    @staticmethod
    def _load_latest_payload(run_dir: Path) -> dict[str, Any] | None:
        if not run_dir.is_dir():
            return None
        files = sorted(
            f for f in run_dir.glob("turn-*.payload.yaml")
            if re.fullmatch(r"turn-\d+\.payload\.yaml", f.name)
        )
        if not files:
            return None
        with files[-1].open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
        return loaded if isinstance(loaded, dict) else None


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
                "capabilities": ["decision.evaluate", "dialog.simulate"],
            }
        )

    def do_POST(self) -> None:
        if self.path == "/evaluate":
            payload = self._read_json()
            if self.capture_path is not None:
                self.capture_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            self._send_json(self.adapter.evaluate(payload))
            return
        if self.path == "/simulate-dialog":
            payload = self._read_json()
            if self.capture_path is not None:
                self.capture_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            self._send_json(self.adapter.simulate_dialog(payload))
            return
        self.send_error(404)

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
    Handler.adapter = HandoffAdapter(
        Path(args.handoff_root),
        force_refresh=args.force_refresh,
        simulator_cwd=Path(args.simulator_cwd) if args.simulator_cwd else None,
    )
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
