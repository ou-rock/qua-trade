from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from qua_trade.contracts.decision import DecisionEvaluateRequest, DecisionEvaluateResponse
from qua_trade.contracts.simulation import SimulationConfig
from qua_trade.reference.simulator import load_config
from qua_trade.transport.http_client import HttpClient, HttpClientError, HttpTimeoutError


LYNCH_CLASSIFICATIONS = {
    "slow_grower",
    "stalwart",
    "fast_grower",
    "cyclical",
    "turnaround",
    "asset_play",
}

CONFIDENCE_ORDER = {"low": 0, "medium": 1, "high": 2}


def run_handoff_evaluation(
    target_url: str,
    config_path: Path,
    *,
    request_timestamp: str,
    data_cutoff_timestamp: str,
    mode: str = "mock",
    timeout_sec: float = 5.0,
) -> dict[str, Any]:
    client = HttpClient(target_url, timeout_sec=timeout_sec)
    health = _health_check(client)
    if health is not None:
        return health

    payload = build_evaluate_payload(
        config_path,
        request_timestamp=request_timestamp,
        data_cutoff_timestamp=data_cutoff_timestamp,
        mode=mode,
    )
    try:
        response = client.post_json("/evaluate", payload)
    except HttpTimeoutError:
        return fail("TIMEOUT", "POST /evaluate timed out")
    except HttpClientError as exc:
        return fail("TRANSPORT_ERROR", f"POST /evaluate failed: {exc}")

    findings = validate_evaluate_response(response, data_cutoff_timestamp=data_cutoff_timestamp)
    return verdict_from_findings(response, findings)


def build_evaluate_payload(
    config_path: Path,
    *,
    request_timestamp: str,
    data_cutoff_timestamp: str,
    mode: str,
) -> dict[str, Any]:
    config = load_config(config_path)
    request = DecisionEvaluateRequest(
        request_id=config.request_id or config_path.stem,
        suite="decision",
        mode=mode,
        request_timestamp=request_timestamp,
        data_cutoff_timestamp=data_cutoff_timestamp,
        symbols=config.data.symbols,
        market_data=load_market_data_snapshot(config),
    )
    return request.model_dump()


def load_market_data_snapshot(config: SimulationConfig) -> dict[str, list[dict[str, Any]]]:
    path = Path(config.data.path)
    rows_by_symbol = {symbol: [] for symbol in config.data.symbols}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            symbol = (row.get("symbol") or "").strip().upper()
            date = row.get("date") or ""
            if symbol not in rows_by_symbol:
                continue
            if date < config.data.start_date or date > config.data.end_date:
                continue
            rows_by_symbol[symbol].append(
                {
                    "date": date,
                    "symbol": symbol,
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "adjusted_close": float(row["adjusted_close"]) if row.get("adjusted_close") else None,
                    "volume": int(float(row["volume"])),
                    "source": row.get("source"),
                }
            )
    return rows_by_symbol


def validate_evaluate_response(response: dict[str, Any], *, data_cutoff_timestamp: str) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    try:
        parsed = DecisionEvaluateResponse.model_validate(response)
    except ValidationError as exc:
        return [{"code": "SCHEMA_INVALID", "message": exc.errors()[0]["msg"]}]
    if parsed.status != "success":
        findings.append({"code": "SCHEMA_INVALID", "message": "evaluate response status is not success"})

    cutoff = parse_timestamp(data_cutoff_timestamp)
    evidence = parsed.evidence
    if not evidence:
        findings.append({"code": "SCHEMA_INVALID", "message": "evaluate response evidence is required"})
        return findings

    for symbol, symbol_evidence in evidence.items():
        findings.extend(
            validate_classification_evidence(symbol, symbol_evidence.classification_evidence.model_dump(), cutoff)
        )
    return findings


def validate_classification_evidence(
    symbol: str,
    evidence: dict[str, Any],
    cutoff: dt.datetime,
) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    classification = evidence.get("classification")
    if evidence.get("status") != "ok":
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} classification evidence is not ok"})
    if classification not in LYNCH_CLASSIFICATIONS:
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} classification is not a Lynch category"})
    if not evidence.get("criteria"):
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} classification criteria is empty"})

    data_source = evidence.get("data_source")
    confidence = evidence.get("confidence")
    if data_source == "external_perplexity" and confidence != "low":
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} Perplexity evidence confidence must be low"})
    if data_source == "external_sec_edgar" and CONFIDENCE_ORDER.get(str(confidence), 99) > CONFIDENCE_ORDER["medium"]:
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} EDGAR evidence confidence must be <= medium"})
    if evidence.get("replayed_from") == "":
        findings.append({"code": "SCHEMA_INVALID", "message": f"{symbol} replayed_from must be explicit when replayed"})

    for timestamp_field in ("filing_timestamp", "publish_timestamp"):
        timestamp = evidence.get(timestamp_field)
        if timestamp and parse_timestamp(str(timestamp)) > cutoff:
            findings.append(
                {
                    "code": "LOOKAHEAD_RISK",
                    "message": f"{symbol} classification evidence {timestamp_field} exceeds data cutoff",
                }
            )
    return findings


def _health_check(client: HttpClient) -> dict[str, Any] | None:
    try:
        health = client.get_json("/health")
    except HttpTimeoutError:
        return fail("TIMEOUT", "GET /health timed out")
    except HttpClientError as exc:
        return fail("TRANSPORT_ERROR", f"GET /health failed: {exc}")

    if health.get("status") != "ok" or "decision.evaluate" not in health.get("capabilities", []):
        return fail("HEALTH_CHECK_FAILED", "target does not advertise decision.evaluate")
    return None


def verdict_from_findings(response: dict[str, Any], findings: list[dict[str, str]]) -> dict[str, Any]:
    confidence = response.get("confidence") if isinstance(response.get("confidence"), int | float) else 0.0
    passed = not findings
    return {
        "verdict": "PASS" if passed else "FAIL",
        "findings": findings,
        "scorecard": {
            "x_data_authenticity": 1.0 if passed else 0.0,
            "y_decision_quality": round(float(confidence), 6) if passed else 0.0,
            "z_prediction_vs_actual": None,
        },
    }


def fail(code: str, message: str) -> dict[str, Any]:
    return {
        "verdict": "FAIL",
        "findings": [{"code": code, "message": message}],
        "scorecard": {
            "x_data_authenticity": 0.0,
            "y_decision_quality": 0.0,
            "z_prediction_vs_actual": None,
        },
    }


def parse_timestamp(value: str) -> dt.datetime:
    normalized = value.replace("Z", "+00:00")
    parsed = dt.datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)
