# QUA-Trade 低耦合 Alpha 验收与生命周期架构

QUA-Trade 的含义是 **Quality Unified Approval for Trade**，即“交易质量统一批准层”。本文是中文版 V3 架构说明，面向中文读者解释 `qua-trade` 在 alpha 验收、质量判断、有效期、复审和退休中的职责。

`qua-trade` 不是 alpha 生产者，也不是交易执行器。它不负责发现 alpha、不决定买卖什么、不下单。它负责把 producer 提交的候选 alpha 工件放进质量门里验收，并把验收裁决、审计证据和 alpha 生命周期状态输出给下游系统。

V3 的核心边界是：

- `qua-trade` 管质量、完整性、可复现性、证据闭环和 alpha 生命周期资格。
- producer 管 alpha 为什么存在、怎么发现、怎么建模、怎么生成候选工件。
- 下游交易系统管用户确认、账户风险、仓位、订单、broker 执行、成交和对账。

`qua-trade` 可以理解 alpha 的来源、衰减、风险溢价伪装、容量约束和生命周期，但不能接管 alpha 研究。它的角色是“质量门”和“生命周期闸门”：挡住假 alpha、过拟合 alpha、风险溢价伪装的 alpha、容量不适配的 alpha，以及已经过期或需要复审的 alpha。

## 1. 架构定位

完整交易链路可以很长，但 `qua-trade` 只拥有中间的质量验收和 alpha 生命周期资格部分。

```text
Producer 系统
  -> 候选 Alpha 工件
  -> qua-trade 验收器
  -> 验收裁决 + 审计工件 + Alpha 生命周期记录
  -> 下游意图 / 风控 / Broker 系统
```

`PASS` 不是交易指令。它只表示候选 alpha 在某个合同版本和验收套件下通过了质量门。它不表示账户现在可以交易，不表示用户已经批准，不表示风险限额通过，也不表示可以发送 broker 订单。

过期裁决不可继续使用。如果 `验收裁决.validity` 已经过期，下游必须把它当作无效资格，要求 producer 重新提交候选工件并重新验收。

`CONDITIONAL` 有明确责任边界。`qua-trade` 负责判断“有条件通过”以及写清楚条件。条件如何满足，要看条件属于谁：

- 如果满足条件会改变候选 alpha 内容，producer 必须重新提交并获得新裁决。
- 如果条件只是下游流程确认，例如用户确认或账户侧审批，下游可以在自己的系统里满足，但不得改写原始裁决。

alpha 生命周期管控归 `qua-trade`，因为 alpha 会衰减。`PASS` 不是永久通行证，而是一个带有效期、容量约束、风险残差约束和监控触发器的质量状态。

## 2. 职责边界

`qua-trade` 拥有：

- 验收合同文档。
- 公共请求、响应、工件的数据结构版本。
- 参考样例和基准 fixture。
- 产生 `PASS`、`CONDITIONAL`、`FAIL` 的裁决引擎。
- 黑盒验收入口，例如 HTTP 候选验证。
- 合同、fixture、裁决行为一致性的回归测试。
- 不依赖 producer 内部实现的审计记录。
- 按 `alpha_class` 定义的门槛表。
- 轻量 alpha 闭环检查：检查 producer 声明的 alpha 类别和证据形状是否一致。
- 风险残差检查：检查扣除已知风险因子后是否仍有残差 alpha。
- 容量检查：比较 `target_aum` 和 `estimated_capacity`。
- Alpha 质量生命周期记录、状态迁移、过期、复审触发和退休决策。
- `CONDITIONAL` 条件判断和条件文案。
- 候选工件哈希、来源和 replay 校验。

`qua-trade` 不拥有：

- producer 的 prompt、模型、路由、重试、模拟器设计。
- alpha 想法、信号逻辑、特征工程、研究 notebook、模型内部实现。
- producer 侧修复方案、工期估计或实现路线。
- 属于 producer 或下游的 `CONDITIONAL` 条件满足过程。
- 账户级风控政策、风险限额、kill switch。
- broker adapter、订单生成、订单重试、broker 对账。
- broker 订单产生后的交易生命周期状态。
- 成交后的组合账本、现金、持仓和归因存储。

一句话：producer 负责“怎么找到 alpha”，`qua-trade` 负责“这个 alpha 候选有没有把自己讲闭环、现在是否仍有资格进入下游”。

## 3. 低耦合原则

