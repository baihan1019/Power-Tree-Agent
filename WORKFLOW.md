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

## 三轨联合瞬态

安装上述两个 TI 模型后执行 python -m packages.simulation.joint。5 V 级是独立设计的 500 kHz PWM 行为模型，含电感电流反馈、积分项和软化开关边沿。接入同一网表的两个 TI 模型分别驱动 3.3 V 和 12 V。L1 和 L2 串联电阻假设为 80 mΩ 和 120 mΩ，二极管为通用模型。预置输出电压与电感初始工作点，仅分析运行中负载变化，不评估冷启动。并联时 Boost 由 5 V 供电，级联由 LDO 供电。

三路同步在 300–310 µs 从 20% 升至请求负载，在 600–610 µs 回落。检查 200–899 µs 全窗 ±5%、899 µs 时 ±3%、双开关活动和电感峰值上限。只检查分立输入工况、标称无源件，未验证峰值应力、器差、开关振铃、效率、限流保护与硬件稳定性。不开启生产权限。

## 多级修正

在工作台进入多轨实验台，计算多轨预算后选择候选，点击「三轨联合仿真与修正」。保持本机服务运行数分钟。优先复算 188 µF 的 wide 组合，若未通过，再按 (C4/C6 各 pF，C8 µF) 顺序尝试 (39,1)、(1000,1)、(1500,4.7)、(2200,4.7)、(3300,4.7) 阻尼组和 (3300,4.7) 扩容阻尼组。输入下限、中点、上限全部通过且 5 V 距 4.75 和 5.25 V 两界均至少 40 mV 才进入容差复核。使用首个通过全部适用检查的组，不能据此推断某一个元件单独改善了响应。首次求解不收敛时采用 30 ns 最大步长重算，仍失败即中止。报告 stepNs 记录采用的时间步参数，求解器可采用更细内部步长。选择后可下载记录并点击「导出联合仿真稿」。服务端只认可当前进程中已完成、与原修订和接法匹配的最近 32 个成功凭据。关闭服务或变更输入后需重算。未运行仿真时的普通导出仍为基准稿。物料表和原始计算显示原始候选，修正结果以联合报告与导出工程的器件为准。

历史[默认并联实例](docs/milestones/M5/joint-study.json)通过第三组。16 V 条件使用较细时间步，母线最低 4.767467 V，距离筛选下限仅 17.467 mV。C4 和 C6 更换为 C880279，C8 使用 C19666。导出后[回读验收](docs/milestones/M5/joint-audit.json)涵盖 22 件与 52 个连接引脚。本轮只调节 Buck 前馈和 LDO 输出容量，未优化升压功率器件。不得直接用于生产。

## TPS54202 官方模型

将 https://www.ti.com/lit/zip/slvmbj5c 原包放在 work/ti/slvmbj5c.zip，执行 python -m packages.simulation.official。核验 SHA256 和端口顺序后生成独立 PSpice 台架。保留原始库字节，拒绝覆盖已有输出。解压后在 PSpice 环境加载 startup.cir。加载成功不能视为官方模型已通过，ngspice 联合分析始终使用替代模型。

### 三轨冷启动
python -m packages.simulation.startup 复算 docs/milestones/M5/cold2200.json 的 metrics。默认并联树，12 V 在 100 µs 内上升，去掉预充初值，Buck 行为模型按 5 ms 软启动，C4/C6 各 2200 pF，C8 4.7 µF。三轨为额定功率点等效电阻。rise 为首次达到目标 90% 的秒数，min 为 6–6.99 ms 最低值，max 覆盖全程。初始偏差上限 50 mV，过冲及后段欠压限 5%，终值限 3%。不代表恒流、短路或真实芯片启动保证。

历史[默认并联结果](docs/milestones/M5/reserve-study.json)选中第四组 reserve。C4/C6 各 C2991172，C8 为 C19666。最小双侧余量 50.323 mV，只适用于标称负载阶跃仿真。EDA 重开核对 22 件、52 引脚、11 网络，格式检查 0 错误、0 警告、1 条 REF_UNVERIFIABLE 信息。

### 历史基线的寄生与容差独立审查
执行 python -m packages.simulation.robust，使用相同 TI 模型和 ngspice 环境，复现[六点记录](docs/milestones/M5/stress.json)。仅适用默认并联 reserve 组，9 V 和 16 V 各三次，采用热启动同步负载阶跃。side=0 仅加寄生，±1 叠加以下同方向偏差。未遍历独立组合、温度或直流偏压。

