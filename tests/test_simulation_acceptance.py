import csv
import json
from pathlib import Path

from qua_trade.cli import main


DATES = [
    "2021-01-04",
    "2021-01-05",
    "2021-01-06",
    "2021-01-07",
    "2021-01-08",
    "2021-01-11",
    "2021-01-12",
    "2021-01-13",
]


def write_market_data(path: Path, *, negative_price: bool = False, omit_symbol: str | None = None) -> None:
    rows = []
    closes = {
        "AAA": [10.0, 10.5, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0],
        "BBB": [20.0, 19.7, 19.4, 19.1, 18.8, 18.5, 18.2, 17.9],
    }
    for symbol, prices in closes.items():
        if symbol == omit_symbol:
            continue
        for date, close in zip(DATES, prices):
            open_price = close + 0.05
            if negative_price and symbol == "AAA" and date == DATES[2]:
                open_price = -open_price
            rows.append(
                {
                    "date": date,
                    "symbol": symbol,
                    "open": f"{open_price:.2f}",
                    "high": f"{max(open_price, close) + 0.25:.2f}",
                    "low": f"{min(open_price, close) - 0.25:.2f}",
                    "close": f"{close:.2f}",
                    "adjusted_close": f"{close:.2f}",
                    "volume": "1000000",
                    "source": "fixture",
                }
            )

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "date",
                "symbol",
                "open",
                "high",
                "low",
                "close",
                "adjusted_close",
                "volume",
                "source",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)


def write_config(
    path: Path,
    data_path: Path,
    out_dir: Path,
    *,
    symbols: list[str] | None = None,
    strategy_type: str = "sma_crossover",
    commission_bps: float = 1.0,
    slippage_bps: float = 5.0,
    max_position_pct: float = 0.5,
    end_date: str = "2021-01-13",
    include_data_path: bool = True,
) -> dict:
    data = {
        "start_date": "2021-01-04",
        "end_date": end_date,
        "symbols": symbols or ["AAA", "BBB"],
    }
    if include_data_path:
        data["path"] = str(data_path)

    config = {
        "request_id": "sim-fixture",
        "data": data,
        "strategy": {
            "type": strategy_type,
            "short_window": 2,
            "long_window": 3,
        },
        "portfolio": {
            "initial_cash": 10000.0,
            "max_position_pct": max_position_pct,
        },
        "costs": {
            "commission_bps": commission_bps,
            "slippage_bps": slippage_bps,
        },
        "execution": {
            "signal_timing": "previous_close",
            "fill_price": "next_open",
        },
        "output": {
            "dir": str(out_dir),
        },
    }
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return config


def run_fixture(tmp_path: Path, **overrides) -> tuple[int, Path]:
    data_path = tmp_path / "market_data.csv"
    out_dir = tmp_path / "run"
    config_path = tmp_path / "simulation_config.json"
    write_market_data(data_path, negative_price=overrides.pop("negative_price", False))
    write_config(config_path, data_path, out_dir, **overrides)
    return main(["run-simulation", "--config", str(config_path)]), out_dir


def load_metrics(out_dir: Path) -> dict:
    return json.loads((out_dir / "metrics.json").read_text(encoding="utf-8"))


def test_run_simulation_from_standard_json_writes_required_outputs(tmp_path, capsys):
    code, out_dir = run_fixture(tmp_path)

    assert code == 0
    assert (out_dir / "metrics.json").is_file()
    assert (out_dir / "trades.csv").is_file()
    assert (out_dir / "equity_curve.csv").is_file()
    assert load_metrics(out_dir)["request_id"] == "sim-fixture"
    assert load_metrics(out_dir)["trades"] > 0
    assert "completed" in capsys.readouterr().out


def test_invalid_config_missing_data_path_returns_invalid_config(tmp_path, capsys):
    data_path = tmp_path / "market_data.csv"
    config_path = tmp_path / "simulation_config.json"
    write_market_data(data_path)
    write_config(config_path, data_path, tmp_path / "run", include_data_path=False)

    code = main(["run-simulation", "--config", str(config_path)])

    assert code == 2
    assert json.loads(capsys.readouterr().err)["error_code"] == "INVALID_CONFIG"


