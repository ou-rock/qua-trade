from pydantic import BaseModel, Field, field_validator
from typing import Optional

class MarketDataRow(BaseModel):
    date: str = Field(..., description="行情日期 YYYY-MM-DD")
    symbol: str = Field(..., description="标的代码")
    open: float = Field(..., gt=0, description="开盘价，必须为正数")
    high: float = Field(..., gt=0, description="最高价，必须为正数")
    low: float = Field(..., gt=0, description="最低价，必须为正数")
    close: float = Field(..., gt=0, description="收盘价，必须为正数")
    volume: float = Field(..., ge=0, description="成交量，非负")
    
    # 建议可选字段
    adjusted_close: Optional[float] = Field(None, description="前复权/后复权收盘价")
    source: Optional[str] = Field(None, description="数据来源标识")
    currency: Optional[str] = Field(None, description="计价货币")
    exchange: Optional[str] = Field(None, description="交易所")

    @field_validator("low")
    @classmethod
    def validate_low_limit(cls, low: float, info) -> float:
        # 确保最低价不超过最高价、开盘价、收盘价等
        # 我们可以单独比对，但在这里 Pydantic 的 model_validator 更适合做跨字段校验。
        return low

    @field_validator("high")
    @classmethod
    def validate_high_limit(cls, high: float) -> float:
        return high

    @field_validator("date")
    @classmethod
    def validate_date_format(cls, date: str) -> str:
        # 简单检查 YYYY-MM-DD 格式
        parts = date.split("-")
        if len(parts) != 3 or len(parts[0]) != 4 or len(parts[1]) != 2 or len(parts[2]) != 2:
            raise ValueError("Date must be in YYYY-MM-DD format")
        return date

    # 跨字段校验
    def model_post_init(self, __context) -> None:
        if not (self.low <= self.open <= self.high):
            raise ValueError(f"Open price {self.open} must be between low {self.low} and high {self.high}")
        if not (self.low <= self.close <= self.high):
            raise ValueError(f"Close price {self.close} must be between low {self.low} and high {self.high}")
