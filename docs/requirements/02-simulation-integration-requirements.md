# 量化交易仿真系统集成验收需求文档

## 1. 目的

本文档定义另一个量化交易系统需要提供哪些输入、接口和输出，才能被验收方执行历史数据仿真，并判断其仿真能力是否满足客户验收要求。

验收目标不是证明策略一定赚钱，而是确认系统具备以下能力：

```text
能接收标准化仿真请求
能使用真实历史行情数据
能按明确策略和执行规则完成仿真
能计入手续费、滑点和仓位限制
能避免未来函数
能输出可复盘的交易流水、权益曲线和指标
能保证同一输入下结果可复现
```

## 2. 交付物要求

被验收系统至少需要提供以下交付物：

| 类型 | 必需 | 说明 |
|---|---|---|
| 仿真请求 JSON schema | 是 | 定义一次仿真需要哪些输入字段 |
| 样例仿真请求 JSON | 是 | 可直接运行的示例 |
| 历史行情数据 | 是 | CSV、Parquet、数据库或 API 均可 |
| 数据 schema | 是 | 定义行情字段、类型、时区、复权规则 |
| 可执行入口 | 是 | CLI、HTTP API、Docker、Notebook 均可 |
| 输出 schema | 是 | 定义 metrics、trades、equity curve 格式 |
| 样例输出 | 是 | 至少包含一次完整仿真结果 |
| 错误码和异常说明 | 是 | 输入错误、数据缺失、策略错误、执行失败 |
| 版本信息 | 是 | 策略版本、数据版本、仿真引擎版本 |
| 审计日志 | 建议 | 用于还原每次仿真的输入和结果 |

## 3. 输入要求

### 3.1 仿真请求 JSON

系统必须支持一个结构化仿真请求，建议命名为：

```text
simulation_config.json
```

最小字段如下：

```json
{
  "request_id": "sim-us-2021-2024-demo",
  "data": {
    "path": "data/us_daily_2021_2024.csv",
    "start_date": "2021-01-04",
    "end_date": "2024-12-31",
    "symbols": ["SPY", "QQQ", "AAPL", "MSFT"]
  },
  "strategy": {
    "type": "sma_crossover",
    "short_window": 20,
    "long_window": 60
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
    "dir": "simulation_runs/demo"
  }
}
```

### 3.2 JSON 字段说明

| 字段 | 类型 | 必需 | 说明 |
|---|---|---|---|
| `request_id` | string | 建议 | 本次仿真的唯一 ID |
| `data.path` | string | 是 | 历史行情数据路径或数据集 ID |
| `data.start_date` | string | 是 | 仿真开始日期，`YYYY-MM-DD` |
| `data.end_date` | string | 是 | 仿真结束日期，`YYYY-MM-DD` |
| `data.symbols` | array[string] | 是 | 股票池 |
| `strategy.type` | string | 是 | 策略类型 |
| `strategy.*` | object | 是 | 策略参数 |
| `portfolio.initial_cash` | number | 是 | 初始资金 |
| `portfolio.max_position_pct` | number | 是 | 单标的最大仓位比例 |
| `costs.commission_bps` | number | 是 | 手续费，bps |
| `costs.slippage_bps` | number | 是 | 滑点，bps |
| `execution.signal_timing` | string | 是 | 信号使用的时间点 |
| `execution.fill_price` | string | 是 | 成交价格规则 |
| `output.dir` | string | 是 | 结果输出目录或结果 ID |

## 4. 历史行情数据要求

### 4.1 最小行情字段

历史行情数据必须至少包含：

```text
date
symbol
open
high
low
close
volume
```

建议包含：

```text
adjusted_close
source
currency
exchange
```

### 4.2 CSV 示例

```csv
date,symbol,open,high,low,close,adjusted_close,volume,source
2021-01-04,AAPL,133.520004,133.610001,126.760002,129.410004,125.740868,143301900,yahoo
```

### 4.3 数据质量要求

系统必须检查：