### 用工件合同解耦

系统之间交换不可变工件。每个工件要有模式版本、工件编号、父工件引用、时间戳、哈希和审计引用。消费者不应该导入 producer 代码，也不需要读 producer 的运行时状态，才能理解候选 alpha。

### 黑盒验收

验收套件只看公开输入输出。比如 HTTP simulation suite 检查 `/health` 和 `POST /simulations/run`，不导入候选系统代码。

### 裁决单向流动

producer 提交候选工件，`qua-trade` 输出验收裁决。下游可以拒绝、过期或执行后续流程，但不能回写和修改原始裁决。

### 生命周期是追加式记录

Alpha 生命周期是追加式质量记录。新的监控证据可以把 alpha 从 `可进入实盘候选` 移到 `需要复审`、`已过期` 或 `已退休`，但不能改写旧裁决。生命周期记录说明：这个 alpha 当前是否仍有下游资格，以及为什么。

### 明确非执行性

`qua-trade` 输出的任何内容都不是订单。下游仍必须做用户确认、账户风控、broker 翻译、幂等控制和对账。

### 失败必须留痕

所有失败都必须产生可审计证据：schema 错误、证据缺失、lookahead、输出漂移、超时、哈希不匹配、replay、风险残差失败、容量不匹配、生命周期过期等。失败不能静默消失。

### 裁决必须确定性

同一个候选工件、同一个合同版本，必须得到相同裁决和相同 finding。时间戳、无序集合、并发、随机种子和外部调用不能让裁决漂移。

## 4. Alpha 知识如何变成质量门

`qua-trade` 不产生 alpha，但必须懂 alpha，否则只能做表面 schema 校验，挡不住假 alpha。

alpha 可以来自：

- 结构性压力：强制买卖、流动性补偿、制度或业务机制。
- 行为偏差：动量、反转、恐慌、低反应、过度反应。
- 统计关系：历史相关、均值回归、配对、协整。
- 信息优势：更早、更稀缺、更干净的数据。
- 执行优势：更低成本、更好组合构建、更好风控、更稳定工程纪律。

alpha 也会死亡：

- 被别人发现后拥挤。
- 市场结构改变后失效。
- 被自己的交易规模吃掉。
- 原本就只是风险溢价，坏时候把收益还回去。
- 原本只是 p-hacking 或过拟合。

所以 V3 把 alpha 知识压成四类门：

| 质量门 | 回答的问题 | 主要证据 |
|---|---|---|
| 真伪门 | 是不是运气、挖出来的、过拟合的 | t 值、尝试次数、多重检验校正、样本外 |
| 风险残差门 | 是不是真本事，还是风险溢价 | 风险因子模型、风险调整后 alpha、尾部情景 |
| 衰减门 | 这个 alpha 还活着吗 | 有效期、实盘/回测偏离、拥挤度、失效监控 |
| 容量门 | 对这个资金规模是否还有意义 | 估算容量、目标 AUM、市场冲击说明 |

这让 `qua-trade` 能理解 alpha 的生命周期，但不越界成为 alpha 研究员。

## 5. 核心数据结构

中文版数据结构使用中文语义名，括号中保留英文机器字段名。实现时应以英文机器字段为准；中文名用于架构理解和文档沟通。

### 5.1 候选 Alpha 工件

候选 Alpha 工件是进入验收套件的不可变输入。

```yaml
候选Alpha工件:
  模式版本(schema_version): "2026.06.v3"
  来源系统(source): "producer-system"
  候选哈希(candidate_hash): "<hash>"
  输入哈希(input_hash): "<hash | null>"
  Alpha编号(alpha_id): "<稳定 alpha id | null>"
  Alpha类别(alpha_class): 结构性 | 行为性 | 统计性
  父工件(parent_refs):
    - "<source artifact ref>"
  Alpha证据(evidence):
    赚钱机制(mechanism): "<这个 alpha 凭什么赚钱>"
    t值(t_stat): <float | null>
    尝试次数(trials_count): <integer | null>
    多重检验校正(multiple_testing_correction): "<方法 | null>"
    样本外验证(out_of_sample): <bool | null>
    回测窗口(backtest_window): "<range | null>"
    风险因子模型(risk_factor_model): "<model/version | null>"
    风险调整后Alpha(risk_adjusted_alpha): <float | null>
    风险调整后t值(risk_adjusted_t_stat): <float | null>
    尾部情景(tail_scenario): "<坏时候会发生什么 | null>"
    失效监控规则(invalidation_monitor): "<rule | null>"
    拥挤度指标(crowding_metric): "<metric/ref | null>"
    估算容量(estimated_capacity): "<资金规模 | null>"
    目标AUM(target_aum): "<资金规模 | null>"
```

