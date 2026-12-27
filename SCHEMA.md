# Power-Tree Agent 数据契约与执行协议

**契约版本 1.0.0 · 2026-12-26 · API /api/v1**  
本文是 V1 前后端、Python 引擎、商城、仿真和 EDA 之间的规范。工程算法、测试 TB1～TB7 与安全步骤见 [PLAN.md](PLAN.md)，界面映射见 [UI_SPEC.md](UI_SPEC.md)。示例仅演示格式，不代表已生成设计、已采购、已仿真或已获写权限。

## 1. 传输与通用类型

### 1.1 类型语法和权威来源

- 下文 `Type = {field:T, field2?:U}` 为结构定义，除 `?` 外均必填。`T?` 表示值可为 JSON null，字段仍须出现。`T[]` 为数组，`T[+]` 为非空数组，`Map<K,V>` 为 JSON 对象，`A | B` 为联合，裸大写枚举在 JSON 中为同名字符串。`extends` 表示字段平铺合并。类型定义块不作为业务代码复制到仓库。
- 严格拒绝额外字段、重复 JSON 键、隐式数字转换和未知枚举。UTF-8、camelCase、大小写敏感，显示名不得用作主键。`Str` 非空且去首尾空格，默认最多 256 个 Unicode 字符。`Text` 1～32768 字符，`Bool` 为 JSON 布尔，`Int` 为安全整数，`Nat` ≥0，`Pos` ≥1。`Id` 匹配 `^[a-z][a-z0-9_-]{0,63}$`，新对象用类型前缀加小写 UUID 去连字符。示例可用稳定短 ID。`Time` 为 UTC RFC3339 毫秒精度，后缀 Z。`Hash` 为 64 位小写十六进制 SHA-256。`Rev` 为从 1 开始的工程修订号。JSON Pointer 的根路径特许用空串。类型定义中的花括号覆盖字段而非任意对象，Map 的键可变但必须符合对应键类型。
- `Dec` 是十进制字符串，语法 `^-?(0|[1-9][0-9]*)(\.[0-9]+)?$`，最多 34 位有效数字、最多 48 位小数。禁用指数、NaN、Infinity、逗号、带单位文本和 JSON 浮点。规范化去小数尾零和无用小数点，负零变 `"0"`。`Ratio` 为非负 Dec，效率和概率范围 0～1。`Q` 是物理量，`Range` 必须同量纲且 min ≤ nominal ≤ max。计数、坐标与序号可用整数。实测波形二进制另存，JSON 只传摘要与引用。
- 工程量统一为 V、A、W、Hz、H、F、Ohm、s、degC、K/W 等。入口可显式接受 mV、mA、µA、uA、kHz、MHz、nH、uH、µH、pF、nF、uF、µF、mOhm、kOhm、ms、us、µs、% 等，Python 校验量纲并规范化。`"0.2"` 表示 20% 的比例。伏峰峰值和直流值都用 V，由字段或 metric 区分。任何量纲错误在求解前拒绝。
- Pydantic v2 定义唯一运行时契约，禁用额外字段。发布独立的输入/序列化 JSON Schema 2020-12 和 OpenAPI 3.1，Dec 在输入输出均为字符串。前端类型从公开 schema 生成，Zod 仅作表单预检，服务端再验。JSON 示例存为契约测试，按标题给出的嵌套类型校验。主版本不兼容则只读并要求显式迁移。次版本仅允许增加可选字段，迁移保留旧审计和源摘要。[Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/) · [FastAPI 客户端生成](https://fastapi.tiangolo.com/advanced/generate-clients/)

```text
Unit = V | A | W | Hz | H | F | Ohm | s | degC | K/W | K | V/s | A/s | ppm/K | 1
Q = {value:Dec, unit:Unit}
Range = {min:Q, nominal:Q, max:Q}
Origin = USER | DATASHEET | POLICY | CALCULATED | MEASURED | UNKNOWN
Trace = {path:Str, origin:Origin, evidenceId:Id?, note:Text?, confirmed:Bool}
Evidence = {id:Id, kind:USER_INPUT | MANUAL | POLICY | CATALOG | MODEL | RUN | MEASUREMENT,
            locator:Str, revision:Str, section:Str?, hash:Hash, capturedAt:Time}
ArtifactRef = {id:Id, kind:Str, hash:Hash}
Document<T> = {schemaVersion:Str, id:Id, kind:Str, projectId:Id, revision:Rev,
               createdAt:Time, producer:Str, inputs:ArtifactRef[], payloadHash:Hash, payload:T}
BlobRef = {id:Id, hash:Hash, mediaType:Str, bytes:Nat}
Verdict = PASS | WARN | FAIL | UNKNOWN | NA
```

`Unit` 中的 `1` 在 JSON 中写成字符串 `"1"`。`path` 为指向本载荷的 RFC 6901 JSON Pointer。`locator` 为公开 URL、脱敏记录 ID 或本地对象 ID，禁止绝对私有路径、授权令牌和可执行内容。来源按字段最长前缀继承。用户输入中的数字保留原文或字段证据，模型提取须经确认。`UNKNOWN` 的值必须为空或明确缺项，`confirmed=false`。任何会影响硬判据的默认策略须展示来源并确认。采购和仿真信息另由其专属快照记录。

### 1.2 版本、引用与可复现性

1. 本文 JSON 示例均为命名载荷或子对象。工程产物通过 `Document<T>` 包装，`kind` 取载荷类型名，如 `PowerTree`，`schemaVersion="1.0.0"`。`ArtifactRef.id` 必须对应文档 ID、`hash` 必须等于其 payloadHash，且 kind 一致。Blob 只由服务端受控对象库解析。
2. 计算摘要前字符串正规化为 NFC，Dec 转规范串。按 UTF-8 JSON、对象键 Unicode 码点升序、无多余空格、不转义中文、无 BOM、禁止非有限值。列表保留语义顺序。无序集合先按稳定 id 排序，端点按 instanceId/pin 排序。`payloadHash` 只覆盖规范化 payload。复算缓存键额外覆盖 schemaVersion、算法版本、输入引用的 kind/hash、策略和环境摘要。结果复现比较 `payload` 中工程事实，排除独立运行标识、时间、展示布局与日志位置，不能排除阈值、角点和证据指纹。
3. 每次确认需求、拓扑、策略、锁料或修复建立新修订，旧文档只读。运行结果绑定输入修订，同一修订新增产物不增加工程修订号。新修订仅在依赖指纹一致时可用新包装引用旧内容并保留来源。历史结果不可覆盖新状态。`ViewState` 单独版本化，不参与工程摘要。
4. 项目范围内的 `...Id` 指向该类对象的唯一 ID。跨文档引用除明确指向子对象外，均保存对应 `Document.inputs`。图、计算、BOM、IR、仿真、报告、写入与回读必须属于同一项目和同一有效修订。数据包与外部快照可以按不可变引用复用。缺目标、指纹不符、引用循环一律拒绝。

## 2. 需求、策略与 LLM 边界

```text
SourceSpec = {id:Id, label:Str, voltage:Range, continuousLimit:Q?, peakLimit:Q?, peakDuration:Q?}
Step = {low:Q, high:Q, rise:Q, fall:Q, hold:Q, maxDeviation:Ratio, recovery:Q}
LoadSpec = {id:Id, label:Str, voltage:Q, tolerance:Ratio, ripplePp:Q?, light:Q?,
            continuous:Q, peak:Q?, peakDuration:Q?, step:Step?, lowNoise:Bool}
Objective = COST | EFFICIENCY | PART_COUNT | MIN_MARGIN
RequirementSpec = {source:SourceSpec, loads:LoadSpec[+], ambient:Range?, currentReserve:Ratio?,
                   boards:Pos, objectives:Objective[+], allowedPackages:Str[], constraints:Text[],
                   traces:Trace[+], missing:Str[]}
DesignPolicy = {id:Id, version:Str, maxBudgetIterations:Pos, maxHealAttempts:Nat,
                stockTtlSeconds:Pos, maxQueryAttempts:Pos, maxCandidatesPerRole:Pos,
                maxCombinations:Pos, requiredChecks:Str[+], requiredScenarios:Id[],
                simulationRequired:Bool, purchaseRegion:Str, assumptions:Trace[]}
PartLock = {nodeId:Id, role:Str, manufacturer:Str, mpn:Str, lcscId:LcscId?, reason:Str}
DesignInput = {requirements:RequirementSpec, tree:PowerTree, policy:DesignPolicy,
               locks:PartLock[], evidence:Evidence[+]}
```

输入正电压，连续负载 >0，轻载 ≥0 且 ≤连续，峰值 ≥连续，峰值和持续时间同时存在，持续/边沿时间 >0。电源峰值和时长成对。容差、纹波及温度必须与所属公式适用范围一致。`allowedPackages=[]` 表示无额外限制，`objectives` 按优先级去重。`constraints` 的自由文本必须转成有出处的结构化约束或标记未解析，不能据此静默通过。V1 不实现复杂时序和负载互斥编组。峰值默认同时发生，不能将阶跃上限、连续电流和峰值三次相加。

默认策略固定 20 次预算迭代、最多 3 轮修复、库存有效期 86400 s、只读查询最多 3 次、每个角色 50 候选、每级 10000 个整组组合。它们是项目运行上限，非芯片参数。截断必须报告并可调整后重跑。主发布策略 `simulationRequired=true`，M4 仅有隔离草稿路径。未填必需值用独立 FormDraft 保存，结构齐全但依据不足可保存 DRAFT 设计，需用户确认的字段放入 `missing`，运行时按受影响检查项阻断。不能通过客户端删改 requiredChecks、降低策略或伪造 confirmed 来越权。

**RequirementSpec 示例，TB2 的输入片段完整载荷**。例中 `ev_user` 在所属 DesignInput.evidence 中解析，试验台和阈值由版本化策略补全。

```json
{
  "source": {
    "id":"src_dc","label":"直流输入",
    "voltage":{"min":{"value":"9","unit":"V"},"nominal":{"value":"12","unit":"V"},"max":{"value":"16","unit":"V"}},
    "continuousLimit":{"value":"2","unit":"A"},"peakLimit":null,"peakDuration":null
  },
  "loads":[{
    "id":"load_io","label":"外设","voltage":{"value":"5","unit":"V"},"tolerance":"0.03",
    "ripplePp":{"value":"0.05","unit":"V"},"light":{"value":"0.1","unit":"A"},
    "continuous":{"value":"0.8","unit":"A"},"peak":null,"peakDuration":null,"lowNoise":false,
    "step":{"low":{"value":"0.1","unit":"A"},"high":{"value":"0.8","unit":"A"},
      "rise":{"value":"0.00001","unit":"s"},"fall":{"value":"0.00001","unit":"s"},
      "hold":{"value":"0.002","unit":"s"},"maxDeviation":"0.05","recovery":{"value":"0.001","unit":"s"}}
  }],
  "ambient":{"min":{"value":"0","unit":"degC"},"nominal":{"value":"25","unit":"degC"},"max":{"value":"50","unit":"degC"}},
  "currentReserve":"0.2","boards":1,"objectives":["COST","EFFICIENCY","PART_COUNT","MIN_MARGIN"],
  "allowedPackages":[],"constraints":[],
  "traces":[{"path":"","origin":"USER","evidenceId":"ev_user","note":"TB2 测试需求","confirmed":true}],
  "missing":[]
}
```

### 2.1 模型的窄接口

```text
Excerpt = {path:Str, quote:Text, start:Nat, end:Pos}
Suggestion = {id:Id, title:Str, rationale:Text, tree:PowerTree}
PlannerDraft = {excerpts:Excerpt[], missing:Str[], questions:Str[], suggestions:Suggestion[]}
```

模型只接收用户授权的需求文本、允许的拓扑枚举、已确认的命名轨与约束。`start/end` 为原文 Unicode 码点从 0 开始的左闭右开区间，必须精确匹配 quote。path 仅限 RequirementSpec 的用户可编辑字段。服务端解析量纲、合并表单并展示差异。最多三套方案，来自模型的 StageNode 必须 `profileId=null`，轨电压只可引用已确认输入、负载目标或经用户另行确认的中间电压。未确认时只返回问题。模型不得提交设计策略、审批、料号、脚本、外围参数、验证状态或证据。未知字段、无原文依据的数字、指令注入、工具调用均拒绝。模型文本仅作纯文本展示，不能成为执行参数。超时或拒答时保持原修订，回到表单。

## 3. PowerTree 与图规则

```text
BaseNode = {id:Id, label:Str}
SourceNode extends BaseNode = {kind:SOURCE, sourceId:Id}
StageNode extends BaseNode = {kind:BUCK | BOOST | LDO, profileId:Id?}
RailNode extends BaseNode = {kind:RAIL, netName:Str, target:Q}
LoadNode extends BaseNode = {kind:LOAD, loadId:Id}
Node = SourceNode | StageNode | RailNode | LoadNode
PortRef = {nodeId:Id, port:IN | OUT}
Edge = {id:Id, from:PortRef, to:PortRef}
PowerTree = {nodes:Node[+], edges:Edge[+]}
ViewState = {viewRev:Rev, positions:Map<Id,{x:Int,y:Int,pinned:Bool}>, zoom:Dec,
             panX:Int, panY:Int, leftPx:Nat, rightPx:Nat, bottomPx:Nat}
```

**PowerTree 示例，TB2 的单级图**。选中数据包的绑定工作由服务端完成。

```json
{
  "nodes":[
    {"id":"n_in","kind":"SOURCE","label":"直流输入","sourceId":"src_dc"},
    {"id":"n_raw","kind":"RAIL","label":"原始输入","netName":"VIN_RAW","target":{"value":"12","unit":"V"}},
    {"id":"n_buck","kind":"BUCK","label":"主降压","profileId":"ti_tps54202ddcr"},
    {"id":"n_5v","kind":"RAIL","label":"5 V 母线","netName":"V5_MAIN","target":{"value":"5","unit":"V"}},
    {"id":"n_io","kind":"LOAD","label":"外设","loadId":"load_io"}
  ],
  "edges":[
    {"id":"e_1","from":{"nodeId":"n_in","port":"OUT"},"to":{"nodeId":"n_raw","port":"IN"}},
    {"id":"e_2","from":{"nodeId":"n_raw","port":"OUT"},"to":{"nodeId":"n_buck","port":"IN"}},
    {"id":"e_3","from":{"nodeId":"n_buck","port":"OUT"},"to":{"nodeId":"n_5v","port":"IN"}},
    {"id":"e_4","from":{"nodeId":"n_5v","port":"OUT"},"to":{"nodeId":"n_io","port":"IN"}}
  ]
}
```

- 节点、边 ID 集合内唯一。SOURCE 恰好一个，入度 0、出度 1。Stage 入度 1、出度 1。RAIL 入度 1、出度 ≥1。LOAD 入度 1、出度 0。合法连接只有 SOURCE/Stage → RAIL 和 RAIL → Stage/LOAD，每条从 OUT 到 IN。无重复边、自环、环或不可达节点。中间拖拽态只存 UI，不提交半条边。
- 每个 loadId 唯一对应一项需求且所有负载恰好出现一次。所有供电网名用 `^[A-Z][A-Z0-9_]{0,47}$`，全工程唯一，保留 `GND`。相同电压不代表同一网。源轨 target 仅为标称值，求解使用完整输入范围。负载允许范围须覆盖实际轨输出。
- TB5 在 n_5v 分出两条边至 n_ldo 和 n_boost，再分别连接独立轨和负载。画布可折叠源轨或单支路轨，持久化不得省略 RAIL。GND、FB、SW 等电路网只在 CircuitIR 中出现。稳定节点 ID 不因排序、布局、位号或文案而改变。
- 断开/连接先提交完整新图做校验。普通 Buck/Boost 输入跨越目标且不能全程稳压时返回 `TOPOLOGY_RANGE`。未覆盖需求如四开关升降压用 `UNSUPPORTED_TOPOLOGY`。拓扑建议阶段可以解绑芯片，求解前每级必须唯一解析到已审核 Profile。

## 4. 芯片数据包与 Python 计算接口

### 4.1 DeviceProfile

```text
Spec = {key:Str, min:Q?, typ:Q?, max:Q?, condition:Text, evidenceId:Id,
        basis:GUARANTEED | TYPICAL | RECOMMENDED | ABS_MAX | CURVE | MEASURED,
        curve:BlobRef?}
PinDef = {number:Str, name:Str, role:Str, pad:Str, ncAllowed:Bool}
RuleRef = {id:Id, method:Str, version:Str, evidenceId:Id, section:Str, applicability:Text}
DeviceProfile = {id:Id, version:Str, manufacturer:Str, mpn:Str, package:Str,
                 topology:BUCK | BOOST | LDO, mode:Str, output:FIXED | ADJUSTABLE,
                 specs:Spec[+], pins:PinDef[+], rules:RuleRef[+], template:ArtifactRef,
                 modelIds:Id[], evidence:Evidence[+], review:DRAFT | REVIEWED | RETIRED,
                 reviewer:Str?, reviewedAt:Time?}
```

每个 Spec 至少有一个非空数值或有效曲线。保证界限和典型曲线分项保存，条件包括温度、偏置、频率、封装、测试方法和适用范围。曲线附坐标单位、数据来源、插值规则和有效域。禁止擅自外推。相同 key 有多个条件时按适用规则唯一匹配，歧义阻断。引脚编号为字符串，保留字母、前导零及散热焊盘。多焊盘共引脚用多条同号不同 pad 关系，不允许不同语义共用同一引脚。审核状态需审核人、时间及独立基准，原厂文件指纹变化时重新审核。

首批固定档案 ID 为 `ti_tps54202ddcr`、`ti_tlv75533pdbvr`、`ti_tps61040dbvr`。通用键包括 vinOperating、voutOperating、ioutLimit、iq、tjLimit、thetaJA、cinEffective、coutEffective、esrRange。开关级按模式补 fs、tonMin、toffMin、switchLimit、inductance、efficiencyCurve，反馈级补 vref、fbBias、dividerRange，LDO 补 dropout、ignd、fixedVout。每个包须列明必需键、允许缺省理由与适用规则。只按已注册的 `method+version` 调度，禁止 eval、动态导入和模板执行。

**模板契约**。DeviceProfile.template 引用 DeviceTemplate 文档。模板使用抽象角色，单个完整型号只能绑定经过该型号基准验证的模板。模板不引用最终 BOM，避免循环依赖。

```text
TemplateSlot = {role:Str, category:Str, minCount:Nat, maxCount:Pos, refPrefix:Str,
                anchor:{x:Int,y:Int}, repeat:{dx:Int,dy:Int}, rotation:0 | 90 | 180 | 270,
                whenRuleId:Id?, pinRoles:Map<Str,Str>}
TemplateNet = {name:Str, scope:INPUT | OUTPUT | RETURN | LOCAL,
               class:POWER | GROUND | SWITCH | FEEDBACK | CONTROL}
DeviceTemplate = {id:Id, version:Str, supportedMpns:Str[+], gridMil:Pos,
                  slots:TemplateSlot[+], nets:TemplateNet[+], checkRuleIds:Id[+]}
```

每个 role、模板网络名唯一。pinRoles 的键是器件语义脚名，值为模板网络名或明确允许的 NC。与审核 pinmap 按 role 连接到物理脚，找不到或歧义时停止。minCount≤实装数≤maxCount，条件与并联数量只能由审核规则给出。重复实例的锚点按 slot 从 1 开始累加 repeat，单位 mil，原点为模块左上。INPUT/OUTPUT 绑定树上的前后轨，RETURN 为 GND，LOCAL 加模块前缀。模板展开后从 Selection 检查实际料、引脚和 DNP，不能依靠字符串拼接推测连接。

### 4.2 计算输入、结果与复算

```text
CalcRequest = {designId:Id, stageIds:Id[+], profileIds:Id[+], mode:SYNTHESIZE | RECHECK,
               selectionId:Id?, scenarioIds:Id[+], engineVersion:Str}
Corner = {id:Id, scenarioId:Id, stageId:Id, vin:Q, iout:Q, ambient:Q?,
          overrides:Map<Str,Q>}
Budget = {nodeId:Id, cornerId:Id, directLoad:Q, childInputs:Map<Id,Q>,
          totalOutput:Q, inputCurrent:Q?, loss:Q?, efficiency:Ratio?, reserve:Dec?}
Criterion = {metric:Str, op:GE | GT | LE | LT | BETWEEN | EQ, lower:Q?, upper:Q?, required:Bool}
Constraint = {stageId:Id, role:Str, count:Pos, criteria:Criterion[+], allowedPackages:Str[]}
CalcStep = {id:Id, stageId:Id, cornerId:Id, ruleId:Id, inputs:Map<Str,Q>, metric:Str,
            result:Q?, criterion:Criterion?, margin:Dec?, status:Verdict, evidenceIds:Id[+]}
Choice = {stageId:Id, role:Str, theoretical:Q?, nominal:Q?, effective:Q?,
          series:Str?, itemIds:Id[], stepIds:Id[+]}
CalculationResult = {request:CalcRequest, iterations:Nat, converged:Bool, corners:Corner[],
                     budgets:Budget[], constraints:Constraint[], steps:CalcStep[], choices:Choice[],
                     verdict:Verdict, issues:Issue[]}
```

`designId` 引用 DesignInput 文档。应用层先把全部引用解析为只读快照，向纯函数提供请求、DesignInput、档案与测试计划、可选 Selection。求解器不得访问数据库、时钟、网络和 LLM。`stageIds` 已包含依赖闭包，`profileIds` 为对应数据包 ID 集合，由图上 profileId 关联，实际版本用 Document.inputs 锁定。SYNTHESIZE 时 selectionId 为 null，只生成候选与约束。RECHECK 必须绑定冻结的 Selection。`scenarioIds` 唯一对应已版本化测试计划中的场景，静态求解也必须给出明确角点。计算机内部不得从 label 或 UI 文本中取工程值。

**CalcRequest 示例**，stage 为转换级，scenario 是测试计划中的条件集合。

```json
{
  "designId":"design_tb2","stageIds":["n_buck"],"profileIds":["ti_tps54202ddcr"],
  "mode":"SYNTHESIZE","selectionId":null,"scenarioIds":["sc_sweep"],"engineVersion":"1.0.0"
}
```

**CalculationResult 示例**，演示缺少档案时的完整拒绝结果。成功结果用实际求解填充同一结构，不得硬编码样例数字。

```json
{
  "request":{"designId":"design_tb2","stageIds":["n_buck"],"profileIds":["ti_tps54202ddcr"],
    "mode":"SYNTHESIZE","selectionId":null,"scenarioIds":["sc_sweep"],"engineVersion":"1.0.0"},
  "iterations":0,"converged":false,"corners":[],"budgets":[],"constraints":[],"steps":[],"choices":[],
  "verdict":"UNKNOWN",
  "issues":[{
    "id":"issue_profile","code":"PROFILE_MISSING","level":"ERROR","verdict":"UNKNOWN",
    "gate":"V2","blocking":true,"nodeId":"n_buck","edgeId":null,"itemId":null,"instanceId":null,
    "cornerId":null,"path":"/tree/nodes/2/profileId","actual":null,"criterion":null,
    "message":"缺少经过审核的 TPS54202DDCR 档案。","remedy":"导入对应版本的数据包并重新校验。",
    "evidenceIds":[],"repair":null
  }]
}
```

**CalcStep 示例**，仅为 TB1 的原厂手册舍入值回放夹具，见 [TI SLVSD26C 式 8](https://www.ti.com/lit/ds/symlink/tps54202.pdf)。生产中保留引擎未展示舍入的数值，不能复用此回放行代替计算。

```json
{
  "id":"step_lmin","stageId":"n_buck","cornerId":"corner_tb1_high","ruleId":"tps54202_eq8",
  "inputs":{"vinMax":{"value":"28","unit":"V"},"vout":{"value":"5","unit":"V"},
    "fs":{"value":"500000","unit":"Hz"},"iout":{"value":"2","unit":"A"},
    "kind":{"value":"0.3","unit":"1"}},
  "metric":"inductanceMin","result":{"value":"0.0000137","unit":"H"},
  "criterion":null,"margin":null,"status":"NA","evidenceIds":["ev_ti_slvsd26c"]
}
```

1. `Corner.overrides` 的 key 采用 `对象ID.参数键`。Budget 的 directLoad、childInputs、totalOutput、inputCurrent 单位 A，childInputs 以子级节点 ID 为键，loss 用 W。reserve 允许负数，按 PLAN 第 4 节。效率为未知、超出物理域或零输入时不填合法效率，超域另发 Issue。
2. Criterion 的 GE/GT 只填下限，LE/LT 只填上限，BETWEEN 两端闭区间，EQ 只填 lower 且精确相等。比较前同量纲。归一余量为下限检查 `(实际−下限)/abs(下限)`，上限检查 `(上限−实际)/abs(上限)`，区间取较小值。零界、EQ 或无值时 margin=null，以直接比较判定。纯中间量 criterion=null 且 status=NA。`UNKNOWN` 不参与通过计数。
3. `role` 是模板内稳定功能名，如 REG、L_OUT、C_IN、C_OUT、C_BOOT、R_FB_TOP、R_FB_BOTTOM、C_FF、D_RECT。stageId+role 定义约束组。`count` 为单板实装需求，Choice 引用 itemIds 可多对一。每个值需由 stepIds 回溯到 RuleRef 与 Evidence。理论下限、标称值与实际工作点有效值禁止混列。
4. 可行成功至少有角点、预算、步骤及受检选项，所有必查角点覆盖且收敛。最坏值须能定位输入与角点。无候选和搜索未完成是不同结论。禁止根据某一角点 PASS 判整个模块 PASS。

## 5. 物料、快照与 BOM

```text
LcscId = 字符串，匹配 ^C[1-9][0-9]*$
PartKey = {manufacturer:Str, mpn:Str, lcscId:LcscId, package:Str}
PriceBreak = {minQty:Pos, unitPrice:Dec}
Offer = {id:Id, part:PartKey, channel:Str, region:Str, capturedAt:Time, expiresAt:Time,
         inStock:Nat?, moq:Pos?, multiple:Pos?, currency:Str?, tiers:PriceBreak[],
         smt:VERIFIED | UNAVAILABLE | UNKNOWN, evidenceId:Id}
CatalogPart = {id:Id, part:PartKey, category:IC | INDUCTOR | CAPACITOR | RESISTOR | DIODE | OTHER,
               nominal:Q?, tolerance:Ratio?, specs:Spec[+], datasheetId:Id, offers:Offer[]}
CatalogSnapshot = {source:LIVE | IMPORT | FIXTURE, region:Str, capturedAt:Time,
                   products:CatalogPart[+], evidence:Evidence[+]}
Binding = {state:UNMATCHED | AMBIGUOUS | VERIFIED | MISMATCH, libraryUuid:Str?,
           deviceUuid:Str?, symbolUuid:Str?, footprintUuid:Str?, libraryVersion:Str?,
           geometryHash:Hash?, pins:PinDef[], evidenceIds:Id[]}
SelectionItem = {id:Id, stageId:Id, role:Str, slot:Pos, refdes:Str, productId:Id,
                 part:PartKey, fit:FIT | DNP, locked:Bool, binding:Binding}
Selection = {designId:Id, initialCalcId:Id, snapshotId:Id, items:SelectionItem[+]}
Procurement = {lcscId:LcscId, itemIds:Id[+], refdes:Str[+], perBoard:Pos, boards:Pos,
               requiredQty:Pos, orderQty:Pos?, offerId:Id?, unitPrice:Dec?, currency:Str?,
               subtotal:Dec?, stock:IN_STOCK | SHORT | STALE | UNKNOWN | UNAVAILABLE,
               checkedAt:Time?, expiresAt:Time?, smt:VERIFIED | UNAVAILABLE | UNKNOWN}
ResolvedBOM = {selectionId:Id, recheckCalcId:Id, status:DRAFT | LOCKED, electrical:Verdict,
               identity:Verdict, edaMapping:Verdict, offerSnapshotId:Id, procurement:Procurement[], issues:Issue[]}
```

**PartKey 示例**，来自[立创商城商品页](https://item.szlcsc.com/218471.html)。C 编号不等同于库 UUID、网页数字 ID 或库存承诺。

```json
{"manufacturer":"TI","mpn":"TPS54202DDCR","lcscId":"C191884","package":"SOT-23-6"}
```

**Procurement 示例**，仅展示一个主芯片的未知库存行。没有报价时任何金额都不填 0。

```json
{
  "lcscId":"C191884","itemIds":["item_u1"],"refdes":["U1"],"perBoard":1,"boards":1,
  "requiredQty":1,"orderQty":null,"offerId":null,"unitPrice":null,"currency":null,
  "subtotal":null,"stock":"UNKNOWN","checkedAt":null,"expiresAt":null,"smt":"UNKNOWN"
}
```

- 数据流严格无环。冻结需求 → SYNTHESIZE → CatalogSnapshot → Selection → RECHECK → ResolvedBOM → CircuitIR。Selection 必须逐项同快照核对，RECHECK.request.selectionId 必须与 BOM.selectionId 相同。更换真实物料生成新 Selection，禁止更新旧结果数值。原始计算与实物复算都要留存。
- 每个位号一个 SelectionItem，`slot` 从 1 开始，`(stageId,role,slot)` 与 `refdes` 分别唯一，位号规范 `^[A-Z]+[1-9][0-9]*$`。IC 的 nominal 和 tolerance 可为 null，额定参数从 specs 解析。制造商品牌别名仅用已审核字典，禁止截去订货后缀。Binding 为 VERIFIED 时全部 UUID、几何指纹、引脚和证据必填，若库不提供版本则用已冻结资产摘要标识并记录原因。映射核对引脚语义、物理焊盘、封装尺寸、极性、子部件及版本。同号多匹配不自动取首条。
- LOCKED 只冻结工程 BOM，要求所有实装身份、引脚封装及电气必检项通过且 RECHECK 收敛。DNP 在 IR 中保留封装和空装属性，不进入采购或导通计算。模板允许的不装项必须显式建模，禁止通过 DNP 绕开必需连接。未绑定候选只可出现在搜索结果，不得出现在已锁清单。
- `perBoard` 为相同物料的 FIT 位号数，requiredQty=perBoard×boards。已知购买规则时 orderQty 为不小于 max(requiredQty,moq) 的最小包装倍数，按实际 orderQty 匹配不超过它的最高数量阶梯。缺货比较 orderQty。金额按币种分别汇总，原始单价保留精度，先乘再依币种精度 HALF_EVEN。不同币种不直接相加。
- Selection.snapshotId 永远指向复算使用的物料规格快照。ResolvedBOM.offerSnapshotId 初次等于该快照 ID，后续刷新只更新报价快照和 BOM 包装，保留 Selection、实物复算与电气身份摘要。新旧物料按完整 PartKey 比对，任何实际规格、封装或映射变化均退出纯刷新路径，另建候选并按第 10 节失效。旧 IR 可继续引用旧 BOM 的相同电气投影，采购导出只认当前报价。采购判定要求 LIVE、正确渠道地区、数量充足、未过期。当前时间 ≥ expiresAt 一律 STALE。无来源或离线重放未过期缓存标 UNKNOWN，界面另列历史查询事实。库存为零/不足为 SHORT，明确已下架为 UNAVAILABLE。不能用报价、器件库命中或海外库存证明国内可购。贴片状态必须另有服务证据。
- BOM CSV 默认列序 `refdes,stageId,role,fit,manufacturer,mpn,lcscId,package,nominalValue,unit,tolerance,perBoard,boards,requiredQty,orderQty,stock,checkedAt,unitPrice,currency,subtotal,smt,edaMapping`。明细按位号自然序导出，采购量和小计只在同物料首行填，后续行留空，汇总导出每种料一行并合并位号。导出附修订与快照摘要。

## 6. CircuitIR 与嘉立创 EDA DSL

### 6.1 电气真值

```text
Instance = {id:Id, stageId:Id, itemId:Id, refdes:Str, role:Str, fit:FIT | DNP,
            bindingHash:Hash, value:Q?, pinNumbers:Str[]}
Endpoint = {instanceId:Id, pin:Str}
Net = {id:Id, name:Str, scope:GLOBAL | LOCAL, stageId:Id?, railNodeId:Id?,
       class:POWER | GROUND | SWITCH | FEEDBACK | CONTROL, endpoints:Endpoint[+]}
Boundary = {id:Id, nodeId:Id, netId:Id, kind:INPUT | OUTPUT | RETURN}
NoConnect = {endpoint:Endpoint, ruleId:Id, reason:Str}
CircuitIR = {designId:Id, bomId:Id, templates:ArtifactRef[+], instances:Instance[+],
             nets:Net[+], ports:Boundary[+], noConnects:NoConnect[]}
```

- IR 由锁定 BOM 和模板唯一展开。物理元件均引用 SelectionItem，投影出的位号、角色、装配状态、值和绑定指纹必须一致。一个多单元器件计一个物理实例。电源标志、端口、注释、仿真台架不是实装件。输入源和外部负载通过 Boundary 映射到网络，若设计要真实连接器则另外作为实物选料。
- 每个物理引脚恰好落在一个 Net 或一项经审核允许的 NoConnect 中。未接、多网误接、必接脚标 NC、不存在的针号全部阻断。网络禁止空端点。单端网络必须由端口或明确模板规则解释。电气连通检查剔除 DNP 器件内部导通。外部节点和 NC 不得伪接到 GND。
- GLOBAL 只允许显式电源轨与唯一共地，stageId=null。LOCAL 必须有 stageId，名称以稳定模块前缀区分，相同语义 FB、SW 在不同级禁止合并。规范网表按 `(refdes,物理引脚号)` 的集合划分比较，编号/几何顺序可不同。逐网核对显式名称、端口、地与 NC，再单独比较器件身份。不得仅比元件数或不同工具的网名。
- 静态规则至少检查输入输出对地误短、反馈上下臂方向、BOOT 到 SW、EN 默认策略、功率电感和整流方向、极性、无驱动网络、多驱动、模板必需支路、反馈取样点。按拓扑包启用相应检查，不依赖画布几何猜网络。

**Net 示例**，只展示模板中的一条局部网，假设所选被动件引脚编号已核实，不能单独执行。U1 的 FB 对应 TPS54202 的 4 号脚，实际落图前再次核对手册与器件库。

```json
{
  "id":"net_buck_fb","name":"N_BUCK_FB","scope":"LOCAL","stageId":"n_buck",
  "railNodeId":null,"class":"FEEDBACK",
  "endpoints":[{"instanceId":"inst_r2","pin":"2"},{"instanceId":"inst_r3","pin":"1"},
    {"instanceId":"inst_u1","pin":"4"}]
}
```

### 6.2 图形描述与适配器

```text
Point = {x:Int, y:Int}
Placement = {id:Id, instanceId:Id, pageId:Id, anchor:Point, rotation:0 | 90 | 180 | 270,
             mirror:Bool, geometryHash:Hash}
Wire = {id:Id, pageId:Id, netId:Id, points:Point[+]}
Mark = {id:Id, pageId:Id, kind:NET_LABEL | PORT | JUNCTION | NC | TEXT,
        at:Point, netId:Id?, portId:Id?, endpoint:Endpoint?, text:Str?}
Page = {id:Id, name:Str, width:Pos, height:Pos}
EdaDsl = {irId:Id, irHash:Hash, layoutVersion:Str, coordinateUnit:MIL,
          grid:Pos, pages:Page[+], placements:Placement[+], wires:Wire[], marks:Mark[]}
```

DSL 是项目内部声明式 JSON，客户端不直接导入此 JSON。编译器只能输出以上受限图元。不得含脚本、CLI 参数、模板执行语句、自由路径、删除命令或凭据。坐标为整 mil，页内左上原点，x 向右、y 向下、角度顺时针，镜像先按元件本地纵轴反射再旋转。适配器负责根据本机文档和标定目标准确换算客户端坐标。无法无损映射网格和端点时拒绝，严禁四舍五入后强行接线。

**EdaDsl 完整负例**，仅为编译器负例，零摘要、缺失实例和端点不可能通过绑定检查。用于测试错误定位与禁止写入，不能视为真实电源原理图。

```json
{
  "irId":"ir_negative","irHash":"0000000000000000000000000000000000000000000000000000000000000000",
  "layoutVersion":"1.0.0","coordinateUnit":"MIL","grid":10,
  "pages":[{"id":"p_power","name":"电源","width":16540,"height":11690}],
  "placements":[{"id":"p_u1","instanceId":"inst_u1","pageId":"p_power",
    "anchor":{"x":2400,"y":1700},"rotation":0,"mirror":false,
    "geometryHash":"0000000000000000000000000000000000000000000000000000000000000000"}],
  "wires":[{"id":"w_fb","pageId":"p_power","netId":"net_buck_fb",
    "points":[{"x":2600,"y":1800},{"x":2800,"y":1800},{"x":2800,"y":2000}]}],
  "marks":[{"id":"m_fb","pageId":"p_power","kind":"NET_LABEL","at":{"x":2800,"y":2000},
    "netId":"net_buck_fb","portId":null,"endpoint":null,"text":"N_BUCK_FB"}]
}
```

每个 Wire 至少两点，连续线段非零、正交。连接点必须与实际引脚或同网连接点精确重合，跨网相交不得构成结点或重叠段。用实际引脚 side 和几何引出，再核对碰撞、重叠、标签、边界和可读性。NET_LABEL 文本等于网名，PORT 关联 Boundary，JUNCTION 必须同网，NC 必须引用对应 NoConnect，TEXT 不携带电气语义。预先冻结符号几何，放置后再次读取，若与预览不符则停止，禁止沿用旧导线。

**合法的图元子对象示例**。以下 Wire 正例只校验几何层。所属 EdaDsl 必须已有 p_power 页、10 mil 网格和 net_buck_fb，且引脚几何回读确认首尾两点均是同网端点。测试夹具的坐标不能跨工程复用。

```json
{"id":"wire_fb1","pageId":"p_power","netId":"net_buck_fb",
 "points":[{"x":2300,"y":1500},{"x":2300,"y":1600},{"x":2400,"y":1600}]}
```

## 7. 仿真与有限修复

```text
ModelManifest = {id:Id, profileId:Id, exactMpn:Str?, grade:VENDOR | BEHAVIORAL | IDEAL | NONE,
                 model:BlobRef?, sourceId:Id?, license:Str?, simulator:Str,
                 orderedPins:Str[], supports:Str[], limitations:Str[], benchmarkId:Id?,
                 patchHash:Hash?, verified:Bool}
Window = {id:Id, start:Q, end:Q}
Probe = {id:Id, metric:Str, netId:Id?, instanceId:Id?, pin:Str?, direction:Str?,
         windowId:Id, criterion:Criterion}
Scenario = {id:Id, kind:STATIC | STARTUP | STEADY | LOAD_STEP | SWEEP | TOLERANCE,
            stageIds:Id[+], cornerIds:Id[], stimulus:Map<Str,Q>, windows:Window[],
            probes:Probe[], duration:Q?, maxStep:Q?, seed:Nat?}
TestPlan = {id:Id, version:Str, scenarios:Scenario[+], referenceIds:Id[]}
Measurement = {probeId:Id, cornerId:Id, value:Q?, measuredAt:Q?, verdict:Verdict,
               modelIds:Id[], evidenceIds:Id[]}
ScenarioResult = {scenarioId:Id, cornerId:Id, exitCode:Int?, convergence:Verdict,
                  supported:Bool, netlist:BlobRef?, log:BlobRef?, wave:BlobRef?,
                  measurements:Measurement[], verdict:Verdict, issues:Issue[]}
SimulationReport = {irId:Id, testPlanId:Id, modelIds:Id[], simulator:Str,
                    optionsHash:Hash, results:ScenarioResult[], coverage:Map<Str,Verdict>,
                    verdict:Verdict, issues:Issue[]}
Repair = RESELECT_E96 | RESELECT_L | RESELECT_C | SUBSTITUTE_PART | REBUILD_LOCAL_WIRE
Attempt = {round:Pos, repair:Repair, inputHash:Hash, outputHash:Hash?, targetIssueIds:Id[+],
           changedItemIds:Id[], recheckId:Id?, simulationId:Id?, validationId:Id?,
           accepted:Bool, reason:Text}
HealingReport = {baseRevision:Rev, attempts:Attempt[], candidateId:Id?,
                 stop:FIXED | NO_PROGRESS | REPEATED | LIMIT | NEEDS_REVIEW | BLOCKED}
```

- `orderedPins` 按实际 SUBCKT 顺序列出精确的物理引脚/语义映射，不能用图符数组顺序猜。`VENDOR` 需精确型号、来源与基准。适配后的原始和补丁指纹分别保存，实质更改模型行为则降级 BEHAVIORAL。NONE 不能执行。IDEAL 仅验证拓扑/台架。批准的行为模型可判其已基准验证的行为，报告始终附模型等级，不得外推相位裕度、EMI、热、噪声等未覆盖能力。
- 计划可先按符号化场景和空 cornerIds 定义。运行前实例化为带确定角点、窗口、探针和阈值的快照。STATIC 可无波形，动态场景必须有正时长、正步长、窗口及探针，`0 ≤ start < end ≤ duration`，秒为单位。电压明确对地或差分参考，电流明确流向。阈值在运行前冻结。容差随机试验必须固定 seed、分布、样本数及参数相关性，不能代替最坏角点。
- Probe 电压测量需 netId，默认相对 GND。V1 差分测量用两个具名网的原始电压通道，由已注册 metric 规则配对。电流需 instanceId、pin 及 direction（INTO_PIN 或 OUT_OF_PIN）。动态 stimulus 至少含 vin、iInitial，启动补 rampTime，阶跃补 iHigh、rise、fall、hold、stepAt，单位按 Q 检查。扩展键须在具体台架规则中注册。静态工况不得注入 SPICE 指令。
- 每个必需场景×角点生成一条结果，按原始完整波形测量。缺文件、退出异常、错误日志、不收敛、NaN、窗口不足、能力不支持、端口未校验均阻断对应结论并报告 UNKNOWN。实际超限才是电气 FAIL。无数据禁止显示 0。`coverage` 的键为 `stageId/metric`，按同指标全部必需场景的最差结果聚合，不生成模糊综合分数。
- `Attempt.round` 从 1 开始，最多 min(3,policy.maxHealAttempts)。REBUILD_LOCAL_WIRE 只能重编译隔离候选 DSL 并重新校验，不能执行已批准工程写入。自愈不改锁料、架构、门槛、测试项、证据或用户工程。记录失败轮次，遇到已见候选指纹立即停止。可接受候选须按 PLAN 完整回归，`accepted=true` 仅表示通过算法筛选，用户确认后新建修订，原审批失效。

## 8. 护栏报错与验证报告

```text
Gate = INPUT | V1 | V2 | BOM | V3 | SAFETY | V4 | SYSTEM
Issue = {id:Id, code:Str, level:INFO | WARNING | ERROR | CRITICAL, verdict:Verdict,
         gate:Gate, blocking:Bool, nodeId:Id?, edgeId:Id?, itemId:Id?, instanceId:Id?,
         cornerId:Id?, path:Str?, actual:Q?, criterion:Criterion?,
         message:Text, remedy:Text, evidenceIds:Id[], repair:Repair?}
Check = {id:Id, gate:Gate, ruleId:Id, required:Bool, verdict:Verdict, issueIds:Id[],
         evidenceIds:Id[], reason:Text?}
ValidationReport = {irId:Id?, checks:Check[+], issues:Issue[], gates:Map<Gate,Verdict>,
                    canPreview:Bool, canWriteDraft:Bool, canWriteReviewed:Bool,
                    canExportPurchase:Bool, readbackVerified:Bool}
ApiError = {requestId:Id, code:Str, message:Text, retryable:Bool,
            currentRevision:Rev?, issues:Issue[+]}
```

`gate` 区分输入、静态电气、确定性、选料、仿真、写入安全、回读和系统。`path` 指向当前输入对象，其他 ID 用于跨视图定位。每个 Issue 至少有一项可定位字段或项目级路径空串。硬失败必须 blocking=true。repair=null 表示没有可自动执行的修复。提示文字不承载状态语义。API 失败返回统一 ApiError，异步任务失败把同型错误写入 Job。成功运行后发现超限属于“运行完成、设计失败”。

**Issue 示例**，演示缺失证据，不能当成真实故障记录。

```json
{
  "id":"issue_bias","code":"EFFECTIVE_CAP_UNKNOWN","level":"ERROR","verdict":"UNKNOWN",
  "gate":"V2","blocking":true,"nodeId":"n_buck","edgeId":null,"itemId":"item_cout",
  "instanceId":null,"cornerId":"corner_high","path":"/items/1",
  "actual":null,"criterion":null,"message":"输出电容缺少工作偏压下的有效容量依据。",
  "remedy":"补充对应型号与封装的曲线，或更换具备该依据的物料。",
  "evidenceIds":[],"repair":"RESELECT_C"
}
```

### 8.1 首批稳定错误码

| Gate | 错误码 | 必须采取的动作 |
|---|---|---|
| INPUT | SCHEMA_INVALID、UNIT_MISMATCH、REQUIREMENT_MISSING、MODEL_OUTPUT_REJECTED | 拒绝污染修订，定位字段或返回待确认项 |
| V1 | GRAPH_CYCLE、MULTIPLE_DRIVER、UNREACHABLE_LOAD、TOPOLOGY_RANGE、UNSUPPORTED_TOPOLOGY | 阻断该架构，显示节点与相关边 |
| V1 | PIN_UNCONNECTED、PIN_NET_CONFLICT、NET_SHORT、TEMPLATE_MISMATCH、DSL_INVALID | 阻断编译/写入，列出实际和预期端点 |
| V2 | PROFILE_MISSING、RULE_OUT_OF_DOMAIN、BUDGET_NOT_CONVERGED、SEARCH_INCOMPLETE | 数据或搜索不完整为 UNKNOWN，禁止用最后一次中间值放行 |
| V2 | INPUT_OVERLOAD、SWITCH_LIMIT、INDUCTOR_SATURATION、EFFECTIVE_CAP_UNKNOWN、FB_TOLERANCE、DROPOUT、THERMAL_LIMIT | 记录具体角点、数值、判据和支持的修复 |
| BOM | NO_FEASIBLE_PART、PART_ID_MISMATCH、EDA_AMBIGUOUS、FOOTPRINT_MISMATCH、LOCK_CONFLICT | 停止锁料，保留候选拒绝理由 |
| BOM | STOCK_STALE、STOCK_SHORT、STOCK_UNKNOWN、SMT_UNKNOWN | 仅阻断对应采购或贴片声明，不改电气结果 |
| V3 | MODEL_UNAVAILABLE、MODEL_UNSUPPORTED、SIM_TIMEOUT、SIM_DIVERGED、WINDOW_INVALID、METRIC_LIMIT | 前五项 UNKNOWN，真实超限 FAIL |
| SAFETY | PATH_DENIED、TARGET_MISMATCH、OWNERSHIP_DENIED、BACKUP_FAILED、APPROVAL_INVALID、WRITE_UNKNOWN | 停止写入，后者锁定对账，禁止自动复发 |
| V4 | EDA_BUSINESS_FAILED、CONSISTENCY_FAILED、PERSIST_FAILED、NETLIST_DIFF、BOM_DIFF、DRC_BLOCKING、REOPEN_FAILED | 保留实际结果和差异，按恢复协议处理 |
| SYSTEM | REVISION_CONFLICT、IDEMPOTENCY_CONFLICT、CAPABILITY_UNAVAILABLE、STALE_RESULT、ARTIFACT_MISMATCH | 返回可恢复说明，旧结果归档或隔离 |

**聚合** 同一必检集合按 FAIL → UNKNOWN → WARN → PASS 取最高优先级。NA 必须有不适用理由，从分母剔除。空集合、缺失必检、结果过期均视为 UNKNOWN。不得靠删减检查项得到 PASS。非阻断 WARN 可随报告保留，安全失败和未解决的必检 UNKNOWN 不得被普通审批覆盖。按用途计算权限，第 10 节优先于 UI 开关。

## 9. ChangeSet、安全审批与回读

```text
Target = {id:Id, projectUuid:Str?, schematicUuid:Str?, pageUuids:Str[], rootId:Id,
          sessionId:Str?, clientVersion:Str, origin:ASSISTANT | USER, local:Bool, isolated:Bool}
Operation = {id:Id, kind:CREATE_PROJECT | ADD_PAGE | ADD_COMPONENT | ADD_WIRE | ADD_MARK |
             UPDATE_OWNED | SET_OWNED_PROPERTY, logicalId:Id, expectedBefore:Hash?, desiredAfter:Hash}
ChangeSet = {id:Id, target:Target, revision:Rev, mode:DRAFT | REVIEWED, risk:L0 | L1 | L2 | L3 | L4,
             dslId:Id, dslHash:Hash, irHash:Hash, policyHash:Hash, validationId:Id,
             baseFingerprint:Hash?, ownedIds:Str[], operations:Operation[],
             backupId:Id?, createdAt:Time, expiresAt:Time, issues:Issue[]}
Approval = {id:Id, changeSetId:Id, changeSetHash:Hash, actorId:Id, targetId:Id,
            revision:Rev, grantedAt:Time, expiresAt:Time, consumedAt:Time?}
WriteRequest = {changeSetId:Id, changeSetHash:Hash, approvalId:Id, targetId:Id}
ReadbackReport = {changeSetId:Id, targetId:Id, expected:BlobRef, observed:BlobRef?,
                  bindingMap:Map<Id,Str>, identity:Verdict, nets:Verdict, drc:Verdict,
                  persisted:Verdict, reopened:Verdict, unrelatedChanges:Nat?,
                  differences:Issue[], fingerprint:Hash?, verdict:Verdict}
Reconciliation = {changeSetId:Id, stable:Bool, outcome:UNCHANGED | COMPLETE | PARTIAL | UNKNOWN,
                  actualFingerprint:Hash?, reportId:Id?, evidenceIds:Id[+]}
```

- Target.id 由服务端目标注册表签发，rootId 不是路径。已有目标必须有 UUID、基线指纹和验证过的 backupId。新建时 projectUuid、baseFingerprint 和 backupId 可为空，但必须绑定专用根、预留的新目标标识和“不存在”的原子前置条件。新建后先核对并记录客户端实际 UUID。禁止依赖活动窗口、用户输入路径或名称猜测。影子副本必须有独立目标身份。
- 安全步骤为注册目标 → 预检归属与能力 → 保存/核验备份或空基线 → 生成不可变差异 → 用户预览批准 → 加写锁重新验指纹 → 消费审批并写入意图日志 → 受控执行 → 派生一致性与落盘 → 回读 → 重开 → 校验。服务端只允许白名单动作。operations 不带脚本和任意属性值，只从锁定 DSL 取值。没有 DELETE、EXEC、CLEAR 或购买动作。空操作返回 NOOP，不写入，不伪造新回读。
- ChangeSet 和 Approval 有效期默认分别为 15 分钟与 5 分钟，后者不晚于前者。changeSetHash 是整个 ChangeSet 的规范化摘要。批准必须来自交互式用户会话，不能由模型、后台任务或导入 JSON 自我授予。审批绑定用户、变更摘要、目标、修订、策略和备份。每份只可消费一次。内容/对象/版本/会话变化或过期须重新预览。审批记录在发出 CLI 调用前原子写入。
- 任何已提交写入未知时返回 WRITE_UNKNOWN 并加持久化冻结锁。只有确认原任务结束、无迟到写、派生数据和磁盘连续两次读取稳定后才能分类。COMPLETE 补做回读验证，UNCHANGED 终止旧操作并要求新审批，PARTIAL 转人工差异恢复，UNKNOWN 保留锁。不得用固定睡眠、退出码或 HTTP 超时判定写入未发生。若实际和基线/预期均不一致，禁止原位覆盖。
- 绑定映射保存逻辑对象 ID → 实际图元 UUID。重开后原始网表、BOM、DRC、截图和验证报告需同一目标。identity、nets、drc、persisted、reopened 均通过，无阻断差异，unrelatedChanges=0 才允许 readbackVerified=true。草稿通过回读仍保留 DRAFT 标签。

## 10. 状态、权限和失效

```text
Phase = DRAFT | REQUIREMENTS_VALIDATED | ARCHITECTURE_VALIDATED | CALCULATED |
        BOM_RESOLVED | CIRCUIT_COMPILED | REVIEWED | EDA_PREVIEW | EDA_WRITTEN | READBACK_VERIFIED
Health = OK | BLOCKED | STALE | FAILED | WRITE_UNKNOWN
JobState = QUEUED | RUNNING | SUCCEEDED | FAILED | CANCELLED | BLOCKED | WRITE_UNKNOWN
Project = {id:Id, name:Str, revision:Rev, phase:Phase, health:Health,
           designId:Id?, reportId:Id?, latest:Map<Str,ArtifactRef>, updatedAt:Time}
Job = {id:Id, projectId:Id, revision:Rev, action:Action, state:JobState, progress:Nat?,
       step:Str, output:ArtifactRef[], error:ApiError?, createdAt:Time, finishedAt:Time?}
```

phase 表示当前修订已完成的最近阶段，health 表示其可用性，JobState 仅表示一次执行。`progress` 在 0～100，无可靠分母为 null。Job 成功并不等于设计合格。运行中不提前推进 phase。失败保留最近有效阶段、证据和错误，过期回退到仍有效的最远前置阶段。`WRITE_UNKNOWN` 优先于其他状态，跨重启保留且禁止新写。新建工程允许 designId=null。只有后端可推进阶段和设置权限。

| 目标阶段或操作 | 前置与结果 |
|---|---|
| REQUIREMENTS_VALIDATED | 已确认必需条件与来源，缺项清单无阻断项 |
| ARCHITECTURE_VALIDATED | 拓扑、供电范围、负载覆盖和单驱动检查通过 |
| CALCULATED | 受审档案和策略完成理论求解，硬约束无失败，实物专属检查留待复算 |
| BOM_RESOLVED | 锁定选择及 RECHECK 通过，工程身份与映射完成 |
| CIRCUIT_COMPILED | 电气 IR 及图形 DSL 一致，静态 V1 无阻断。此时可作只读预览 |
| REVIEWED | V1、V2、BOM 电气与映射、规定的 V3 必检项无阻断，报告标注模型等级与证据覆盖 |
| EDA_PREVIEW | 由 REVIEWED 进入正式预览，或从 CIRCUIT_COMPILED 进入显式隔离草稿预览。只生成 ChangeSet，不能借此跳过 REVIEWED 进入正式写入 |
| EDA_WRITTEN | 对应模式的预检与本次授权满足，API 和落盘均成功，等待核对 |
| READBACK_VERIFIED | V4 含重开验证完成，只表示 EDA 一致性。报告保留 ChangeSet.mode |
| canPreview | 当前 IR/DSL 通过静态检查，可查看图形。没有 EDA 时仍能查看本地预览 |
| canWriteDraft | V1、V2、电气 BOM/映射通过，V3 仅缺证据且无实测失败，显式 DRAFT、受控隔离目标、策略允许。不得覆盖已有正式版本 |
| canWriteReviewed | 当前有效 REVIEWED 依据完整、无未解决必检问题、安全目标已预检。两种 canWrite 仅代表可申请对应审批，实际写仍要求本次批准 |
| canExportPurchase | 锁定 BOM、工程审查通过、国内 LIVE 库存逐项未过期且够用，起订量和包装明确。买料状态与 V4 独立。普通草稿 CSV 始终可导出但须标识非采购版，不触发订单 |

### 10.1 失效传播

| 变化 | 必须过期 | 允许复用 |
|---|---|---|
| 负载、输入、容差、热条件 | 从变化点反向预算至源，正向遍历实际电压/能力受影响的所有分支，相关求解、选型、IR、V3、V4 与审批 | 依赖指纹完全相同的无关分支 |
| 拓扑、芯片、模板、引脚版本 | 对应依赖闭包、组合 IR、审查、落图及审批，涉及功耗则重算上游 | 已验证且输入未变的其他规则 |
| 元件替换、物理规格变化 | 选择、实物复算、相关预算、BOM、IR、仿真、写入审批 | 未变输入下的理论约束 |
| 仅价格、库存或板数变化 | 采购汇总、排序和可采购标记，板数为工程输入变更，旧批准失效 | 身份和规格未变时的电气内容及历史回读证据 |
| 模型/场景/判据变化 | 相应 V3、审查及正式写入批准，硬约束改变还要重算受影响级 | 未变的 IR 与物料身份 |
| 仅画布位置、缩放或面板宽度 | ViewState | 设计修订与全部工程计算 |
| EDA 专用布局改变或外部编辑 | 重新生成 DSL 或回读基线、预览及审批，电气差异还需重新审查 | 未变的工程事实，禁止自动覆盖外部内容 |

按输入摘要和修订检查异步结果。旧结果入历史并发出 STALE_RESULT，不能提升最新修订。显示历史结果必须带修订与过期标识。采购 TTL 到期仅使采购状态过期，不得把电气检查改成失败。

## 11. HTTP、SSE 与持久化契约

根路径 `/api/v1`，JSON 正文，资源 GET 返回指定类型，产物 GET 返回 Document。路由表中 `P` 代表 `/projects/{projectId}`。所有修改请求都必须携带本地用户会话、CSRF 防护及 `Idempotency-Key`，校验 Host 与 Origin，同源部署，禁止任意跨源。已有项目的修改请求带 `If-Match: "r<revision>"`，视图使用 `"v<viewRev>"`。GET 返回对应 ETag。缺少前置条件用 428，过期用 412。相同会话、路径、幂等键和内容摘要重放返回原结果，先查重再验当前版本。同键不同内容 409。写入记录持久化，禁止超时后生成新键自动重发。令牌和原文不进 URL 或日志。

| 方法与路径 | 输入 | 返回与副作用 |
|---|---|---|
| GET /capabilities | 无 | 200 Capability[]，区分已安装、已连接、已验证 |
| GET /library | 无 | 200 LibraryIndex，提供当前可选档案、策略、测试计划、引擎版本和提供方标识 |
| GET /library/{id} | 注册表受控资源 ID | 200 Document，按 kind 解析受审参考数据及版本，不返回受限模型正文 |
| GET /roots | 无 | 200 RootInfo[]，仅返回本机已批准的测试根与可用模式，不接受路径字符串 |
| POST /consents | {providerId:Id, textHash:Hash} | 201 Consent，交互式用户对本次文本发送授权，明文不入日志 |
| POST /projects | {name:Str} | 201 Project，revision=1、phase=DRAFT |
| GET /projects，GET P | 可选 cursor、limit | 项目列表 PageResult<Project> 或单个 Project |
| GET P/revisions，GET P/revisions/{rev} | 无 | PageResult<Project> 或对应历史 Project 快照 |
| GET P/design | 无 | 200 Document<DesignInput>，没有正式输入时 204 |
| GET P/artifacts | kind、revision、cursor、limit 均可选 | 200 PageResult<ArtifactRef>，仅检索当前项目可读取的产物 |
| GET P/draft，PUT P/draft | 无或 FormDraft | 200 FormDraft，独立草稿版本，无草稿返回 204，不运行求解 |
| PUT P/design | DesignInput | 200 Project，原子新修订，允许结构完整但带 missing 的待确认设计，结构非法拒绝 |
| POST P/revisions/{rev}/restore | {reason:Str} | 201 Project，以历史输入新建修订，重算依赖，不还原外部 EDA |
| GET P/view，PUT P/view | 无或 ViewState | 200 ViewState，独立视图版本 |
| POST P/jobs | JobRequest | 202 Job，Location 为任务地址 |
| GET P/jobs/{jobId} | 无 | 200 Job，断线恢复真值 |
| POST P/jobs/{jobId}/cancel | {reason:Str} | 202 Job，仅在安全中断点取消，已发出的写入只能对账 |
| GET P/events | 可带 Last-Event-ID | 200 text/event-stream |
| GET P/artifacts/{id}，GET P/blobs/{id} | 项目内受控 ID | 200 Document 或校验摘要的二进制流，拒绝跨项目解析 |
| POST P/snapshots | 经确认的 CatalogSnapshot | 201 ArtifactRef，只接受 IMPORT 或测试空间 FIXTURE，服务端验证证据 |
| POST P/targets | {rootId:Id, mode:NEW_ISOLATED 或 OWNED_COPY, name:Str} | 201 Target，根来自本地已批准注册表，仅注册，不打开工程 |
| POST P/approvals | {changeSetId:Id, changeSetHash:Hash, targetId:Id, decision:APPROVE 或 REJECT} | 同意 201 Approval，拒绝 204 并撤销，二者均审计 |
| POST P/writes | WriteRequest | 202 Job，唯一 EDA 写入口，不开放任意 CLI 调用 |

```text
LibraryIndex = {engineVersion:Str, profiles:ArtifactRef[], policies:ArtifactRef[+],
                plans:ArtifactRef[+], providers:Id[], defaultPolicyId:Id, defaultPlanId:Id}
RootInfo = {id:Id, label:Str, displayPath:Str, writable:Bool, modes:Str[]}
Consent = {id:Id, providerId:Id, textHash:Hash, expiresAt:Time, consumedAt:Time?}
DraftField = {path:Str, raw:Text?, unit:Str?}
FormDraft = {draftRev:Rev, baseRevision:Rev, fields:DraftField[], notes:Text?}
Capability = {id:Id, version:Str?, installed:Bool, connected:Bool, verified:Bool,
              actions:Str[], reason:Str?, checkedAt:Time}
PageResult<T> = {items:T[], nextCursor:Str?}
Action = PLAN | VALIDATE | CALCULATE | RESOLVE_BOM | COMPILE | SIMULATE | REVIEW |
         HEAL | PREVIEW | WRITE | RECONCILE | REFRESH_STOCK | EXPORT
JobRequest = {action:Action, revision:Rev, args:ArgsByAction}
Event = {seq:Pos, projectId:Id, revision:Rev, jobId:Id?, type:Str, at:Time,
         state:JobState?, progress:Nat?, step:Str?, artifact:ArtifactRef?, error:ApiError?}
```

```text
PLAN           {text:Text, providerId:Id, consentId:Id}                 → PlannerDraft
VALIDATE       {designId:Id}                                          → ValidationReport
CALCULATE      CalcRequest                                            → CalculationResult
RESOLVE_BOM    {calcId:Id, snapshotId:Id?, live:Bool}                  → Selection + CalculationResult + ResolvedBOM
COMPILE        {bomId:Id}                                             → CircuitIR + EdaDsl + ValidationReport
SIMULATE       {irId:Id, testPlanId:Id}                               → SimulationReport
REVIEW         {irId:Id, simulationId:Id?}                            → ValidationReport
HEAL           {validationId:Id, maxAttempts:Pos}                     → HealingReport + 可选 DesignInput 候选
PREVIEW        {dslId:Id, targetId:Id, mode:DRAFT | REVIEWED}         → ChangeSet + ValidationReport
WRITE          仅由 POST P/writes 创建                                 → ReadbackReport
RECONCILE      {changeSetId:Id}                                       → Reconciliation
REFRESH_STOCK  {bomId:Id, region:Str}                                 → CatalogSnapshot + ResolvedBOM
EXPORT         {artifactId:Id, format:CSV | JSON | REPORT, purpose:DRAFT | PURCHASE} → BlobRef 的文档包装
```

- `GET P/draft` 的版本标签为 `"d<draftRev>"`，PUT 替换时使用该 If-Match 和旧 draftRev，返回递增的 draftRev。首次创建用 If-None-Match: *、draftRev=1，作为项目 If-Match 规则的特例。baseRevision 必须等于当前项目修订。草稿按本机用户与项目隔离，只存原始输入字段，不参与运行，也不覆盖 DesignInput。path 仅限需求可编辑路径，raw=null 表示未填。用户确认后 PUT P/design，旧草稿标为已提交历史。Consent 同样绑定本机用户，textHash 按原文 NFC 后 UTF-8 字节计算，五分钟过期，首次发送原文前消费。禁止 LLM 自行创建批准。根目录和提供方由本地用户配置，GET /roots 不泄露无关目录。
- 只接受表列的 action 对应 args，WRITE 经过普通 jobs 路由一律 403。`live=false` 时 snapshotId 必填，`live=true` 必须具备明确授权。`HEAL` 尝试数不能超过策略。`REVIEW` 无仿真时保留缺失项。`EXPORT` 的 PURCHASE 只接受满足采购条件的 BOM。`PREVIEW` 可只读检查目标和备份，严禁修改 EDA 图元。
- M1 首次启动提供系统默认工程策略和静态校验计划。`GET /library` 只列当前可用版本，数组允许无芯片、无模型提供方。正式设计存档时由服务器重取注册策略、校验确认记录与数据包，拒绝修改安全项。用户可提交的输入证据仅限本项目用户原文，其他引用必须解析到已登记的受信记录。客户端提供的证据 ID、审核人和生产者名称本身不产生信任。前端通过 `Project.latest` 取每类近期产物，键等于 kind。按任务或历史查询更早的结果。
- `POST P/jobs` 不接受外部指定门禁、证据、模型或执行脚本。由服务器选择当前策略、有效输入和权限。前端锁料变更通过 PUT P/design 形成新版本。并列方案用各自 DesignInput 快照求解，不用一个版本混装两种架构的结果。
- 查询 limit 默认 50、上限 200，项目按 updatedAt 降序、id 升序，产物按 createdAt 降序、id 升序稳定分页，cursor 不透明。二进制读取校验归属与指纹，下载文件名仅由服务端生成。错误响应 400 格式、401 未认证、403 权限、404 不存在、409 冲突/非法状态、412 旧修订、422 契约或输入校验、428 缺前置、503 能力不可用。请求体不是合法 JSON 也返回 ApiError。
- SSE 按项目持久化单调 seq，`id` 为十进制 seq，`event` 为 job.started、job.progress、job.finished、artifact.created、project.changed、project.stale、write.unknown 或 reset，`data` 为单行 Event JSON。空闲 15 秒注释心跳，保留最近 1000 事件。断线用 Last-Event-ID 续传，超出保留区先发 reset，客户端 GET 项目和任务重新同步。按 seq 去重、按 revision 隔离。SSE 失败可轮询，不从事件重放任何写操作。
- SQLite 必须对 `(projectId,revision)`、`(projectId,seq)`、幂等键作用域和审批消费建立唯一约束，外键启用。日志只留脱敏错误、阶段、对象标识与指纹。任务 RUNNING 后崩溃，纯读任务标记中断后可重新请求，有可能提交的 EDA 写一律 WRITE_UNKNOWN。幂等标识和写入意图必须在外部调用前持久化。

**JobRequest 示例**，假定所指工程已存在第 3 版且完成前序计算。

```json
{"action":"RESOLVE_BOM","revision":3,"args":{"calcId":"calc_tb2","snapshotId":"snap_verified","live":false}}
```

## 12. 契约回归清单

1. 每种文档至少一个正例和一个反例，所有示例按标注层级解析。DSL 示例应通过形状验证、被语义校验拒绝。输出 schema 与 TypeScript 类型重生后无差异。
2. 测试字符串数值、微符号、极小量、0、负温度、错误量纲、null/缺字段、重复键、越权扩展、同 ID 不同 hash、过期修订和跨项目引用。
3. 测试 TB5 同电压不同网、分支漏计、引脚多焊盘、DNP、多个 C 编号候选、采购倍数、时效、实际绑定漂移和缺失证据。
4. 测试重复提交不多写、SSE 断线不重执行、审批时基线改变、迟到成功、部分写入、恢复后回读。回归既覆盖 UI 隐藏操作，也直接请求 API 验证服务端拒绝。
5. 每次 schema 变更必须提供迁移前后的同一示例工程与兼容性报告。仅界面布局变化不允许触碰工程求解与审批状态。
