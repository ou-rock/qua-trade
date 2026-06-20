import argparse
import json
import sys
from pathlib import Path

from qua_trade.reference.simulator import SimulationRunError, run_from_config_path
from qua_trade.suites.decision.handoff_bridge import run_handoff_evaluation
from qua_trade.suites.decision.sim_run_ingest import ingest_run_dir, write_verdicts_json
from qua_trade.suites.simulation.http_suite import run_http_simulation_acceptance


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qua-trade",
        description="Quant trading simulation acceptance tools.",
    )
    subparsers = parser.add_subparsers(dest="command")

    run_parser = subparsers.add_parser(
        "run-simulation",
        help="Run the local deterministic reference simulation from a JSON config.",
    )
    run_parser.add_argument("--config", required=True, help="Path to simulation_config JSON.")
    run_parser.add_argument("--out-dir", help="Override output.dir from the config.")

    handoff_parser = subparsers.add_parser(
        "evaluate-handoff",
        help="Evaluate a handoff-protocol HTTP shim using a simulation config as market-data input.",
    )
    handoff_parser.add_argument("--target", required=True, help="Base URL for the handoff-protocol HTTP shim.")
    handoff_parser.add_argument("--config", required=True, help="Path to simulation_config JSON.")
    handoff_parser.add_argument("--request-timestamp", required=True, help="Decision request timestamp.")
    handoff_parser.add_argument("--data-cutoff-timestamp", required=True, help="Latest timestamp the target may use.")
    handoff_parser.add_argument("--mode", default="mock", choices=["mock", "scripted", "live"])
    handoff_parser.add_argument("--timeout-sec", type=float, default=5.0)

    simulation_http_parser = subparsers.add_parser(
        "accept-simulation-http",
        help="Run black-box HTTP acceptance against a candidate /simulations/run endpoint.",
    )
    simulation_http_parser.add_argument("--target", required=True, help="Base URL for the candidate simulation API.")
    simulation_http_parser.add_argument("--config", required=True, help="Path to simulation_config JSON.")
    simulation_http_parser.add_argument("--timeout-sec", type=float, default=5.0)

    ingest_parser = subparsers.add_parser(
        "ingest-sim-run",
        help="Ingest a Lynch conversation_simulator sim-run directory into per-turn AcceptanceVerdict records.",
    )
    ingest_parser.add_argument("--run-dir", required=True, help="Path to a sim-runs/<ts>-<label> directory.")
    ingest_parser.add_argument("--out", help="Optional path to write the full verdicts JSON; summary always prints to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        parser.print_help()
        return 0

    args = parser.parse_args(argv)
    if args.command == "run-simulation":
        try:
            result = run_from_config_path(
                Path(args.config),
                output_dir_override=Path(args.out_dir) if args.out_dir else None,
            )
        except SimulationRunError as exc:
            print(
                json.dumps({"error_code": exc.code.value, "message": exc.message}, ensure_ascii=False, sort_keys=True),
                file=sys.stderr,
            )
            return 2
        print(
            json.dumps(
                {
                    "status": "completed",
                    "metrics_path": str(result.output_dir / "metrics.json"),
                    "trades_path": str(result.output_dir / "trades.csv"),
                    "equity_curve_path": str(result.output_dir / "equity_curve.csv"),
                    "final_equity": result.metrics["final_equity"],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0

    if args.command == "evaluate-handoff":
        result = run_handoff_evaluation(
            args.target,
            Path(args.config),
            request_timestamp=args.request_timestamp,
            data_cutoff_timestamp=args.data_cutoff_timestamp,
            mode=args.mode,
            timeout_sec=args.timeout_sec,
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["verdict"] != "FAIL" else 2

    if args.command == "accept-simulation-http":
        result = run_http_simulation_acceptance(
            args.target,
            Path(args.config),
            timeout_sec=args.timeout_sec,
        )
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["verdict"] != "FAIL" else 2

    if args.command == "ingest-sim-run":
        result = ingest_run_dir(Path(args.run_dir))
        write_verdicts_json(result, Path(args.out) if args.out else None)
        summary = {
            "run_dir": result["run_dir"],
            "total_turns": result["total_turns"],
            "summary": result["summary"],
            "scorecard": result["scorecard"],
        }
        print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
        return 0 if result["summary"]["FAIL"] == 0 else 2

    parser.print_help()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