`Alpha类别(alpha_class)` 由 producer 声明。`qua-trade` 不推断 alpha 为什么被提出，只检查声明的类别是否有对应证据形状。

证据字段的语义：

- `t值`、`尝试次数`、`多重检验校正`、`样本外验证`：回答“是不是运气或 p-hacking”。
- `风险因子模型`、`风险调整后Alpha`、`风险调整后t值`、`尾部情景`：回答“是不是风险溢价伪装成 alpha”。
- `失效监控规则`、`拥挤度指标`：回答“alpha 是否正在衰减或拥挤”。
- `估算容量`、`目标AUM`：回答“这个资金规模是否还能吃到 alpha”。

容量和真伪正交。一个 alpha 可以是真的，但装不下目标资金规模。对小资金账户，合同可以允许轻量容量声明，不要求机构级 market-impact 模型；但仍要说明 `目标AUM <= 估算容量` 是否成立。

### 5.2 Alpha 类别闭环检查

Alpha 类别检查是轻量闭环检查，不是 alpha 研究评审。

它回答：

```text
给定 producer 声明的 Alpha类别，
候选工件是否提供了这个类别所需的证据？
```

它不回答：

```text
这个 alpha 想法是否聪明？
这个信号是不是最佳信号？
qua-trade 会不会提出这笔交易？
```

默认门槛表：

| Alpha类别 | 根因主张 | 最低显著性 | 必需证据 | 默认裁决倾向 |
|---|---|---|---|---|
| 结构性 | 强制买卖、流动性补偿、制度/业务机制 | t >= 2 | 机制说明、来源引用、有效期、容量声明 | 所有关口通过时 PASS |
| 行为性 | 低反应、动量、恐慌、强制行为 | t >= 3 | 样本外、风险调整后 alpha、尾部情景、回撤检查、容量声明 | 拥挤或尾部风险未闭环时 CONDITIONAL |
| 统计性 | 缺少耐久机制的历史关系 | t >= 4 加多重检验校正 | 样本外或纸面/实盘验证、风险调整后 alpha、失效监控、容量声明 | 默认 CONDITIONAL |

风险残差规则：

- 行为性和统计性候选必须提供 `风险因子模型`、`风险调整后Alpha`、`风险调整后t值`。
- 如果原始 `t值` 通过，但扣除已知风险因子后的残差 alpha 不显著或不为正，不应给 `PASS`。
- 结构性候选可以主要依赖机制证据，但成熟或大规模使用时也可以要求风险残差检查。

容量规则：

- `估算容量` 和 `目标AUM` 是 alpha 资格证据字段。
- 如果 `目标AUM <= 估算容量`，容量对当前目标规模闭环。
- 如果 `目标AUM > 估算容量`，默认给 `CONDITIONAL`，条件是降低目标规模或提交更强容量模型。
- 如果缺少容量证据，默认给 `CONDITIONAL`，不能静默 `PASS`。
- 容量问题表示“这个规模不适配”，不等于 alpha 是假的。

### 5.3 验收裁决

验收裁决是 `qua-trade` 的主要输出。它必须自包含，方便下游不读 producer 内部实现也能判断资格。

允许的裁决状态：

```text
PASS
CONDITIONAL
FAIL
```

```yaml
验收裁决:
  裁决(verdict): PASS | CONDITIONAL | FAIL
  合同版本(contract_version): "2026.06.v3"
  Alpha类别(alpha_class): 结构性 | 行为性 | 统计性
  有效期(validity):
    签发时间(issued_at): "<timestamp>"
    过期时间窗(expires_after): "<duration>"
    失效条件(invalidate_if):
      - "实盘 PnL 持续偏离回测阈值"
      - "风险调整后 alpha 低于阈值"
      - "目标 AUM 超过估算容量"
  风险残差(risk_residual):
    状态(status): pass | conditional | fail | not_required
    因子模型(factor_model): "<model/version | null>"
  容量(capacity):
    状态(status): pass | conditional | fail
    估算容量(estimated_capacity): "<资金规模 | null>"
    目标AUM(target_aum): "<资金规模 | null>"
  findings:
    - "<finding code>"
  候选哈希(candidate_hash): "<hash>"
  审计引用(audit_ref): "audit://..."
  生命周期引用(lifecycle_ref): "alpha-lifecycle://..."
```

