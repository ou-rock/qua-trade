from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class DecisionRequest(BaseModel):
    request_id: str = Field(..., description="唯一的决策请求 ID")
    data_date: str = Field(..., description="决策基准交易日 YYYY-MM-DD")
    symbols: List[str] = Field(..., description="待决策的证券标的列表")

class DecisionResponse(BaseModel):
    status: str = Field(..., description="决策状态: success/failed")
    decisions: Dict[str, str] = Field(
        ..., description="各标的的推荐决策映射，如 AAPL: buy, MSFT: hold"
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="对本轮决策的综合置信度分数"
    )
    audit: Dict[str, Any] = Field(
        default_factory=dict, 
        description="包含审计和 replayed_from 快照信息的元数据"
    )

class OrderRequest(BaseModel):
    order_id: str = Field(..., description="系统内部订单唯一 ID")
    symbol: str = Field(..., description="交易标的代码")
    side: str = Field(..., description="交易方向: buy/sell")
    shares: int = Field(..., gt=0, description="订单股数")
    price: float = Field(..., gt=0, description="限价单报价")

class OrderResponse(BaseModel):
    status: str = Field(..., description="订单执行状态: filled/rejected/cancelled")
    order_id: str = Field(..., description="订单唯一 ID")
    filled_shares: int = Field(default=0, ge=0, description="实际成交股数")
    filled_price: Optional[float] = Field(None, description="实际成交均价")
    commission: float = Field(default=0.0, ge=0.0, description="本次交易产生的真实佣金手续费")

class AuditEntry(BaseModel):
    skill: str = Field(..., description="触发决策的策略技能组件 ID")
    timestamp: str = Field(..., description="决策记录的时间戳")
    schema_version: str = Field("2.0", description="使用的契约 Schema 版本")
    diff: List[str] = Field(default_factory=list, description="状态变动差异 JSON Pointers")
    notes: Optional[str] = Field(None, max_length=280, description="简短审计说明")
