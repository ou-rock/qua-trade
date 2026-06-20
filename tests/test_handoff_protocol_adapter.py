import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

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


def install_fake_conversation_simulator(handoff_root: Path) -> Path:
    sim_dir = handoff_root / "harness" / "simulator"
    sim_dir.mkdir(parents=True, exist_ok=True)
    runs_dir = handoff_root / "harness" / "sim-runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    script = sim_dir / "conversation_simulator.py"
    script.write_text(
        f"""#!/usr/bin/env python3
import argparse, sys, time
from pathlib import Path
import yaml

parser = argparse.ArgumentParser()
sub = parser.add_subparsers(dest='cmd')
r = sub.add_parser('run')
r.add_argument('--engine', default='codex')
r.add_argument('--turns', type=int, default=1)
r.add_argument('--label', default='run')
r.add_argument('--codex-command', default=None)
r.add_argument('--codex-timeout', type=int, default=420)
args, _extras = parser.parse_known_args()

ts = time.strftime('%Y-%m-%dT%H-%M-%S')
run_dir = Path(r'''{runs_dir}''') / f'{{ts}}-{{args.label}}'
run_dir.mkdir(parents=True, exist_ok=True)

payload = {{
    'schema_version': '2.0',
    'session': {{'id': 'fake-session', 'persona_id': 'peter-lynch'}},
    'intent': {{'primary': 'screen_stocks', 'free_text': 'fake'}},
    'collected_facts': {{
        'lynch': {{
            'classification': {{'status': 'known', 'value': 'fast_grower', 'data_source': 'internal_kb'}}
        }}
    }},
}}
(run_dir / 'turn-0001.payload.yaml').write_text(yaml.safe_dump(payload, sort_keys=False), encoding='utf-8')

print(f'run={{run_dir}}')
print(f'engine={{args.engine}} user_engine=scripted turns={{args.turns}}')
print(f'summary turns={{args.turns}} valid={{args.turns}} invalid=0 elapsed=0.1s run={{run_dir}}')
""",
        encoding="utf-8",
    )
    return script


def post_json(url: str, payload: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"content-type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def test_simulate_dialog_returns_lynch_payload(tmp_path):
    handoff_root = create_fake_handoff_root(tmp_path)
    install_fake_conversation_simulator(handoff_root)
    port = free_port()
    target = f"http://127.0.0.1:{port}"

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
            "--simulator-cwd",
            str(tmp_path),
        ],
        cwd=Path.cwd(),
        env={**os.environ, "FAKE_HANDOFF_CALLS": str(tmp_path / "calls.json")},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_for_health(target)
        with urllib.request.urlopen(f"{target}/health", timeout=2) as response:
            health = json.loads(response.read().decode("utf-8"))
        result = post_json(
            f"{target}/simulate-dialog",
            {"engine": "codex", "turns": 1, "label": "unit-probe"},
        )
    finally:
        proc.terminate()
        proc.communicate(timeout=5)

    assert "dialog.simulate" in health["capabilities"]
    assert result["status"] == "ok"
    assert result["valid_turns"] == 1
    assert result["invalid_turns"] == 0
    assert "unit-probe" in result["run_dir"]
    payload = result["latest_payload"]
    assert payload["schema_version"] == "2.0"
    assert payload["session"]["persona_id"] == "peter-lynch"
    assert payload["collected_facts"]["lynch"]["classification"]["value"] == "fast_grower"