`过期时间窗(expires_after)` 必填。裁决过期后，下游不能把旧 `PASS` 当成 warning 继续使用，而必须要求重新验收。

裁决不可变。如果下游因为账户风险拒绝一个通过验收的意图，那是下游生命周期事件，不改写 `qua-trade` 裁决。

### 5.4 Alpha 生命周期记录

Alpha 生命周期记录是 V3 的核心新增结构。它说明某个 alpha 当前是否仍有资格进入下游，以及为什么。

它不记录 broker 订单、成交、账户持仓、现金或组合账本。

允许的生命周期状态：

| 中文状态 | 英文状态 | 含义 |
|---|---|---|
| 已提交 | SUBMITTED | producer 已提交候选工件 |
| 验证中 | VALIDATING | `qua-trade` 正在验收 |
| 已拒绝 | REJECTED | 未通过质量门 |
| 有条件接受 | CONDITIONALLY_ACCEPTED | 条件满足前不能进入 live eligible |
| 已接受 | ACCEPTED | 通过验收，但还需看有效期和资格 |
| 可进入实盘候选 | LIVE_ELIGIBLE | 当前可被下游考虑 |
| 监控中 | MONITORING | 已进入监控周期 |
| 需要复审 | REVALIDATION_REQUIRED | 触发器要求重新验收 |
| 已过期 | EXPIRED | 有效期结束，资格无效 |
| 已退休 | RETIRED | alpha 机制或证据多次失败，不再作为候选 |

```yaml
Alpha生命周期记录:
  Alpha编号(alpha_id): "<stable alpha id>"
  当前状态(current_state): 已提交 | 验证中 | 已拒绝 | 有条件接受 |
    已接受 | 可进入实盘候选 | 监控中 | 需要复审 | 已过期 | 已退休
  当前资格(current_eligibility): eligible | ineligible | conditional
  合同版本(contract_version): "2026.06.v3"
  最新候选哈希(latest_candidate_hash): "<hash>"
  最新裁决引用(latest_verdict_ref): "verdict://..."
  有效期(validity):
    签发时间(issued_at): "<timestamp>"
    过期时间窗(expires_after): "<duration>"
  复审(revalidation):
    最迟复审时间(required_after): "<timestamp | null>"
    触发器(triggers):
      - "有效期过期"
      - "实盘 PnL 持续偏离回测"
      - "风险调整后 alpha 低于阈值"
      - "目标 AUM 超过估算容量"
      - "拥挤度指标越过阈值"
  容量快照(capacity_snapshot):
    估算容量(estimated_capacity): "<资金规模 | null>"
    目标AUM(target_aum): "<资金规模 | null>"
  残差快照(residual_snapshot):
    风险因子模型(risk_factor_model): "<model/version | null>"
    风险调整后Alpha(risk_adjusted_alpha): <float | null>
  状态历史引用(state_history_ref): "audit://..."
```

生命周期迁移规则：

- `PASS` 可以创建 `已接受`，在有效期和监控规则满足时进入 `可进入实盘候选`。
- `CONDITIONAL` 创建 `有条件接受`。条件满足前不能进入 `可进入实盘候选`。
- 如果满足条件会改变候选 alpha 内容，producer 必须重新提交。
- 有效期过期后，状态进入 `已过期`，下游资格为 false。
- 实盘偏离、残差 alpha 塌陷、拥挤度越阈值、容量不适配等触发器会把状态移到 `需要复审`。
- 多次复审失败、机制消失、残差 alpha 归零，可以把状态移到 `已退休`。
- 新验收只追加新状态事件，不改写历史裁决和历史生命周期事件。

### 5.5 审计工件

审计工件解释裁决为什么发生，并让未来复盘者能复现或理解当时无法复现的原因。

典型内容：

- 输入哈希和原始输入引用。
- 候选哈希校验结果。
- schema 版本、合同版本、suite 版本。
- Alpha 类别门槛表版本。
- 风险因子模型版本和残差 alpha 证据。
- 容量证据和目标规模比较。
- 生命周期状态迁移和触发器元数据。
- 命令或 HTTP 请求元数据。
- 验收 findings。
- 超时和耗时元数据。
- 确定性 replay 证据。
- 参考 fixture 对比。

