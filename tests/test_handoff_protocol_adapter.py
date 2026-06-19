import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from qua_trade.cli import main


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_health(url: str) -> None:
    deadline = time.time() + 5
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=0.2) as response:
                if response.status == 200:
                    return
        except Exception as exc:  # pragma: no cover - diagnostic only on failure
            last_error = exc
            time.sleep(0.05)
    raise AssertionError(f"adapter did not become healthy: {last_error}")


def create_fake_handoff_root(tmp_path: Path) -> Path:
    root = tmp_path / "handoff-protocol"
    package = root / "providers" / "market_data"
    package.mkdir(parents=True)
    (root / "providers" / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "business_profile.py").write_text(
        """
import json
import os
from pathlib import Path


def classify(ticker, force_refresh=False):
    log_path = Path(os.environ["FAKE_HANDOFF_CALLS"])
    calls = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else []
    calls.append({"ticker": ticker, "force_refresh": force_refresh})
    log_path.write_text(json.dumps(calls), encoding="utf-8")
    return {
        "status": "ok",
        "classification": "stalwart",
        "data_source": "external_sec_edgar",
        "reference": f"fake-handoff://{ticker}/business-profile",
        "confidence": "medium",
        "criteria": [f"fake handoff protocol classified {ticker}"],
        "cached_at": "2026-06-19",
    }
""",
        encoding="utf-8",
    )
    return root


def test_external_handoff_adapter_process_receives_real_qua_trade_data(tmp_path, capsys):
    handoff_root = create_fake_handoff_root(tmp_path)
    calls_path = tmp_path / "calls.json"
    capture_path = tmp_path / "captured-request.json"
    port = free_port()
    target = f"http://127.0.0.1:{port}"
    env = {**os.environ, "FAKE_HANDOFF_CALLS": str(calls_path)}

    proc = subprocess.Popen(
        [
            sys.executable,
            "adapters/handoff_protocol_http_shim.py",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--handoff-root",
            str(handoff_root),
            "--capture-path",
            str(capture_path),
        ],
        cwd=Path.cwd(),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for_health(target)
        code = main(
            [
                "evaluate-handoff",
                "--target",
                target,
                "--config",
                "docs/quant_trading_acceptance/simulation_config.example.json",
                "--request-timestamp",
                "2025-01-02T21:30:00Z",
                "--data-cutoff-timestamp",
                "2024-12-31T21:00:00Z",
            ]
        )
    finally:
        proc.terminate()
        proc.communicate(timeout=5)

    assert code == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "PASS"
    captured = json.loads(capture_path.read_text(encoding="utf-8"))
    assert captured["market_data"]["AAPL"][0]["source"] == "yahoo"
    assert captured["market_data"]["AAPL"][0]["open"] == 133.520004
    calls = json.loads(calls_path.read_text(encoding="utf-8"))
    assert [call["ticker"] for call in calls] == ["SPY", "QQQ", "AAPL", "MSFT"]