```text
必需字段是否存在
日期格式是否正确
同一 symbol/date 是否重复
OHLC 是否为正数
low <= open/close <= high
volume 是否非负
股票池是否全部有数据
仿真日期范围是否有足够样本
```

若数据质量检查失败，系统必须拒绝仿真并返回明确错误。

## 5. 可执行入口要求

被验收系统可以提供以下任一种执行方式。

### 5.1 CLI

示例：

```bash
python3 run_simulation.py --config simulation_config.json
```

最低要求：

```text
退出码 0 表示成功
非 0 表示失败
stderr 或错误文件中包含失败原因
stdout 或输出文件中包含结果摘要
```

### 5.2 HTTP API

示例：

```http
POST /simulations/run
Content-Type: application/json
```

请求体为 `simulation_config.json`。

成功响应：

```json
{
  "status": "completed",
  "simulation_id": "sim-001",
  "metrics_path": "simulation_runs/sim-001/metrics.json",
  "trades_path": "simulation_runs/sim-001/trades.csv",
  "equity_curve_path": "simulation_runs/sim-001/equity_curve.csv"
}
```

失败响应：

```json
{
  "status": "failed",
  "error_code": "DATA_MISSING",
  "message": "No data found for symbol NVDA in requested date range."
}
```

### 5.3 Docker

示例：

```bash
docker run --rm \
  -v "$PWD/data:/data" \
  -v "$PWD/simulation_runs:/out" \
  quant-sim:latest \
  --config /data/simulation_config.json
```

## 6. 输出要求

每次成功仿真必须输出以下文件或等价结构。

### 6.1 `metrics.json`

必须包含：

```json
{
  "request_id": "sim-us-2021-2024-demo",
  "strategy": "sma_crossover",
  "start_date": "2021-01-04",
  "end_date": "2024-12-31",
  "symbols": ["SPY", "QQQ", "AAPL", "MSFT"],
  "initial_cash": 100000,
  "final_equity": 125000.0,
  "total_return": 0.25,
  "cagr": 0.057,
  "max_drawdown": -0.18,
  "annualized_sharpe": 0.8,
  "trades": 120,
  "commission_bps": 1.0,
  "slippage_bps": 5.0
}
```

### 6.2 `equity_curve.csv`

必须包含：

```text
date
equity
cash
active_positions
```

示例：

```csv
date,equity,cash,active_positions
2021-01-04,100000.00,100000.00,0
```

### 6.3 `trades.csv`

必须包含：

```text
date
symbol
side
shares
price
notional
cost
```

示例：

```csv
date,symbol,side,shares,price,notional,cost
2021-04-01,AAPL,buy,100,123.45,12345.00,7.41
```

## 7. 仿真正确性要求

### 7.1 时间正确性

系统必须明确区分：

```text
信号生成时间
订单生成时间
成交时间
持仓生效时间
权益计算时间
```

日线仿真中，推荐规则：

```text
使用 T 日收盘及更早数据生成信号
在 T+1 日开盘成交
不得使用 T+1 日收盘、高低价或未来公告信息决定 T+1 日开盘交易
```

### 7.2 成本正确性

仿真必须计入：

```text
手续费
滑点
点差或冲击成本，若系统支持
税费，若适用
借券成本，若支持卖空
```

### 7.3 仓位和风控

系统必须支持至少以下限制：

```text
单标的最大仓位
组合最大仓位
现金不能为无约束负数
禁止交易缺失行情的标的
禁止超出仿真股票池
```

### 7.4 可复现性

同一输入下，重复运行必须得到一致的核心结果：

```text
final_equity
total_return
max_drawdown
trades
equity_curve
trades.csv
```

若策略使用随机数，必须在请求中提供 `random_seed`。

## 8. 错误处理要求

系统应提供稳定错误码。