## 6. 数据流

`qua-trade` 拥有的验收与生命周期流：

```text
候选 Alpha 工件
  -> 完整性检查
  -> Alpha 类别闭环检查
  -> 风险残差检查
  -> 容量检查
  -> 验收裁决
  -> Alpha 生命周期记录
  -> 复审 / 过期 / 退休循环
  -> 审计工件
```

完整上下文中的边界：

```text
数据快照
  -> 候选 Alpha 工件
  -> qua-trade 验收与生命周期管控
  -> 下游意图边界
  -> 用户确认
  -> 账户风控
  -> 订单票据
  -> Broker
  -> 成交报告
  -> 对账
```

生命周期监控流：

```text
Alpha 生命周期记录
  -> 监控证据
  -> 触发器评估
  -> 可进入实盘候选 | 监控中 | 需要复审 | 已过期 | 已退休
  -> 下游资格快照
```

这体现了 alpha 的现实：验收不是一次性仪式。alpha 会衰减、拥挤、失去残差收益，或在目标规模下被市场冲击吃掉。

## 7. 失败处理

| 失败类别 | `qua-trade` 响应 | 责任 |
|---|---|---|
| 工件被篡改或 replay | `FAIL`，记录哈希/来源 finding | `qua-trade` |
| schema 无效 | `FAIL`，记录 schema finding | `qua-trade` |
| Alpha 类别证据不闭环 | `FAIL` 或 `CONDITIONAL` | `qua-trade` |
| 缺少必要证据 | `FAIL` 或 `CONDITIONAL` | `qua-trade` |
| 必需风险残差缺失 | `FAIL`，记录 residual-risk finding | `qua-trade` |
| 原始 t 值过但残差 alpha 不显著 | `FAIL` 或强 `CONDITIONAL` | `qua-trade` |
| 必需尾部情景缺失 | `CONDITIONAL` 或 `FAIL` | `qua-trade` |
| 容量证据缺失 | `CONDITIONAL` | `qua-trade` |
| `目标AUM > 估算容量` | `CONDITIONAL`，要求降规模或重提容量模型 | `qua-trade` |
| lookahead 风险 | `FAIL` | `qua-trade` |
| 输出漂移 | `FAIL` | `qua-trade` |
| 候选超时 | `FAIL`，记录 timeout metadata | `qua-trade` |
| 非确定性裁决 | `FAIL` 或 CI failure | `qua-trade` |
| 生命周期监控触发 | 状态移到 `需要复审` | `qua-trade` |
| 裁决或生命周期过期 | 状态移到 `已过期`，下游资格 false | `qua-trade` |
| 多次复审失败 | 状态移到 `已退休` | `qua-trade` |
| 用户拒绝意图 | 下游生命周期事件 | 下游 |
| 风控阻断交易 | 下游生命周期事件 | 下游 |
| broker 拒单 | 下游生命周期事件 | 下游 |

不变量：每次拒绝、过期、复审和退休都必须有工件轨迹。

## 8. 信任边界

`qua-trade` 信任：

- 合同版本发布流程。
- 已发布合同版本不可变。
- 自己的 append-only 审计存储。
- 固定合同版本下的确定性裁决引擎。
- 固定合同版本下的 alpha 生命周期状态机。

`qua-trade` 不信任：

- producer 声称“已经合规”。
- producer 内部实现。
- 没有证据形状支持的 `alpha_class`。
- 没有风险因子模型引用的残差 alpha 声明。
- 没有目标规模比较的容量声明。
- 未经过哈希和来源校验的候选工件。
- 下游事件作为改写原始裁决的理由。
- 绕过生命周期记录的下游资格声明。

设计原则：信任假设必须可见、可测试、可审计。

## 9. 合同版本和漂移控制

版本化内容包括：

- 中文和英文合同文档。
- pydantic 模型。
- 导出的 JSON Schema。
- Alpha 类别门槛表。
- 风险因子模型要求。
- 容量政策阈值。
- 有效期语义。
- 生命周期状态 schema 和迁移规则。
- reference fixture。
- 裁决引擎。
- 生命周期迁移引擎。
- 回归测试。

如果 prose 和代码不一致，当前可观察行为以裁决引擎为准，但文档必须修正。为了防止静默漂移：

