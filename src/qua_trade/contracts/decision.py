from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Literal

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

class DecisionEvaluateRequest(BaseModel):
    request_id: str = Field(..., description="唯一的评估请求 ID")
    suite: Literal["decision"] = Field("decision", description="验收套件名称")
    mode: Literal["mock", "scripted", "live"] = Field(..., description="评估模式")
    request_timestamp: str = Field(..., description="物理请求时间戳")
    data_cutoff_timestamp: str = Field(..., description="候选系统可使用数据的最晚物理时间")
    symbols: List[str] = Field(..., description="待评估证券标的")
    market_data: Dict[str, List[Dict[str, Any]]] = Field(
        default_factory=dict,
        description="按 symbol 分组的标准化行情快照",
    )

class ClassificationEvidence(BaseModel):
    status: str = Field(..., description="classification evidence 状态")
    classification: Optional[str] = Field(None, description="Lynch 六分类")
    data_source: Optional[str] = Field(None, description="证据来源")
    reference: Optional[str] = Field(None, description="源引用 URL 或 URI")
    confidence: Optional[str] = Field(None, description="证据置信度 low/medium/high")
    criteria: List[str] = Field(default_factory=list, description="分类依据")
    filing_timestamp: Optional[str] = Field(None, description="财报或文件发布时间戳")
    publish_timestamp: Optional[str] = Field(None, description="新闻或研究发布时间戳")
    cached_at: Optional[str] = Field(None, description="缓存生成日期")
    replayed_from: Optional[str] = Field(None, description="回放来源")
    reason: Optional[str] = Field(None, description="不可用或降级原因")

class SymbolEvidence(BaseModel):
    classification_evidence: ClassificationEvidence = Field(..., description="业务分类证据")

class DecisionEvaluateResponse(BaseModel):
    status: str = Field(..., description="评估响应状态: success/failed")
    decisions: Dict[str, str] = Field(..., description="各标的推荐决策")
    confidence: float = Field(..., ge=0.0, le=1.0, description="综合置信度")
    evidence: Dict[str, SymbolEvidence] = Field(default_factory=dict, description="按标的分组的证据")
    audit: Dict[str, Any] = Field(default_factory=dict, description="评估审计信息")

class AcceptanceVerdict(BaseModel):
    verdict: Literal["PASS", "CONDITIONAL", "FAIL"] = Field(..., description="qua-trade 最终验收结论")
    findings: List[Dict[str, str]] = Field(default_factory=list, description="失败或条件通过原因")
    scorecard: Dict[str, Any] = Field(default_factory=dict, description="X/Y/Z 分数卡")
    lynch_session_payload: Optional[Dict[str, Any]] = Field(
        None,
        description="原始 Lynch conversation_simulator schema 2.0 payload，透传不再建模",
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