def test_missing_symbol_returns_data_missing(tmp_path, capsys):
    code, _ = run_fixture(tmp_path, symbols=["AAA", "MISSING"])

    assert code == 2
    assert json.loads(capsys.readouterr().err)["error_code"] == "DATA_MISSING"


def test_negative_market_price_returns_data_invalid(tmp_path, capsys):
    code, _ = run_fixture(tmp_path, negative_price=True)

    assert code == 2
    assert json.loads(capsys.readouterr().err)["error_code"] == "DATA_INVALID"


def test_repeated_runs_are_reproducible(tmp_path):
    data_path = tmp_path / "market_data.csv"
    write_market_data(data_path)
    config_a = tmp_path / "a.json"
    config_b = tmp_path / "b.json"
    out_a = tmp_path / "run-a"
    out_b = tmp_path / "run-b"
    write_config(config_a, data_path, out_a)
    write_config(config_b, data_path, out_b)

    assert main(["run-simulation", "--config", str(config_a)]) == 0
    assert main(["run-simulation", "--config", str(config_b)]) == 0

    for filename in ("metrics.json", "trades.csv", "equity_curve.csv"):
        assert (out_a / filename).read_text(encoding="utf-8") == (out_b / filename).read_text(encoding="utf-8")


def test_higher_costs_do_not_improve_final_equity(tmp_path):
    _, low_cost_out = run_fixture(tmp_path / "low", commission_bps=0.0, slippage_bps=0.0)
    _, high_cost_out = run_fixture(tmp_path / "high", commission_bps=25.0, slippage_bps=25.0)

    assert load_metrics(high_cost_out)["final_equity"] <= load_metrics(low_cost_out)["final_equity"]


def test_lower_position_limit_reduces_observed_exposure(tmp_path):
    _, loose_out = run_fixture(tmp_path / "loose", max_position_pct=1.0)
    _, tight_out = run_fixture(tmp_path / "tight", max_position_pct=0.25)

    assert load_metrics(tight_out)["max_position_pct_observed"] < load_metrics(loose_out)["max_position_pct_observed"]


def test_shorter_date_range_changes_output_range(tmp_path):
    _, full_out = run_fixture(tmp_path / "full")
    _, short_out = run_fixture(tmp_path / "short", end_date="2021-01-08")

    assert load_metrics(full_out)["end_date"] == "2021-01-13"
    assert load_metrics(short_out)["end_date"] == "2021-01-08"
    full_rows = (full_out / "equity_curve.csv").read_text(encoding="utf-8").splitlines()
    short_rows = (short_out / "equity_curve.csv").read_text(encoding="utf-8").splitlines()
    assert len(short_rows) < len(full_rows)


def test_unsupported_strategy_returns_unsupported_strategy(tmp_path, capsys):
    code, _ = run_fixture(tmp_path, strategy_type="clairvoyant_strategy")

    assert code == 2
    assert json.loads(capsys.readouterr().err)["error_code"] == "UNSUPPORTED_STRATEGY"


def test_output_dir_under_file_returns_output_write_failed(tmp_path, capsys):
    data_path = tmp_path / "market_data.csv"
    write_market_data(data_path)
    file_parent = tmp_path / "not-a-directory"
    file_parent.write_text("blocking path", encoding="utf-8")
    config_path = tmp_path / "simulation_config.json"
    write_config(config_path, data_path, file_parent / "run")

    code = main(["run-simulation", "--config", str(config_path)])

    assert code == 2
    assert json.loads(capsys.readouterr().err)["error_code"] == "OUTPUT_WRITE_FAILED"


def test_documented_sample_config_runs_with_output_override(tmp_path):
    config_path = Path("docs/quant_trading_acceptance/simulation_config.example.json")

    assert main(["run-simulation", "--config", str(config_path), "--out-dir", str(tmp_path / "sample-run")]) == 0