- 三组输出电容各串 10 mΩ、1 nH，L1/L2 直流电阻分别改为 120/180 mΩ。
- L1、L2、Cout、C8、C10 取 ±20%，C4/C6 合计取 ±5%，Buck 上臂 ±0.05%，下臂反向，Boost R5 反向 ±1%。Buck 参考电压按 profile 中 0.581/0.596/0.611 V。寄生和偏差为假设，未用实板拟合。
- 6 个工况均触发 12 V 范围错误。仅加寄生的 9 V 点，瞬时最高 18.06509 V，末值 11.96627 V。开关、二极管与封装模型简化，尖峰对边沿、步长和寄生敏感，不能当作实测。两处负偏差还触发 5 V 欠压及升压电感峰值超限。16 V 负偏差最低 4.695629 V，峰值 0.4530463 A。
- 此报告判定失败。新版工作台禁止仅凭标称结果导出修正稿。后续需核查二极管结电容、实物回路参数及探测带宽。

### 容差驱动的自动修正

工作台沿用「三轨联合仿真与修正」。后端按当前输入、负载和候选拓扑生成网表。每组记录的 passed 仅表示标称阶跃检查，marginMV 为三个标称工况中的最小双侧距离。只有 selected 代表整个流程选中。导出要求使用与输入修订、拓扑绑定的有效凭据。未通过的报告仍可下载，普通基准稿导出不携带仿真结论。

1. 标称初筛合格后必须运行输入两端各三组关联偏差。等输入只做一端。检查 200–899 µs 波形，5 V、3.3 V 和 12 V 全部要求 ±5%，899 µs 末值要求 ±3%，同时检查开关活动、L1 < 2.5 A 和 L2 ≤ 450 mA。未收敛、结果缺失或时间超限不能作为通过。
2. damped 组用 C190576 替换 C4/C6，C19666 替换 C8，R3 为 C23016，L2 为 C167883。SW2 经 R6 C23345 与 C12 C1636 串联接地，按 22 Ω ±1%、1 nF ±5%、1 nH 假设。以 310–600 µs 的支路 RMS 电流和 22.22 Ω 估计发热，50 mW 为内部筛选限。未验证开关管脉冲应力及电阻瞬时功率。22 µH 在 ±20% 下复算导通时间、PFM 频率和负载，DCR 标称和应力假设分别为 240 和 360 mΩ。R3 偏差 ±1%，静态复核另按 200 ppm/K 预留温漂，0–50 °C 静态包络要求 4.85–5.15 V。
3. 对各阻尼组，取六组中 5 V 双侧距离最小的一组，依次收紧 RELTOL 至 0.003 和 0.0025，后者最大步长 25 ns。仅数值不收敛时允许调整迭代限制与最小电导重试，settings 记录采用值。电气超限即拒绝该组，不按求解器结果择优。24 件方案在 16 V 负偏差复核中降至 4.749885 V，触发下一轮。
4. buffered 组增加 C13、C14，各为 C53084530，5 V 输出电容组从 44 µF 增至 88 µF。ESR 10 mΩ、ESL 1 nH 针对整个电容组，按同一偏差缩放。再次执行标称、寄生和精度复核。各阻尼组通过后还要执行一次额定电阻负载冷启动，输入取区间内最接近 12 V 的点。
5. 仅适用仿真草稿。网表模型不覆盖直流偏压退容、实际布线寄生、温升、独立偏差全组合及全部开机工况。TPS54202 仍使用 PWM 替代模型，扩大输出电容需另查环路稳定性和浪涌。历史设置在 RELTOL 0.001 曾出现不收敛或超时。新的复核规则见下文。

