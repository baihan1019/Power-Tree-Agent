# 怎样让 AI 参与电源树设计

## 从一个工程问题开始

一块控制板有三路负载。5 V 母线后面已有 3.3 V LDO，能否从这条 3.3 V 轨再升到 12 V？如果只看三路输出电流，很容易漏掉升压级从上一级吸取的电流。Power-Tree Agent 用同一组需求比较两种接法，把模型的架构建议交给 Python 检查。

## 人、模型和程序各做什么

| 步骤 | 操作与边界 | 可检查的记录 |
|---|---|---|
| 1. 描述需求 | 人给出输入范围和负载。当前实验台支持下文的固定三轨句式，其他需求先用表单 | [需求原文和字段](docs/milestones/M6/requirements.json) |
| 2. 提出架构 | 可选本机 Qwen3 8B。模型只能返回五个字段和允许的架构名，不能写工程、调用工具或指定元件参数 | [实际提示词与结构约束](packages/adapters/local_planner.py) |
| 3. 核对原文 | 程序对照原文重新解析，拒绝改单位、改数字和多余字段。用户确认填入，可锁定架构或自动比较 | [现场解析记录](docs/milestones/M6/local-llm.json) |
| 4. 复算 | Python 反推支路输入电流，复核母线、电感、热预算和器件库映射。自动比较会检查两个预设架构，即使模型只建议其中之一 | [两组计算及选料证据](docs/milestones/M6/budget.json) |
| 5. 检查与交付 | 查看风险、网络和候选 C 编号，导出 JSON 与 SVG。数值不合格或缺少证据时，不能据此投产 | [目标验收表](ACCEPTANCE.md) |

## 一次真实运行

在「多轨实验台」使用以下需求，选择「本机模型解析」，复核后点击「确认填入」，保留「自动比较」，再点击「计算多轨预算」。

> 输入 9-16V，5V 800mA，3.3V 120mA，12V 20mA

实测的模型返回建议为 parallel。程序独立计算两个方案，表单和模型摘录两条路径的预算摘要相同。以下均为工程估算，使用 50 °C 环境、DBV 热阻、固定效率及地电流假设。

| 方案 | 5 V 母线负载 | LDO 结温余量 | 工程判断 |
|---|---:|---:|---|
| [5 V 分别供给 LDO 和 Boost](docs/milestones/M6/parallel.svg) | 0.982 A | +23.65 °C | 优先复核，未放行 |
| [LDO 输出再接 Boost](docs/milestones/M6/cascade.svg) | 1.016 A | −17.26 °C | 触发 THERMAL |

并联方案保留了热余量。级联方案要求 LDO 额外提供 Boost 的输入电流。工程师可以从预算文件追到输入电流、器件假设和判定结果，无需相信模型给出的理由。

## 嘉立创 EDA 到了哪一步

当前已通过嘉立创 EDA 专业版 CLI 的专用会话只读查询器件、符号和封装，保存[库映射](examples/eda-m6.json)和[符号几何](examples/symbols-m35.json)。离线计算读取冻结快照，不会每次调用 CLI。库记录不是实时库存。

## TB2

独立原生落图命令默认生成 TPS54202DDCR 单级 Buck 候选，动态与三轨参数见下文。Windows 下完成 README 环境安装，在 PATH 提供嘉立创专业版 lceda-pro，实测桥接版本 4.1.126.e878aa07、HALF_OFFLINE、本机默认 Documents/LCEDA-Pro/projects 目录，需可访问器件库。仅在同意创建新工程时从仓库根目录运行

```powershell
.venv\Scripts\python -m packages.adapters.lceda.draft
```

每次使用新名称和独立无界面会话。校验空白页并备份，按 C 编号查库，放置后比对实际引脚坐标。各支路显式写入网名，保存后关闭并从 .eprj3 重开。逐位号比对型号、C 编号、供应商封装字段和网络，检查 EN 标记及 DRC。仅通过草稿门禁后生成 outputs/PowerTree-TB2-*.zip。完整解压并在专业版打开目录内同名 .eprj3，查看 Schematic1 / P1。不能单独搬走入口文件。

work/同名目录保留空白备份、几何、回读、预览和审计。失败时保留现场，不重试写入、不覆盖旧图。实测 11 个器件、7 网、25 个连接引脚。C3、R2、R3 使用库内动态值，显式补齐 SCH_PAGE 画布。重开 DRC 与格式检查均为零警告。单页检查的 REF_UNVERIFIABLE 属信息提示，另行对照 .ecfg 核实父文档 UUID。仍禁止投板。未实现任意电源树、PCB 布线、旧工程重放和真实故障恢复。

## 怎么处理错误

- 用户输入 800MA 时，程序拒绝将其解释成 800mA。见[量纲与边界测试](tests/test_input_guard.py)。
- 模型更改负载数值或尝试返回工具调用时，程序拒绝结果，表单仍可用。见[模型边界测试](tests/test_local_planner.py)。
- 独立单路 TB2 平均模型的阶跃偏差仍超限，恢复参考料后仍然拒绝通过。它没有验证上述三轨方案。见[回归记录](docs/milestones/M5/healing.json)。

