from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import ValidationError

from qua_trade.contracts.simulation import EquityCurveRow, Metrics, SimulationConfig, TradeRow
from qua_trade.reference.simulator import load_config
from qua_trade.transport.http_client import HttpClient, HttpClientError, HttpTimeoutError


def run_http_simulation_acceptance(
    target_url: str,
    config_path: Path,
    *,
    timeout_sec: float = 5.0,
) -> dict[str, Any]:
    client = HttpClient(target_url, timeout_sec=timeout_sec)
    health = _health_check(client)
    if health is not None:
        return health

    config = load_config(config_path)
    try:
        response = client.post_json("/simulations/run", _config_payload(config))
    except HttpTimeoutError:
        return fail("TIMEOUT", "POST /simulations/run timed out")
    except HttpClientError as exc:
        return fail("TRANSPORT_ERROR", f"POST /simulations/run failed: {exc}")

    findings = validate_simulation_response(response, config)
    return {
        "verdict": "PASS" if not findings else "FAIL",
        "findings": findings,
        "summary": {
            "target": target_url.rstrip("/"),
            "request_id": config.request_id,
            "simulation_id": response.get("simulation_id"),
        },
    }


def _config_payload(config: SimulationConfig) -> dict[str, Any]:
    return {
        "request_id": config.request_id,
        "data": config.data.model_dump(),
        "strategy": config.strategy.model_dump(exclude_none=True),
        "portfolio": config.portfolio.model_dump(),
        "costs": config.costs.model_dump(),
        "execution": config.execution.model_dump(),
        "output": config.output.model_dump(),
    }


def validate_simulation_response(response: dict[str, Any], config: SimulationConfig) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if response.get("status") != "completed":
        findings.append({"code": "SIMULATION_FAILED", "message": "candidate response status is not completed"})
        return findings

    metrics_payload = response.get("metrics")
    trades_payload = response.get("trades")
    equity_payload = response.get("equity_curve")
    if metrics_payload is None or trades_payload is None or equity_payload is None:
        findings.append(
            {
                "code": "OUTPUT_SCHEMA_INVALID",
                "message": "candidate response must include metrics, trades, and equity_curve",
            }
        )
        return findings

    try:
        metrics = Metrics.model_validate(metrics_payload)
        trades = [TradeRow.model_validate(row) for row in trades_payload]
        equity_curve = [EquityCurveRow.model_validate(row) for row in equity_payload]
    except ValidationError as exc:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": exc.errors()[0]["msg"]})
        return findings

    if metrics.request_id != (config.request_id or ""):
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "metrics request_id does not match request"})
    if metrics.symbols != config.data.symbols:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "metrics symbols do not match request symbols"})
    if metrics.start_date != config.data.start_date:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "metrics start_date does not match request"})
    if metrics.end_date != config.data.end_date:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "metrics end_date does not match request"})
    if not trades:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "trades must not be empty"})
    if not equity_curve:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "equity_curve must not be empty"})
    elif equity_curve[0].date != config.data.start_date or equity_curve[-1].date != config.data.end_date:
        findings.append({"code": "OUTPUT_SCHEMA_INVALID", "message": "equity_curve date range does not match request"})
    return findings


def _health_check(client: HttpClient) -> dict[str, Any] | None:
    try:
        health = client.get_json("/health")
    except HttpTimeoutError:
        return fail("TIMEOUT", "GET /health timed out")
    except HttpClientError as exc:
        return fail("TRANSPORT_ERROR", f"GET /health failed: {exc}")

    if health.get("status") != "ok" or "simulation.run" not in health.get("capabilities", []):
        return fail("HEALTH_CHECK_FAILED", "target does not advertise simulation.run")
    return None


def fail(code: str, message: str) -> dict[str, Any]:
    return {
        "verdict": "FAIL",
        "findings": [{"code": code, "message": message}],
        "summary": {},
    }
