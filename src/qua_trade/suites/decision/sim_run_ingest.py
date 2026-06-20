"""Ingest a Lynch conversation_simulator sim-run directory into qua-trade verdicts.

Each ``turn-NNNN.payload.yaml`` in the run directory becomes one
``AcceptanceVerdict`` whose ``lynch_session_payload`` field carries the raw
Lynch schema 2.0 payload. Per-turn verdicts roll up into a run-level scorecard.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from qua_trade.contracts.decision import AcceptanceVerdict

TURN_FILE_PATTERN = re.compile(r"turn-(\d+)\.payload\.yaml")
VERIFIED_SOURCE_PREFIX = "external_"


def list_turn_payload_files(run_dir: Path) -> List[Tuple[int, Path]]:
    if not run_dir.is_dir():
        raise FileNotFoundError(f"run_dir does not exist: {run_dir}")
    entries: List[Tuple[int, Path]] = []
    for path in run_dir.iterdir():
        match = TURN_FILE_PATTERN.fullmatch(path.name)
        if match:
            entries.append((int(match.group(1)), path))
    entries.sort()
    return entries


def load_payload(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        loaded = yaml.safe_load(fh)
    if not isinstance(loaded, dict):
        raise ValueError(f"payload root is not a mapping: {path}")
    return loaded


def derive_turn_verdict(payload: Dict[str, Any]) -> AcceptanceVerdict:
    findings: List[Dict[str, str]] = []

    schema_version = payload.get("schema_version")
    if schema_version != "2.0":
        findings.append({"reason": f"unexpected schema_version={schema_version!r}"})

    classification = (
        (payload.get("collected_facts") or {}).get("lynch", {}).get("classification") or {}
    )
    status = classification.get("status")
    data_source = classification.get("data_source")
    value = classification.get("value")

    if status != "known":
        findings.append({"reason": f"classification.status={status!r}"})
    if not value:
        findings.append({"reason": "classification.value missing"})

    verified_source = isinstance(data_source, str) and data_source.startswith(VERIFIED_SOURCE_PREFIX)
    if not verified_source:
        findings.append({"reason": f"unverified classification.data_source={data_source!r}"})

    position = (payload.get("state") or {}).get("position") or {}
    current_layer = position.get("current_layer")
    confirmed_layers = position.get("confirmed_layers") or []
    layers_complete = (isinstance(current_layer, int) and current_layer >= 6) or len(confirmed_layers) >= 6
    if not layers_complete:
        findings.append({"reason": f"lynch6 incomplete; current_layer={current_layer!r} confirmed={len(confirmed_layers)}"})

    x_authentic = 1.0 if verified_source else 0.0
    y_quality = 1.0 if layers_complete else 0.0

    if status != "known" or not value:
        verdict = "FAIL"
    elif verified_source and layers_complete:
        verdict = "PASS"
    else:
        verdict = "CONDITIONAL"

    scorecard = {
        "x_data_authenticity": x_authentic,
        "y_decision_quality": y_quality,
        "z_prediction_vs_actual": None,
    }

    return AcceptanceVerdict(
        verdict=verdict,
        findings=findings,
        scorecard=scorecard,
        lynch_session_payload=payload,
    )


def ingest_run_dir(run_dir: Path) -> Dict[str, Any]:
    files = list_turn_payload_files(run_dir)
    per_turn: List[Dict[str, Any]] = []
    counts = {"PASS": 0, "CONDITIONAL": 0, "FAIL": 0}
    x_sum = 0.0
    y_sum = 0.0

    for turn, path in files:
        payload = load_payload(path)
        verdict_obj = derive_turn_verdict(payload)
        counts[verdict_obj.verdict] += 1
        x_sum += verdict_obj.scorecard.get("x_data_authenticity") or 0.0
        y_sum += verdict_obj.scorecard.get("y_decision_quality") or 0.0
        per_turn.append({
            "turn": turn,
            "payload_path": str(path),
            **verdict_obj.model_dump(),
        })

    total = len(per_turn)
    run_scorecard = {
        "x_data_authenticity": round(x_sum / total, 6) if total else None,
        "y_decision_quality": round(y_sum / total, 6) if total else None,
        "z_prediction_vs_actual": None,
    }

    return {
        "run_dir": str(run_dir),
        "total_turns": total,
        "summary": counts,
        "scorecard": run_scorecard,
        "per_turn": per_turn,
    }


def write_verdicts_json(result: Dict[str, Any], out_path: Optional[Path]) -> None:
    import json

    if out_path is None:
        return
    out_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