### PSpice 原生比较台架
在项目根目录执行 python -m packages.simulation.pspice。需预先放置官方原包 work/ti/slvmbj5c.zip，并由本机授权的 Cadence 安装提供 PSpice for TI 或 PATH 中的 psp_cmd.exe。只在临时目录运行固定的 12 V、800 mA 电阻负载单路台架，188 µF、103.74 kΩ / 14 kΩ、6.6 nF，冷启动 8 ms。使用 pspice.exe /r /e 或 psp_cmd.exe -r 和 .PRINT TRAN，检查时间连续性、启动、6 ms 后最低电压、开关活动和电感峰值。缺少运行时报告 NOT_RUN，退出失败、输出格式不符或缺样均不放行。官方模型不参与三轨 PWM 数值判定。本机仅验证了模型校验、缺失运行时分支和合成输出解析，尚未用真实 Cadence 输出确认兼容性。
命令来源见 [Cadence 社区](https://community.cadence.com/cadence_technology_forums/pcb-design/f/pspice/59392/monte-carlo-simulation-automatically-modifies-component-tolerances)，[本机探测记录](docs/milestones/M5/pspice-status.json)。

### 5 V 极限余量与收敛判定

默认优先验证 wide。保留阻尼网络，C2/C5/C13/C14 使用同一 1210 物料 C2932477，CL32A476KOJNNNE，47 µF、16 V、±10%。四颗并联标称 188 µF。工程应力仍按 ±20% 对整组施加偏差，最低算到 150.4 µF。模型假设的组级 ESR 和 ESL 不变。此假设不保证覆盖实际偏压退容。前馈、升压电感、阻尼等参数与 buffered 相同。

- 40 mV 标称余量门槛不变。各候选在全部已执行的寄生和精度工况下，距 4.75 V 和 5.25 V 两侧最小距离均须至少 10 mV。该门槛为项目内部筛选策略。冷启动仍执行单独的原电压和电流门槛。
- 三个阻尼组合额外复算。先执行 RELTOL 0.003、0.0025，失败仅在数值异常时调整设置。随后在 RELTOL 0.001 下复算 25 ns 和 12.5 ns 两个最大步长，记录 reviews。两次 V5 最低值和最高值的最大绝对差不超过 2 mV。该差值度量两次求解的一致性，不代表物理误差上限。
- 高精度两次复算共享 240 秒预算，每次子进程上限 90 秒。迭代上限 ITL4=120。仅超时或不收敛时依次尝试数值并联电容 CSHUNT 10 fF、0、50 fF。实际设置与失败记录在 settings 和 retries。两次成功设置可能不同，报告中的差异会同时包含步长和数值电容的影响。电气超限不重试。冷启动 7 ms 长网表单独限时 360 秒，其他常规网表单次限时 180 秒。
- 命令行单独复核新组可用 `python -c "from packages.simulation.robust import DEFAULT,check; print(check(DEFAULT, 'parallel', 'wide'))"`。工作台入口还会先执行标称筛选，并在复核后执行冷启动、签发导出凭据。

### 188 µF 复核更新

以下规则取代旧版 wide 组固定 ±20% 容量假设。实际器件仍为 4 × CL32A476KOJNNNE，C2932477。原理图与历史报告不因此获得生产放行。

**偏压**　[三星 CL32A476KOJNNN#](https://product.samsungsem.com/mlcc/CL32A476KOJNNN.do) 的 DCBias / DeltaC 曲线在 25 °C、120 Hz、0.5 Vrms 下给出典型变化率。bias.py 存储部分点，以十进制分段线性插值，超出采样区间拒绝外推。整组有效容量为 188 µF 乘以曲线保留比例，再乘以 1 加公差。负偏差把 5.25 V 处保留率与 −10% 组合，正偏差把 4.75 V 与 +10% 组合。两者为敏感度场景，不代表同时出现的实测工作点。未覆盖老化、温度、交流幅度和独立偏差组合。见[带偏压的瞬态记录](docs/milestones/M5/bias-study.json)。报告中的 passed 仍是仿真电压和电流窗口的判定，10 mV 选组门槛另判。

**环路**　python -m packages.simulation.loop。按 joint.py 的 Bcontrol、Bi 和 1.5 Ω 电流反馈线性化，平均化连续导通模型采用半周期和一周期两种延迟。在 0.1 Hz 到 250 kHz 对数扫频，用相邻频点插值求交越点。恒流负载增量导纳为零，并联 Boost 用 80% 效率恒功率近似。输出电容组串联 10 mΩ 和 1 nH，L1 直流电阻按 120 mΩ。项目初筛要求单一单位增益交越、交越不高于 50 kHz、相位裕量至少 45°、增益裕量至少 6 dB。未找到相位交越也不会自动通过。此处未拟合 TI 内部补偿，不能据此判定真实芯片一定振荡。见[六组扫频](docs/milestones/M5/loop.json)。

**输入浪涌**　python -m packages.simulation.inrush。输入 C1 为 22 µF，按 +20% 取 26.4 µF，串联 50 mΩ，控制器在斜坡结束后才开始软启动。峰值按 C × ΔV / T × (1 − exp(−T / RC)) 计算并同 ngspice 输入支路比对。内部瞬时预算为 2 A。250 µs 是对照假设，硬件未增加限流器件。输出侧按偏压曲线积分估计 0–5 V 充电量，以 [TI 数据手册](https://www.ti.com/lit/ds/symlink/tps54202.pdf) 的典型 5 ms 软启动计算均值，不能用均值替代峰值。独立三轨启动用 211 µF 固定上界场景，覆盖采样曲线最大正偏差和 +10% 公差。输入电流由输入 RC 电流与理想 PWM 功率折算叠加，未计器件损耗。电容支路电流按 @cout[i] 提取，并用电荷守恒复核。见[输入端仿真](docs/milestones/M5/inrush.json)。

**原生 PSpice**　python -m packages.simulation.native_cases 在本机生成仅供本地使用的四工况包，拒绝覆盖。解压后在授权 Cadence 环境分别运行 nominal、typical、low、charge 四个 .cir，分别保留同名 .out。执行 python -m packages.simulation.native_cases --read 目录路径 可读取，拒绝模型或网表不符，标记外部结果来源未认证。探测 PATH、CDSROOT 和常见 Cadence 安装目录。原始 TI 模型不提交到仓库。用本地原版库做单路比较，不等同于三轨联合仿真。

### 自动补偿与限流联合复核

在仓库根目录用项目虚拟环境执行。默认并联负载为 5 V 800 mA、3.3 V 120 mA、12 V 20 mA。所有命令均为研究台架，独立于现有工作台落图许可，不会覆盖工程。

- `python -m packages.simulation.banks` 读取两组离线曲线点。新增[三星 100 µF](https://product.samsungsem.com/mlcc/CL32A107MPVNNN.do) 的 120 Hz、0.5 Vrms 典型数据。每款枚举 1–6 颗，最大化低容角与耐压，最小化颗数和充电上界。默认低容下限 95 µF、充电上限 320 µF 是筛选预算。100 µF 三颗的充电上界超预算，未进入默认补偿搜索。
- `python -m packages.simulation.compensate --validate` 需要 ngspice 及前述两份 TI 支路模型。固定 100 kΩ + 4.02 kΩ 上臂，14 kΩ 下臂，在非支配电容组上分别测试 5 种双并联前馈电容。相位裕量另留 5°，按前馈容量降序、颗数升序、最低交越频率降序选取。仅对首选执行阶跃验证，不宣称全局最优。参见[四角记录](docs/milestones/M5/compensation.json)与[限步复核](docs/milestones/M5/compensation-strict.json)。电容组统一采用 10 mΩ、1 nH 等效寄生假设，待布局提取。
- `python -m packages.simulation.efuse 12` 可换 9 或 16。依据 [TPS2595 数据手册](https://www.ti.com/lit/ds/symlink/tps2595.pdf) 的无钳位 TPS259570 引脚与限流表建立[连接与过载记录](docs/milestones/M5/input-limit.json)。3900 pF 设置典型斜率，1780 Ω 设置限流，EN 分压为 100 kΩ 与 22 kΩ。仿真用 100 µs 输入斜坡、335 µs 延时假设、53 mΩ 通路、26.4 µF 输入电容及 315.222 µF 输出充电包络。过载单测另用电容 −5%、斜率增快 20% 情景。联合启动取 1.09 A 瞬时限幅，外部时序器在 2 ms 使能 Buck，9 ms 完成仿真，8–8.99 ms 核对下限。硬件须另核时序器、慢启动角、故障延迟、热关断、输入尖峰及功耗。100 nF 前置旁路在限流器之前。仿真未覆盖理想阶跃热插拔。
- `python -m packages.simulation.step_bench` 尝试本机 Cadence。加 `--export` 在 outputs 新建 TPS54202-step.zip，加 `--read 目录` 读取授权环境生成的 startup.out。单路 12 V 输入，31.25 Ω 基载上叠加 640 mA 阶跃，6.2 ms 加载、7 ms 卸载，边沿各 10 µs。回读验证原始库哈希、网表、时间覆盖和电压电流窗口，外部文件不授予落图许可。
- `python -m packages.simulation.qualification` 顺序重跑上述联合审查。只核对提交记录可用 `python -m pytest -q tests/test_sim_qualification.py`。官方模型未运行时 NATIVE_STEP 会阻断总验收。所有路径保持 productionReady 为 false。

### 板载自动延时与级联三轨

多轨实验台可直接「计算多轨预算」使用并联方案。级联请先点「填入级联示例」，确认 5 V 800 mA、3.3 V 60 mA、12 V 15 mA 后计算。原并联负载直接切为级联会超出 LDO 热预算，系统不会静默降低需求。点击「限流与补偿选料」查看 RC 时间范围、网络与动态 BOM，再点「生成限流稿 .eprj3 + BOM」。完整解压 ZIP 打开同名工程。级联的 U3、L2 与 C9 由 3.3 V 供电。此次变更限于限流审查稿。

J1 为两针端子，1 为 RAW，2 为 GND。受保护的 VIN 经 R11 100 kΩ、R12 22 kΩ 分压，C21 330 nF 对地，直接驱动 U1.5。无需外部 EN。估算依据 [TPS54202 数据手册](https://www.ti.com/lit/ds/symlink/tps54202.pdf) 和标称 TPS259570 斜坡。1.10 V 提前触发、0–1.4 µA 上拉、最低 60% 电容保留率是灵敏度假设。仅覆盖零状态冷启动，未验证快速重启、残压、异常慢输入、温漂与实板行为。自动延迟不是固定 2 ms。

运行 python -m packages.simulation.enable 复查 9 个冷启动时序点。前端构建后用 python -m scripts.protected_browser --cascade --create 新建本地级联工程，省略 --cascade 切换并联，省略 --create 只核对预览与 BOM。

### 旧版限流稿（外部 EN，仅供历史记录对照）

在多轨实验台点击「计算多轨预算」，选「5 V 并联供电」再点「限流与补偿选料」。当前预览与 BOM 取自同一冻结方案，可下载 CSV 或点击「生成限流稿 .eprj3 + BOM」。完整解压后打开同名目录下的工程。切换候选或重新计算将清除该预览。仅限 9–16 V 范围内通过静态预算与小信号筛选的并联方案。工作台每次选料不自动重跑长时间仿真，不签发量产许可。

默认参数选择 6 颗 C2932477、两颗 C190576 前馈电容和 R3 4.02 kΩ 并联 R10 66.5 kΩ。直载改为 630 mA 时选择 5 颗及两颗 2.2 nF。C18–C20 并联形成 3.9 nF 定时电容。J1 的 1、2、3 脚分别为 RAW、GND、BUCK_EN，第三脚需要外部时序控制，仿真假设在 2 ms 后使能。U4 的 5 脚是受保护的 VIN，勿把外部输入接到该网。物料库身份校验不含实时库存。

构建前端后执行 python -m scripts.protected_browser 验证动态预览与下载。追加 --create 在本机新建独立工程并比对工作台 CSV 与重开审计后的包内 CSV。默认工况见 [联合仿真](docs/milestones/M5/protected-warm.json)、[原生回读](docs/milestones/M5/protected-audit.json) 和同目录 protected9、protected12、protected16 三份冷启动记录。

### TPS54202 限流稿官方对照

执行 python -m packages.simulation.step_bench --protected --export 在 outputs 生成 TPS54202-protected.zip，仅在本机授权环境使用。去掉 --export 可自动探测 Cadence 并尝试运行，改用 --read 目录 可回读同一套库、网表和 startup.out。10 ms 台架采用 12 V 预设输入斜坡、2 ms 后的 3.3 V EN、R3 与 R10 分立并联、两颗前馈电容及低容角。单轨基载上叠加 8.2–9.01 ms 阶跃。检查使能前残压、起始和结束时间、输出窗口与开关活动。该输入源仅复现标称上升时序，未模拟 eFuse 内部限流或下游两轨。缺少原生后端时保留 NOT_RUN。

### 板载 RC 官方对照

python -m packages.simulation.step_bench --auto-en --export 生成本地 TPS54202-auto-en.zip。省略 --export 可尝试原生运行，换成 --read 目录 则核查库、网表和 startup.out。仅对照单路 TPS54202，使用受保护 VIN 的标称斜坡。保留原厂 EN 引脚模型，外接 R11、R12、C21，16 ms 记录包含 EN 第五列。检查使能前输出、交越、禁用回落、14.2 ms 加载及 15 ms 卸载。合成波形仅用于测试解析器。

### 板载使能的联合验收

执行 python -m packages.simulation.qualification --cascade 复算级联示例，省略 --cascade 则复算并联示例。单次冷启动可用 python -m packages.simulation.efuse 12 --cascade，输入可换成 9 或 16。使能时刻由电路阈值决定，末段电压检查窗口相对预测 EN 交越后移 6–6.99 ms，仿真同时测量实际交越并校验偏差。两个拓扑的启动结果不可混用。官方单路对照未执行时保持 NATIVE_STEP 拦截，工作台仅可生成审查稿。

低负载换料复验可运行 python -m scripts.protected_browser --cascade --reduced --create，核对 680 mA 下从 6 颗 47 µF 与两颗 3.3 nF 切换到 5 颗 47 µF 与两颗 2.2 nF，工程包和工作台 BOM 须逐字节一致。这项核验不包括该负载的完整瞬态仿真。

### 官方模型与替代模型的同台架对照

官方台架使用 python -m packages.simulation.step_bench --auto-en。网表按 LF 规范化后计算 netlistSHA256，benchSHA256 标识加入求解器选项和节点方括号之前的基准。模型 SLVMBJ5C 按原始字节核验。不要把模型库、索引和原始输出提交到 Git。

默认设置在 7.048 ms 报 ORPSIM-15138。保持电路和检查限值，以 NUMDGT=8 RELTOL=.003 ABSTOL=10n VNTOL=10u ITL4=200 METHOD=GEAR 复算。ORPSIM-16534 提醒 ITL4 可能增加耗时，首次完成用时 1001.53 s。该次放宽了数值容差，未验证更严格容差下的收敛性。50 ns 为打印间隔和最大步长，打印峰值可能漏掉更短的尖峰。

31.25 Ω 基载上的附加电流在 14.2–14.21 ms 升至 640 mA，15–15.01 ms 降回零。14 ms 后最低电压和全程最高电压对 4.75–5.25 V 边界的较小余量为 175.23 mV。末值 5.04444 V。以 14.1–14.2 ms 均值为基线，加载跌落 38.91 mV，卸载过冲 38.42 mV。EN 越过 1.21 V 的时刻为 5.82475 ms。

在 Python 中调用 packages.simulation.reference.simulate(25) 和 simulate(50) 生成 ngspice 替代模型记录。compare 只对齐基准台架，不能把 PWM 结果授予官方模型凭据。相比 25 ns PWM，官方模型的最低电压高约 123.29 mV，电感峰值高约 230.64 mA。PWM 的两步长最低电压差约 4.83 mV，超过 2 mV 门槛。两种模型不得互换，单路通过不解除三轨校验或实板验证要求。

### 四芯片联合验收口径

三轨专用入口 POST /api/v1/tree/ti-tree 使用和单轨相同的 NativeRequest。只接受默认并联或级联示例，校验修订号、候选、引脚映射及 41 行物料。CLI 使用 --tree。不得用单轨结果、外部导入记录或 ngspice 结果代替。四个源库校验 SHA-256 后，TPS54202 库原样使用，其余三个库仅在临时目录给内部子电路名称加前缀以消除同名冲突，保留各入口及电气方程。NC 和开漏 FLT 用 1 TΩ 连接地以避免单连接节点报错，不加入 BOM。

输入从 0 在 100 µs 内升至 12 V，限流和板载 RC 决定实际使能。六颗 47 µF 用 143.655685 µF 固定低容角等效。各路基载电阻按目标电压下 20% 额定电流设置，14.2–14.21 ms 增加其余 80% 的恒流负载，15–15.01 ms 撤去。16 ms 瞬态，50 ns 打印间隔与最大步长。峰值指打印点极值，可能遗漏窄尖峰。两轮独立运行，按实际库摘要和去掉测量行后的网表摘要比对，不拼接不同运行的逐点相位。

- 三轨初始输出绝对值不超过 50 mV，全程峰值和 14 ms 后最低值在 ±5% 窗口，5 V 额外保留 10 mV，末值在 ±3%。L2 绝对峰值不高于 450 mA，L1 绝对峰值低于 2.5 A，输入源供电峰值不高于 2 A。
- EN 过 1.21 V 的时刻在 1.55–8 ms 之间，此时受保护输入至少 11.76 V。过阈后 EN 不低于 1.19 V，14 ms 后受保护输入在 11.4–12.6 V。
- 只在两轮完整且异常限于电压或电感峰值时尝试下一对 C4/C6。顺序为每颗 3300、2200、1500 pF，保留原选料及模型相位裕量门槛。首个通过的组合签发审查稿票据。无法通过则返回记录且 draft 为空，不授予正式生产许可。