| 错误码 | 含义 |
|---|---|
| `INVALID_CONFIG` | JSON 字段缺失或类型错误 |
| `UNSUPPORTED_STRATEGY` | 策略类型不支持 |
| `DATA_NOT_FOUND` | 数据文件或数据集不存在 |
| `DATA_MISSING` | 某些标的或日期无数据 |
| `DATA_INVALID` | 行情字段错误，如负价格 |
| `LOOKAHEAD_RISK` | 检测到未来函数风险 |
| `SIMULATION_FAILED` | 仿真运行失败 |
| `OUTPUT_WRITE_FAILED` | 结果写入失败 |

## 9. 验收测试用例

最低验收用例：

| ID | 用例 | 期望 |
|---|---|---|
| SIM-001 | 使用样例 JSON 跑完整仿真 | 成功输出三类结果文件 |
| SIM-002 | 缺少 `data.path` | 返回 `INVALID_CONFIG` |
| SIM-003 | 股票池包含无数据标的 | 返回 `DATA_MISSING` |
| SIM-004 | 行情包含负价格 | 返回 `DATA_INVALID` |
| SIM-005 | 重复运行同一请求 | 核心结果一致 |
| SIM-006 | 手续费/滑点改大 | 结果应劣于或不优于低成本版本 |
| SIM-007 | 仓位上限改小 | 最大暴露下降 |
| SIM-008 | 日期范围缩短 | 输出日期范围随之变化 |
| SIM-009 | 不支持的策略类型 | 返回 `UNSUPPORTED_STRATEGY` |
| SIM-010 | 输出目录不可写 | 返回 `OUTPUT_WRITE_FAILED` |

## 10. 验收通过标准

### 通过

```text
所有必需交付物齐全
样例仿真可运行
输出 schema 符合要求
无未来函数
成本和仓位限制生效
同一输入结果可复现
错误处理明确
```

### 有条件通过

```text
核心仿真功能通过
存在非阻塞文档或输出字段缺口
不影响受限范围内验收
```

### 不通过

任一情况不通过：

```text
无法用标准 JSON 触发仿真
无法使用真实历史数据
输出无法复盘
检测到未来函数
不计入交易成本
结果不可复现且无随机种子
错误情况下静默失败
```

## 11. 当前参考实现

本仓库中的参考实现包括：

```text
docs/quant_trading_acceptance/simulation_config.example.json
docs/quant_trading_acceptance/handoff_config.example.json
docs/quant_trading_acceptance/simulation_input_spec.md
docs/quant_trading_acceptance/handoff_bridge.md
data/quant_trading_acceptance/us_daily_2021_2024/us_daily_2021_2024.csv
data/quant_trading_acceptance/us_daily_2021_2024/manifest.json
adapters/handoff_protocol_http_shim.py
src/qua_trade/reference/simulator.py
src/qua_trade/suites/simulation/http_suite.py
src/qua_trade/suites/decision/handoff_bridge.py
src/qua_trade/cli.py
```

本地可复现命令：

```bash
PYTHONPATH=src python3 -m qua_trade.cli run-simulation --config docs/quant_trading_acceptance/simulation_config.example.json
PYTHONPATH=src python3 -m qua_trade.cli accept-simulation-http --target http://127.0.0.1:8000 --config docs/quant_trading_acceptance/simulation_config.example.json
PYTHONPATH=src python3 -m qua_trade.cli evaluate-handoff --target http://127.0.0.1:8000 --config docs/quant_trading_acceptance/handoff_config.example.json --request-timestamp 2025-01-02T21:30:00Z --data-cutoff-timestamp 2024-12-31T21:00:00Z
```

参考实现只用于定义接口和验收基线。被验收系统可以使用完全不同的内部实现，只要满足本文档的输入、执行、输出和正确性要求。

当前仓库内置的 `us_daily_2021_2024.csv` 覆盖示例配置中的 SPY、QQQ、AAPL、MSFT 在 `2021-01-04` 到 `2024-12-31` 的 Yahoo 日线数据；`manifest.json` 记录来源 URL、每个标的的起止日期、行数和哈希。该数据用于合同、输出和复现性测试，不能作为投资收益证据。更大股票池或生产验收仍应使用经来源、授权、版本和哈希记录的数据集。
