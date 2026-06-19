import os
import json
from qua_trade.contracts.simulation import SimulationConfig, Metrics, EquityCurveRow, TradeRow
from qua_trade.contracts.market_data import MarketDataRow
from qua_trade.contracts.decision import (
    AcceptanceVerdict,
    DecisionEvaluateRequest,
    DecisionEvaluateResponse,
    DecisionRequest,
    DecisionResponse,
    OrderRequest,
    OrderResponse,
    AuditEntry,
)

EXPORT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../../../docs/contracts")
)

def export_all_schemas():
    os.makedirs(EXPORT_DIR, exist_ok=True)
    
    models = {
        "simulation_config.schema.json": SimulationConfig,
        "metrics.schema.json": Metrics,
        "equity_curve_row.schema.json": EquityCurveRow,
        "trade_row.schema.json": TradeRow,
        "market_data_row.schema.json": MarketDataRow,
        "decision_request.schema.json": DecisionRequest,
        "decision_response.schema.json": DecisionResponse,
        "decision_evaluate_request.schema.json": DecisionEvaluateRequest,
        "decision_evaluate_response.schema.json": DecisionEvaluateResponse,
        "acceptance_verdict.schema.json": AcceptanceVerdict,
        "order_request.schema.json": OrderRequest,
        "order_response.schema.json": OrderResponse,
        "audit_entry.schema.json": AuditEntry,
    }
    
    for filename, model in models.items():
        filepath = os.path.join(EXPORT_DIR, filename)
        schema = model.model_json_schema()
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(schema, f, indent=2, ensure_ascii=False)
        print(f"Exported JSON Schema: {filepath}")

if __name__ == "__main__":
    export_all_schemas()
