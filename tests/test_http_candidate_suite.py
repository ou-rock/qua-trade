import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from qua_trade.cli import main
from qua_trade.reference.simulator import run_from_config_path
from qua_trade.suites.simulation.http_suite import run_http_simulation_acceptance


class SimulationCandidateHandler(BaseHTTPRequestHandler):
    response_payload = {}
    captured_payload = None
    health_payload = {
        "status": "ok",
        "service": "simulation-candidate",
        "capabilities": ["simulation.run"],
    }

    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        self._send_json(self.health_payload)

    def do_POST(self):
        if self.path != "/simulations/run":
            self.send_error(404)
            return
        length = int(self.headers.get("content-length", "0"))
        self.__class__.captured_payload = json.loads(self.rfile.read(length).decode("utf-8"))
        self._send_json(self.response_payload)

    def log_message(self, format, *args):
        return

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_candidate(response_payload: dict):
    SimulationCandidateHandler.response_payload = response_payload
    SimulationCandidateHandler.captured_payload = None
    server = ThreadingHTTPServer(("127.0.0.1", 0), SimulationCandidateHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


def response_from_reference(tmp_path: Path) -> dict:
    run = run_from_config_path(
        Path("docs/quant_trading_acceptance/simulation_config.example.json"),
        output_dir_override=tmp_path / "candidate-reference",
    )
    return {
        "status": "completed",
        "simulation_id": "candidate-sim-001",
        "metrics": run.metrics,
        "trades": run.trades,
        "equity_curve": run.equity_curve,
    }


def test_http_simulation_acceptance_posts_standard_config_and_returns_pass(tmp_path):
    server, target = run_candidate(response_from_reference(tmp_path))
    try:
        result = run_http_simulation_acceptance(
            target,
            Path("docs/quant_trading_acceptance/simulation_config.example.json"),
        )
    finally:
        server.shutdown()

    assert result["verdict"] == "PASS"
    assert result["findings"] == []
    captured = SimulationCandidateHandler.captured_payload
    assert captured["request_id"] == "sim-yahoo-2021-2024-sample"
    assert captured["data"]["start_date"] == "2021-01-04"
    assert captured["data"]["end_date"] == "2024-12-31"
    assert captured["data"]["symbols"] == ["SPY", "QQQ", "AAPL", "MSFT"]


def test_http_simulation_acceptance_rejects_invalid_candidate_outputs(tmp_path):
    payload = response_from_reference(tmp_path)
    payload["metrics"]["symbols"] = ["AAPL"]
    server, target = run_candidate(payload)
    try:
        result = run_http_simulation_acceptance(
            target,
            Path("docs/quant_trading_acceptance/simulation_config.example.json"),
        )
    finally:
        server.shutdown()

    assert result["verdict"] == "FAIL"
    assert result["findings"] == [
        {
            "code": "OUTPUT_SCHEMA_INVALID",
            "message": "metrics symbols do not match request symbols",
        }
    ]


def test_cli_accept_simulation_http_prints_pass_verdict(tmp_path, capsys):
    server, target = run_candidate(response_from_reference(tmp_path))
    try:
        code = main(
            [
                "accept-simulation-http",
                "--target",
                target,
                "--config",
                "docs/quant_trading_acceptance/simulation_config.example.json",
            ]
        )
    finally:
        server.shutdown()

    assert code == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "PASS"
