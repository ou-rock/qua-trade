import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from qua_trade.cli import main
from qua_trade.suites.decision.handoff_bridge import run_handoff_evaluation


class BridgeHandler(BaseHTTPRequestHandler):
    response_payload = {}
    captured_payload = None
    delay_seconds = 0.0

    def do_GET(self):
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

    def do_POST(self):
        if self.path != "/evaluate":
            self.send_error(404)
            return
        if self.delay_seconds:
            time.sleep(self.delay_seconds)
        length = int(self.headers.get("content-length", "0"))
        self.__class__.captured_payload = json.loads(self.rfile.read(length).decode("utf-8"))
        self._send_json(self.response_payload)

    def log_message(self, format, *args):
        return

    def _send_json(self, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_server(response_payload: dict, *, delay_seconds: float = 0.0):
    BridgeHandler.response_payload = response_payload
    BridgeHandler.captured_payload = None
    BridgeHandler.delay_seconds = delay_seconds
    server = ThreadingHTTPServer(("127.0.0.1", 0), BridgeHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def ok_response(*, filing_timestamp: str = "2020-10-30T20:00:00Z") -> dict:
    return {
        "status": "success",
        "decisions": {"AAPL": "hold", "MSFT": "buy"},
        "confidence": 0.72,
        "evidence": {
            "AAPL": {
                "classification_evidence": {
                    "status": "ok",
                    "classification": "stalwart",
                    "data_source": "external_sec_edgar",
                    "reference": "https://www.sec.gov/Archives/example/aapl-10k.htm",
                    "confidence": "medium",
                    "criteria": ["large profitable platform company with mature recurring demand"],
                    "filing_timestamp": filing_timestamp,
                    "cached_at": "2026-06-19",
                    "replayed_from": None,
                }
            }
        },
        "audit": {
            "request_id": "sim-yahoo-2021-01-sample",
            "schema_version": "1.0",
            "mode": "mock",
            "data_cutoff_timestamp": "2021-01-20T21:00:00Z",
            "sources": ["external_sec_edgar"],
            "replayed_from": None,
        },
    }


def test_handoff_bridge_posts_real_market_data_and_returns_pass():
    server, target = run_server(ok_response())
    try:
        result = run_handoff_evaluation(
            target,
            Path("docs/quant_trading_acceptance/simulation_config.example.json"),
            request_timestamp="2021-01-20T21:30:00Z",
            data_cutoff_timestamp="2021-01-20T21:00:00Z",
        )
    finally:
        server.shutdown()

    assert result["verdict"] == "PASS"
    assert result["findings"] == []
    assert result["scorecard"]["x_data_authenticity"] == 1.0
    captured = BridgeHandler.captured_payload
    assert captured["suite"] == "decision"
    assert captured["mode"] == "mock"
    assert captured["symbols"] == ["SPY", "QQQ", "AAPL", "MSFT"]
    assert captured["market_data"]["AAPL"][0]["open"] == 133.520004
    assert captured["market_data"]["AAPL"][0]["source"] == "yahoo"


def test_handoff_bridge_rejects_post_cutoff_evidence():
    server, target = run_server(ok_response(filing_timestamp="2021-01-21T00:00:00Z"))
    try:
        result = run_handoff_evaluation(
            target,
            Path("docs/quant_trading_acceptance/simulation_config.example.json"),
            request_timestamp="2021-01-20T21:30:00Z",
            data_cutoff_timestamp="2021-01-20T21:00:00Z",
        )
    finally:
        server.shutdown()

    assert result["verdict"] == "FAIL"
    assert result["findings"] == [
        {
            "code": "LOOKAHEAD_RISK",
            "message": "AAPL classification evidence filing_timestamp exceeds data cutoff",
        }
    ]


def test_handoff_bridge_times_out_before_assertions():
    server, target = run_server(ok_response(), delay_seconds=0.05)
    try:
        result = run_handoff_evaluation(
            target,
            Path("docs/quant_trading_acceptance/simulation_config.example.json"),
            request_timestamp="2021-01-20T21:30:00Z",
            data_cutoff_timestamp="2021-01-20T21:00:00Z",
            timeout_sec=0.01,
        )
    finally:
        server.shutdown()

    assert result["verdict"] == "FAIL"
    assert result["findings"] == [{"code": "TIMEOUT", "message": "POST /evaluate timed out"}]


def test_cli_evaluate_handoff_runs_bridge_and_prints_verdict(capsys):
    server, target = run_server(ok_response())
    try:
        code = main(
            [
                "evaluate-handoff",
                "--target",
                target,
                "--config",
                "docs/quant_trading_acceptance/simulation_config.example.json",
                "--request-timestamp",
                "2021-01-20T21:30:00Z",
                "--data-cutoff-timestamp",
                "2021-01-20T21:00:00Z",
            ]
        )
    finally:
        server.shutdown()

    assert code == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "PASS"
