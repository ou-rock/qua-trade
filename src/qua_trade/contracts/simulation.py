import datetime as dt
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Dict, Any, Optional
from enum import Enum

class ErrorCode(str, Enum):
    INVALID_CONFIG = "INVALID_CONFIG"
    UNSUPPORTED_STRATEGY = "UNSUPPORTED_STRATEGY"
    DATA_NOT_FOUND = "DATA_NOT_FOUND"
    DATA_MISSING = "DATA_MISSING"
    DATA_INVALID = "DATA_INVALID"
    LOOKAHEAD_RISK = "LOOKAHEAD_RISK"
    SIMULATION_FAILED = "SIMULATION_FAILED"
    OUTPUT_WRITE_FAILED = "OUTPUT_WRITE_FAILED"

class DataSpec(BaseModel):
    path: str = Field(..., description="历史行情数据路径或数据集 ID")
    start_date: str = Field(..., description="仿真开始日期，YYYY-MM-DD")
    end_date: str = Field(..., description="仿真结束日期，YYYY-MM-DD")
    symbols: List[str] = Field(..., description="仿真股票池")

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        dt.date.fromisoformat(value)
        return value

    @field_validator("symbols")
    @classmethod
    def validate_symbols(cls, value: List[str]) -> List[str]:
        symbols = [item.strip().upper() for item in value if item and item.strip()]
        if not symbols:
            raise ValueError("data.symbols must not be empty")
        return symbols

    @model_validator(mode="after")
    def validate_date_range(self) -> "DataSpec":
        if dt.date.fromisoformat(self.start_date) > dt.date.fromisoformat(self.end_date):
            raise ValueError("data.start_date must be <= data.end_date")
        return self

class StrategySpec(BaseModel):
    type: str = Field(..., description="策略类型")
    short_window: Optional[int] = Field(None, gt=0, description="短期均线窗口，sma_crossover 策略使用")
    long_window: Optional[int] = Field(None, gt=0, description="长期均线窗口，sma_crossover 策略使用")
    parameters: Dict[str, Any] = Field(
        default_factory=dict, 
        description="策略超参数，由具体策略自由定义"
    )

class PortfolioSpec(BaseModel):
    initial_cash: float = Field(..., ge=0, description="初始资金")
    max_position_pct: float = Field(
        ..., gt=0, le=1.0, description="单标的最大仓位比例，介于 0 到 1 之间"
    )

class CostsSpec(BaseModel):
    commission_bps: float = Field(..., ge=0, description="手续费费率（基点，BPS）")
    slippage_bps: float = Field(..., ge=0, description="滑点损耗（基点，BPS）")

class ExecutionSpec(BaseModel):
    signal_timing: str = Field(..., description="信号触发时间点")
    fill_price: str = Field(..., description="成交价格撮合规则")

class OutputSpec(BaseModel):
    dir: str = Field(..., description="结果输出目录或结果 ID")

class SimulationConfig(BaseModel):
    request_id: Optional[str] = Field(None, description="本次仿真的唯一 ID")
    data: DataSpec = Field(..., description="行情数据配置")
    strategy: StrategySpec = Field(..., description="策略配置")
    portfolio: PortfolioSpec = Field(..., description="组合风控配置")
    costs: CostsSpec = Field(..., description="交易成本配置")
    execution: ExecutionSpec = Field(..., description="执行和撮合契约")
    output: OutputSpec = Field(..., description="输出目标配置")

class Metrics(BaseModel):
    request_id: str
    strategy: str
    start_date: str
    end_date: str
    symbols: List[str]
    initial_cash: float
    final_equity: float
    total_return: float
    cagr: float
    max_drawdown: float
    annualized_sharpe: float
    trades: int
    commission_bps: float
    slippage_bps: float
    max_position_pct_observed: float = Field(
        default=0.0,
        ge=0.0,
        description="仿真过程中观察到的最大单标的净值占比",
    )

class EquityCurveRow(BaseModel):
    date: str = Field(..., description="交易日期 YYYY-MM-DD")
    equity: float = Field(..., description="当前总净值")
    cash: float = Field(..., description="当前剩余现金")
    active_positions: int = Field(..., description="当前持有仓位标的数量")

class TradeRow(BaseModel):
    date: str = Field(..., description="成交日期 YYYY-MM-DD")
    symbol: str = Field(..., description="证券代码")
    side: str = Field(..., description="买卖方向: buy/sell")
    shares: int = Field(..., description="成交数量")
    price: float = Field(..., description="成交均价")
    notional: float = Field(..., description="名义成交额 (shares * price)")
    cost: float = Field(..., description="交易成本 (含手续费和滑点)")