开发过程按实际时间记录在[提交历史](https://github.com/baihan1019/Power-Tree-Agent/commits/main/)和[开发日志](CHANGELOG.md)。最早的本地研发阶段只有一次集中归档。

## 单级 Buck 动态参数

在仓库根目录执行以下命令，创建新的本地原理图草稿。

```powershell
.venv\Scripts\python -m packages.adapters.lceda.draft --min-v 10 --max-v 15 --load-ma 1000 --cin-uf 35
```

当前原生模板输出固定 5 V，输入上下限需在 9–16 V，负载为正且最多 1100 mA。Python 对实际输入及负载调用 resize 复算和重新选料，不能收敛到支持的器件组时中止，上限内仍可能被拒绝。默认 9–16 V、800 mA。cin-uf 为输入端最小标称总容量，默认 22，最大 44。按实际库容值向上取整，上例增加 C12，并联两颗 22 µF，实测回读 12 件、27 个连接引脚。未校正新增电容直流偏压及浪涌，不能当作有效容量保证。work 下同名目录的 plan.json 保留请求、基础计算、实际图纸和器件清单，audit.json 记录重开审计。

## 三轨自动落图

在仓库根目录运行

```powershell
.venv\Scripts\python -m packages.adapters.lceda.draft --min-v 9 --max-v 16 --load-ma 800 --ldo-ma 120 --boost-ma 20 --topology auto
```

三路电流依次为直接 5 V、3.3 V、12 V 的负载，单位 mA。后两项须成对传入，三轨模板暂用 22 µF 输入。auto 从 M6 规划器的并联和级联方案中选择，parallel 指 Boost 接 5 V，cascade 指 Boost 接 3.3 V。强制接法也须通过电流、热预算和参考物料组检查。级联可用较小负载做测试，例如 --ldo-ma 30 --boost-ma 10 --topology cascade。

原理图 VOUT、V33、V12 分别为三条输出母线。分开的同名导线通过网名连接。实测 auto 示例选择 parallel，重开后逐位号校验 22 个器件、11 个网络、52 个连接引脚和 U1.5、U2.4 两处未连接标记。文件夹名以 PowerTree-Rails- 开头。原始计算和备选方案在 work 下的 plan.json 中。仅输出独立参考草稿，保留 UNKNOWN 与 canWrite=false 的生产限制。没有验证 PCB、环路、实板温升或动态负载。

级联实测已通过。30 mA 的 3.3 V 负载与 10 mA 的 12 V 负载下，重开比对 U3.4、U3.5、L2.1、C9.1 均为 V33。并联示例中这四脚均为 VOUT。新建时若会话暂时为空，等待原项目就绪。若发现另一工程则拒绝继续。CLI 异常退出后必须检查现场，不自动重放写入。

## 自定义电压与浏览器导出

启动工作台，打开多轨实验台，计算多轨预算并选择候选后点击「生成 .eprj3 工程」。服务器按当前修订重新计算，只允许独立草稿。单路请展开「单级 Buck · 自定义电压」，填写电压与电流，计算选料后再导出。命令行等效示例为 python -m packages.adapters.lceda.draft --output-v 3.3 --load-ma 600。

自定义路径支持 9–16 V 输入、1.2–6 V 目标和 200–1100 mA，最多四位小数。固定 TPS54202、47 µH、44 µF 标称输出、100 kΩ + 3.4 kΩ 上臂。用嘉立创库查询的 106 个 0603WAF 1% E96 选项筛 R2，计入参考和电阻容差，静态包络超过 ±5% 或电流、容量及导通时间初筛失败时拒绝。r0603.json 每行为欧姆值、C 编号、型号和库显示值。实测 3.3 V / 600 mA 对应 C22959，重开零 DRC 警告。没有实时库存、实测有效容量或生产放行承诺。

## 单路平均模型自动修正

将 ngspice_con 或 ngspice 加入 PATH。在「单级 Buck · 自定义电压」使用 9–16 V、3.3 V、600 mA，点击「计算并选料」和「自动仿真与修正」。可下载逐轮记录，点击「复算并导出修正稿」会重跑搜索并校验输入与结果摘要，再生成新工程。仿真前直接导出的仅为初始草稿。

模型负载由 100 mA 在 10 µs 内升至请求值再回落。对输入上下限和中点去重，逐项评估 C4、C6 各 39、100、470、1000 pF。每个输入点须满足稳态 ±3%、阶跃峰值偏差不超过 5%、回到 ±3% 且保持的时间不超过 1 ms、启动过冲不超过 5%。采用首组全通过的料号。全部失败时阻止修正稿导出。用 1.8 V / 800 mA 可复现阻断。检查命令为 python -m pytest tests/test_voltage_heal.py -q。缺少模拟器时真实仿真测试会跳过。

[实测软件仿真报告](docs/milestones/M5/buck-study.json)来自教育用平均模型，采用标称器件值，没有芯片内部控制器、容差瞬态、寄生参数、PCB 或实测数据。通过仅表示此模型达到筛选目标。三轨导出仍采用预算和网表验收，不能用单级仿真结论替代。

## 厂商开关模型

本地创建 work/ti，将 TI 官方归档 [SLIM251A](https://www.ti.com/lit/zip/slim251a) 与 [SBVM831](https://www.ti.com/lit/zip/sbvm831) 分别原样保存为 slim251a.zip 和 sbvm831.zip。使用 ngspice 45.2 和 python -m packages.simulation.chips。工具只读取哈希固定的 LIB，在临时副本去掉重复 PARAMS 标记并隔离 LDO 子电路名称。仓库不分发模型。5 V 源在 100 µs 内上升，30 Ω 和 600 Ω 分别加载 LDO 和升压级，检查 SW 高低、两个上升沿间隔和输出。实测见 docs/milestones/M5/ti-bench.json。TPS54202 的 SLVMBJ5C 实际库标有 ENCRYPTED_LIB，ngspice 无法加载。没有用其他型号冒充。
