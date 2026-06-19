import csv
import json
from collections import defaultdict
from pathlib import Path


CONFIG_PATH = Path("docs/quant_trading_acceptance/simulation_config.example.json")
HANDOFF_CONFIG_PATH = Path("docs/quant_trading_acceptance/handoff_config.example.json")


def test_configured_real_dataset_covers_2021_through_2024_for_all_symbols():
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    data_spec = config["data"]
    data_path = Path(data_spec["path"])
    manifest_path = data_path.with_name("manifest.json")

    assert data_spec["start_date"] == "2021-01-04"
    assert data_spec["end_date"] == "2024-12-31"
    assert data_path.is_file()
    assert manifest_path.is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["source"] == "yahoo"
    assert manifest["start"] == "2021-01-04"
    assert manifest["end"] == "2024-12-31"

    rows_by_symbol: dict[str, list[dict[str, str]]] = defaultdict(list)
    with data_path.open("r", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows_by_symbol[row["symbol"]].append(row)

    assert set(rows_by_symbol) == set(data_spec["symbols"])
    for symbol in data_spec["symbols"]:
        rows = sorted(rows_by_symbol[symbol], key=lambda item: item["date"])
        assert rows[0]["date"] == "2021-01-04"
        assert rows[-1]["date"] == "2024-12-31"
        assert len(rows) >= 950
        symbol_manifest = manifest["symbols"][symbol]
        assert symbol_manifest["first_date"] == "2021-01-04"
        assert symbol_manifest["last_date"] == "2024-12-31"
        assert symbol_manifest["rows"] == len(rows)


def test_handoff_config_uses_real_company_symbols_from_same_dataset():
    simulation_config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    handoff_config = json.loads(HANDOFF_CONFIG_PATH.read_text(encoding="utf-8"))

    assert handoff_config["data"]["path"] == simulation_config["data"]["path"]
    assert handoff_config["data"]["start_date"] == "2021-01-04"
    assert handoff_config["data"]["end_date"] == "2024-12-31"
    assert handoff_config["data"]["symbols"] == ["AAPL", "MSFT"]
