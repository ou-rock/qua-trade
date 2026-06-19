import pytest
from pydantic import ValidationError
from qua_trade.contracts.decision import AcceptanceVerdict, DecisionEvaluateRequest, DecisionEvaluateResponse
from qua_trade.contracts.market_data import MarketDataRow
from qua_trade.contracts.simulation import SimulationConfig, ErrorCode

def test_market_data_row_valid():
    row = MarketDataRow(
        date="2021-01-04",
        symbol="AAPL",
        open=133.52,
        high=133.61,
        low=126.76,
        close=129.41,
        volume=143301900.0,
        adjusted_close=125.74,
        source="yahoo"
    )
    assert row.symbol == "AAPL"
    assert row.open == 133.52

def test_market_data_row_invalid_negative_price():
    with pytest.raises(ValidationError):
        # 价格不能为负
        MarketDataRow(
            date="2021-01-04",
            symbol="AAPL",
            open=-133.52,
            high=133.61,
            low=126.76,
            close=129.41,
            volume=143301900.0
        )

def test_market_data_row_invalid_date_format():
    with pytest.raises(ValidationError):
        # 日期格式不对
        MarketDataRow(
            date="2021/01/04",
            symbol="AAPL",
            open=133.52,
            high=133.61,
            low=126.76,
            close=129.41,
            volume=143301900.0
        )

def test_market_data_row_invalid_ohlc_bounds():
    with pytest.raises(ValidationError) as excinfo:
        # close 比 high 还要高
        MarketDataRow(
            date="2021-01-04",
            symbol="AAPL",
            open=133.52,
            high=133.61,
            low=126.76,
            close=140.0,
            volume=143301900.0
        )
    assert "Close price 140.0 must be between low 126.76 and high 133.61" in str(excinfo.value)

def test_simulation_config_valid():
    config_data = {
        "request_id": "sim-test-01",
        "data": {
            "path": "data/test.csv",
            "start_date": "2021-01-04",
            "end_date": "2024-12-31",
            "symbols": ["AAPL", "MSFT"]
        },
        "strategy": {
            "type": "sma_crossover",
            "parameters": {"short_window": 20, "long_window": 60}
        },
        "portfolio": {
            "initial_cash": 100000,
            "max_position_pct": 0.2
        },
        "costs": {
            "commission_bps": 1.0,
            "slippage_bps": 5.0
        },
        "execution": {
            "signal_timing": "previous_close",
            "fill_price": "next_open"
        },
        "output": {
            "dir": "runs/test"
        }
    }
    config = SimulationConfig(**config_data)
    assert config.request_id == "sim-test-01"
    assert config.portfolio.max_position_pct == 0.2

def test_error_code_enum():
    assert ErrorCode.INVALID_CONFIG == "INVALID_CONFIG"
    assert ErrorCode.LOOKAHEAD_RISK == "LOOKAHEAD_RISK"


def test_decision_evaluate_contract_accepts_handoff_bridge_payload():
    request = DecisionEvaluateRequest(
        request_id="eval-001",
        suite="decision",
        mode="mock",
        request_timestamp="2021-01-20T21:30:00Z",
        data_cutoff_timestamp="2021-01-20T21:00:00Z",
        symbols=["AAPL"],
        market_data={
            "AAPL": [
                {
                    "date": "2021-01-20",
                    "symbol": "AAPL",
                    "open": 128.660004,
                    "high": 132.490005,
                    "low": 128.550003,
                    "close": 132.029999,
                    "adjusted_close": 128.28656,
                    "volume": 104319500,
                    "source": "yahoo",
                }
            ]
        },
    )

    assert request.suite == "decision"
    assert request.market_data["AAPL"][0]["source"] == "yahoo"

    response = DecisionEvaluateResponse(
        status="success",
        decisions={"AAPL": "hold"},
        confidence=0.72,
        evidence={
            "AAPL": {
                "classification_evidence": {
                    "status": "ok",
                    "classification": "stalwart",
                    "data_source": "external_sec_edgar",
                    "reference": "https://www.sec.gov/Archives/example/aapl-10k.htm",
                    "confidence": "medium",
                    "criteria": ["large profitable platform company with mature recurring demand"],
                    "filing_timestamp": "2020-10-30T20:00:00Z",
                }
            }
        },
        audit={"request_id": "eval-001", "schema_version": "1.0"},
    )
    verdict = AcceptanceVerdict(
        verdict="PASS",
        findings=[],
        scorecard={
            "x_data_authenticity": 1.0,
            "y_decision_quality": response.confidence,
            "z_prediction_vs_actual": None,
        },
    )

    assert response.evidence["AAPL"].classification_evidence.classification == "stalwart"
    assert verdict.verdict == "PASS"
