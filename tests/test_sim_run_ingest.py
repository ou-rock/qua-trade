import json
from pathlib import Path

import yaml

from qua_trade.cli import main
from qua_trade.suites.decision.sim_run_ingest import (
    derive_turn_verdict,
    ingest_run_dir,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def make_payload(
    *,
    schema_version="2.0",
    data_source="external_perplexity",
    classification_value="fast_grower",
    classification_status="known",
    current_layer=6,
    confirmed_layers=("L1", "L2", "L3", "L4", "L5", "L6"),
):
    return {
        "schema_version": schema_version,
        "session": {"id": "x", "persona_id": "peter-lynch"},
        "intent": {"primary": "screen_stocks"},
        "state": {
            "framework_id": "lynch-6-layer",
            "position": {
                "confirmed_layers": list(confirmed_layers),
                "current_layer": current_layer,
            },
        },
        "collected_facts": {
            "lynch": {
                "classification": {
                    "status": classification_status,
                    "value": classification_value,
                    "data_source": data_source,
                },
            },
        },
    }


def write_run_dir(tmp_path: Path, payloads):
    run_dir = tmp_path / "sim-run"
    run_dir.mkdir()
    for index, payload in enumerate(payloads, start=1):
        (run_dir / f"turn-{index:04d}.payload.yaml").write_text(
            yaml.safe_dump(payload, sort_keys=False), encoding="utf-8"
        )
    (run_dir / "turn-0001.attempt-01.payload.yaml").write_text(
        yaml.safe_dump(payloads[0], sort_keys=False), encoding="utf-8"
    )
    return run_dir


def test_derive_turn_verdict_pass_when_verified_and_lynch6_complete():
    verdict = derive_turn_verdict(make_payload())
    assert verdict.verdict == "PASS"
    assert verdict.findings == []
    assert verdict.scorecard == {
        "x_data_authenticity": 1.0,
        "y_decision_quality": 1.0,
        "z_prediction_vs_actual": None,
    }
    assert verdict.lynch_session_payload is not None
    assert verdict.lynch_session_payload["schema_version"] == "2.0"


def test_derive_turn_verdict_conditional_on_internal_kb_source():
    verdict = derive_turn_verdict(make_payload(data_source="internal_kb"))
    assert verdict.verdict == "CONDITIONAL"
    assert any("unverified" in f["reason"] for f in verdict.findings)
    assert verdict.scorecard["x_data_authenticity"] == 0.0
    assert verdict.scorecard["y_decision_quality"] == 1.0


def test_derive_turn_verdict_conditional_when_lynch6_incomplete():
    verdict = derive_turn_verdict(
        make_payload(current_layer=1, confirmed_layers=())
    )
    assert verdict.verdict == "CONDITIONAL"
    assert any("lynch6 incomplete" in f["reason"] for f in verdict.findings)
    assert verdict.scorecard["y_decision_quality"] == 0.0


def test_derive_turn_verdict_fail_when_classification_missing():
    verdict = derive_turn_verdict(
        make_payload(classification_status="unavailable", classification_value=None)
    )
    assert verdict.verdict == "FAIL"


def test_ingest_run_dir_aggregates_per_turn(tmp_path):
    payloads = [
        make_payload(),
        make_payload(data_source="internal_kb"),
        make_payload(current_layer=1, confirmed_layers=()),
    ]
    run_dir = write_run_dir(tmp_path, payloads)
    result = ingest_run_dir(run_dir)

    assert result["total_turns"] == 3
    assert result["summary"] == {"PASS": 1, "CONDITIONAL": 2, "FAIL": 0}
    assert result["scorecard"]["x_data_authenticity"] == round(2 / 3, 6)
    assert result["scorecard"]["y_decision_quality"] == round(2 / 3, 6)
    assert [entry["turn"] for entry in result["per_turn"]] == [1, 2, 3]
    assert result["per_turn"][0]["verdict"] == "PASS"


def test_reference_fixture_passes():
    result = ingest_run_dir(FIXTURES_DIR / "lynch_l6_passing")

    assert result["total_turns"] == 1
    assert result["summary"] == {"PASS": 1, "CONDITIONAL": 0, "FAIL": 0}
    assert result["scorecard"] == {
        "x_data_authenticity": 1.0,
        "y_decision_quality": 1.0,
        "z_prediction_vs_actual": None,
    }
    assert result["per_turn"][0]["verdict"] == "PASS"


def test_driver_replay_floor_holds():
    result = ingest_run_dir(FIXTURES_DIR / "lynch_l6_driver_replay")

    pass_rate = result["summary"]["PASS"] / result["total_turns"]
    assert result["total_turns"] == 10
    assert pass_rate >= 0.95
    assert result["scorecard"]["x_data_authenticity"] >= 0.95
    assert result["scorecard"]["y_decision_quality"] >= 0.95


def test_cli_ingest_sim_run_writes_verdicts_and_exits_zero(tmp_path, capsys):
    run_dir = write_run_dir(tmp_path, [make_payload()])
    out_path = tmp_path / "verdicts.json"

    code = main([
        "ingest-sim-run",
        "--run-dir", str(run_dir),
        "--out", str(out_path),
    ])

    assert code == 0
    stdout = json.loads(capsys.readouterr().out)
    assert stdout["total_turns"] == 1
    assert stdout["summary"] == {"PASS": 1, "CONDITIONAL": 0, "FAIL": 0}

    written = json.loads(out_path.read_text(encoding="utf-8"))
    assert written["per_turn"][0]["lynch_session_payload"]["schema_version"] == "2.0"


def test_cli_ingest_sim_run_exits_two_on_failures(tmp_path, capsys):
    run_dir = write_run_dir(
        tmp_path,
        [make_payload(classification_status="unavailable", classification_value=None)],
    )
    code = main(["ingest-sim-run", "--run-dir", str(run_dir)])
    assert code == 2