- schema 或 engine 变化必须 bump 合同版本并更新 changelog。
- CI 必须验证 JSON Schema 与 pydantic 模型一致。
- prose 合同必须引用具体版本号。
- prose 合同不得用“latest/current”指代规则。
- 门槛表、风险因子模型、残差阈值、容量政策、生命周期触发器变化都必须作为合同变化评审。

## 10. 中文术语到英文字段映射

| 中文术语 | 英文字段/结构 | 说明 |
|---|---|---|
| 候选 Alpha 工件 | `CandidateArtifact` | producer 提交的不可变候选输入 |
| Alpha 证据 | `evidence` | 证明 alpha 质量闭环的证据集合 |
| Alpha 类别 | `alpha_class` | `structural` / `behavioral` / `statistical` |
| 结构性 | `structural` | 有较强机制或结构根因 |
| 行为性 | `behavioral` | 来自人性偏差或行为模式 |
| 统计性 | `statistical` | 主要来自历史统计关系 |
| 赚钱机制 | `mechanism` | alpha 凭什么赚钱 |
| t 值 | `t_stat` | 原始统计显著性 |
| 尝试次数 | `trials_count` | 防止 p-hacking 的研究自由度证据 |
| 多重检验校正 | `multiple_testing_correction` | 对多次尝试后的显著性修正 |
| 样本外验证 | `out_of_sample` | 非训练样本上的验证 |
| 风险因子模型 | `risk_factor_model` | 用于扣除已知风险暴露 |
| 风险调整后 Alpha | `risk_adjusted_alpha` | 扣风险后的残差 alpha |
| 风险调整后 t 值 | `risk_adjusted_t_stat` | 残差 alpha 的显著性 |
| 尾部情景 | `tail_scenario` | 坏时候会亏什么 |
| 失效监控规则 | `invalidation_monitor` | 什么情况下需要复审或失效 |
| 拥挤度指标 | `crowding_metric` | 多少资金或参与者已经在做 |
| 估算容量 | `estimated_capacity` | alpha 在不明显损害收益前能容纳的资金 |
| 目标 AUM | `target_aum` | 当前想投入的资金规模 |
| 验收裁决 | `AcceptanceVerdict` | `PASS` / `CONDITIONAL` / `FAIL` |
| 风险残差 | `risk_residual` | 风险调整结果状态 |
| 容量 | `capacity` | 当前目标规模是否适配 |
| Alpha 生命周期记录 | `AlphaLifecycleRecord` | 当前资格、状态和复审记录 |
| 当前资格 | `current_eligibility` | `eligible` / `conditional` / `ineligible` |
| 审计工件 | `AuditArtifact` | 可复盘的证据记录 |

## 11. 非目标

这份架构不设计：

- prompt 模板。
- producer 修复流程。
- alpha 发现逻辑。
- alpha 模型内部实现。
- producer 的研究 notebook 或特征工程。
- broker 订单 payload。
- 账户政策配置。
- 用户交易批准 UX。
- 成交后的组合账本。
- 自动下单。
- broker 订单后的交易生命周期状态。

这些应由各自系统设计。`qua-trade` 只定义它们可以消费的质量资格工件。

## 12. 完成标准

未来读者应该能回答：

- `qua-trade` 拥有什么？
- `qua-trade` 明确不拥有什么？
- 哪个工件进入验收器？
- 哪个工件离开验收器？
- 为什么 `PASS` 不是交易指令？
- `验收裁决` 为什么必须自包含？
- 有效期过期后发生什么？
- 谁满足 `CONDITIONAL` 条件？
- 什么时候条件满足必须重新提交候选？
- `Alpha类别` 控制什么？
- 哪些 alpha 闭环检查可以做，且不越界接管 alpha 研究？
- 什么证据说明候选不是风险溢价伪装？
- 原始 t 值通过但风险调整后 alpha 失败时怎么办？
- `目标AUM` 和 `估算容量` 如何比较？
- 当前 alpha 处于什么生命周期状态？
- 什么时候 alpha 进入 `需要复审`、`已过期`、`已退休`？
- 为什么 alpha 生命周期管控属于 `qua-trade`，但交易执行仍属于下游？
- 哈希、来源、replay 失败如何处理？
- 失败、过期、复审和退休如何留痕？

如果未来章节开始教 producer 怎么改 prompt、路由、模拟器、broker adapter、账户政策或 alpha 逻辑，那就越过了本文边界。
