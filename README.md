# Power-Tree Agent · M6 离线研究版

**第一次使用？** [跟着 5 张图生成第一个三路电源工程](docs/quickstart/README.md)

面向嵌入式硬件开发者的本地设计工作台。输入电源范围和三路负载，比较架构，检查电流预算、候选物料及引脚网络。模型仅负责提取需求和建议拓扑，外围参数由 Python 计算。

[AI 设计工作流与真实运行记录](WORKFLOW.md) · [目标验收表](ACCEPTANCE.md) · [开发记录](CHANGELOG.md) · [架构计划](PLAN.md) · [数据契约](SCHEMA.md)

**从一个决策看工作流**　12 V 升压级该接 5 V 母线还是 3.3 V 支路？本机模型提出建议，Python 独立比较两种接法，工作台解释哪种方案触发热约束。另有独立的 [动态 Buck](WORKFLOW.md#单级-buck-动态参数) 和[三轨自动落图命令](WORKFLOW.md#三轨自动落图)，已在本机重开并校验，限工程草稿。

![多轨预算工作台](docs/milestones/M6/tree.png)

## 本地运行

Windows x64，Python 3.12.7～3.12.x、uv 0.13.x、Node 24.16+（24.x）和 pnpm 11.25.0。在仓库根目录运行以下命令。

```powershell
uv sync --frozen
pnpm install --frozen-lockfile
pnpm --filter @power-tree/web build
uv run --frozen python -m scripts.start
```

打开 [本机工作台](http://127.0.0.1:8765)。默认使用表单或本地规则。若本机已有 Ollama 和 qwen3:8b，在「多轨实验台」点击「本机模型解析」，核对差异后确认填入。可用 `uv run --frozen python -m scripts.model_check` 复核 TB5。未启用模型时工作台仍可运行。

## 当前能力与限制

Git 不追踪 dist。首次构建后可通过 Start-M6.cmd 再次启动，仍需在浏览器打开本机地址。

在工作台选择「多轨实验台」进行三轨计算、接线图预览和仿真回放。详见 [M4 至 M6 验收报告](docs/milestones/M4-M6.md)。未通过生产放行。

单路 Buck 初筛、离线候选物料复算和 BOM 草稿。选择「载入示例」→「运行 Buck 初筛」→「查看物料复算」。TB2 原单对分压超限，新增串联上臂通过静态算式复核。实际偏压、全工况、封装排距和库存仍待核验。严禁把诊断 CSV 用作采购清单。没有开启 EDA 写入。

验收与数据边界详见 [M3.2 核验报告](docs/milestones/M3.2.md)。运行 `uv run --frozen python -m scripts.verify --milestone M3 --mode offline` 执行全套验收。当前软件测试通过，工程放行条件未满足，返回 2。M2 基准详见 [M2](docs/milestones/M2.md)。开发时变更接口须先运行 `uv run --frozen python -m scripts.export_contracts` 再构建前端。查看 [PLAN](PLAN.md)、[SCHEMA](SCHEMA.md)、[UI_SPEC](UI_SPEC.md)。

点击「引脚与网络」查看 TB2 离线端点并导出诊断 JSON，详见 [M3.3 说明](docs/milestones/M3.3.md)。点击「封装与工况核验」查看 U1 焊盘叠图与测量模板。当前 36 个点均无实测数据。输出电容被动网络试验可运行 `uv run --frozen python -m scripts.capacitor_bench`，须安装 ngspice。

离线安全演练请运行 `Rehearse-M3.4.cmd`，详见 [M3.4 报告](docs/milestones/M3.4.md)。点击「引脚与网络 → 符号布局」查看[库符号几何预检](docs/milestones/M3.5.md)。

## 使用

Windows x64，Python 3.12.7～3.12.x、uv 0.13.x。源码包已包含前端构建产物。解压后进入包含本文件的目录，双击 `Start-M6.cmd` 或在 PowerShell 执行以下命令。首次同步需要联网获取依赖。

```powershell
uv sync --frozen
uv run --frozen python -m scripts.start
```

打开 [本地工作台](http://127.0.0.1:8765)，保持终端运行，Ctrl+C 停止。新建设计 → 输入工程名称 → 填入最低、标称和最高输入电压、目标电压和连续电流 → 保存草稿 → 刷新后从工程列表重新选择。未填写完整时也可存草稿。示例不自动导入现有工程。草稿与工程版本分离，保存草稿不会提交设计修订。

默认数据位置为 `%LOCALAPPDATA%/PowerTreeAgent/state.sqlite3`。可通过 PT_HOME 指定独立数据目录。关闭服务后备份该目录。服务仅供本机单用户使用，禁止暴露到公网。无需打开 EDA、连接模型或提供密钥。

## 开发和验收

前端开发另需 Node 24.16+（24.x）、pnpm 11.25.0。源码模式启动上述 API 后执行 `pnpm dev`，开发服务器将 API 代理到本机 8765。生成文件在 apps/web/src/generated。依赖与工具版本以两份锁文件为准。

```powershell
pnpm install --frozen-lockfile
pnpm check
uv run python -m scripts.verify --milestone M2 --mode offline
pnpm e2e
```

浏览器测试使用本机 Chrome、临时数据库和 18765 端口。修改契约后先执行 `pnpm contracts`，审查导出差异。API 文档位于 /docs，修改请求需同源、会话令牌、幂等键和适用的版本前置条件。示例设计见 examples/tb2.json。

独立运行 `uv run python -m scripts.doctor --test` 使用本机 ngspice_con 进行 RC 测试。TI 模型未随包分发。如需复现兼容性探测，从 [TI 官方模型包](https://www.ti.com/lit/zip/SLVMBJ5) 取得已获许可的原始压缩包，保存为 work/ti.zip，仅允许已审核 LIB 摘要。无文件时跳过 TI 探测，已有 ti-probe.json 仍为历史记录。

`uv run python -m packages.adapters.lceda.probe` 需要嘉立创 EDA 专业版 4.1.126 且本地服务已连接，只查询 C191884 并关闭自建隐藏会话。不会打开已有工程。M1 offline 验收只重放历史 EDA 和物料快照。live 验收会重跑 EDA 和 RC，目前商城实时通道未授权，返回 2。测试可能更新 docs/milestones/M1 中的同名报告，归档前请区分本次运行和历史证据。

详见 [M1 验收报告](docs/milestones/M1.md)。

### 三轨寄生与器件容差修正

默认并联案例使用 9–16 V 输入，负载为 5 V / 800 mA、3.3 V / 120 mA 和 12 V / 20 mA。在多轨实验台计算后选择并联候选，点击「三轨联合仿真与修正」。需本机 ngspice 与 TI 模型，配置见[工作流](WORKFLOW.md)。求解可能超过 15 分钟。通过后下载联合报告并导出工程。原始接线图与表格展示基准候选，实际修正值见报告和导出稿。

**当前结论为 188 µF 方案未通过。** 2026 年 12 月的初版精度报告采用固定容量偏差。现已使用[三星 CL32A476KOJNNN# 原厂典型曲线](https://product.samsungsem.com/mlcc/CL32A476KOJNNN.do)复算，工作台会拒绝该组合的修正稿凭据。下表使用默认并联树。

| 复核 | 结果 | 判定 |
|---|---|---|
| [直流偏压](docs/milestones/M5/bias-study.json) | 5 V 典型总容量 110.585 µF，最小电压余量 6.259 mV | 低于 10 mV |
| [平均化 PWM 环路](docs/milestones/M5/loop.json) | 六种工况相位裕量 38.93°–43.23° | 低于 45° |
| [输入电容浪涌](docs/milestones/M5/inrush.json) | 16 V、100 µs 为 4.224 A，250 µs 为 1.6896 A | 默认上电超过 2 A |

250 µs 是输入斜率对照，不代表已安装限流或缓启动硬件。环路为替代模型的风险筛查，TPS54202 官方模型另有独立测试入口，采用六颗电容的低容角。复现方式、模型边界与四工况 PSpice 台架见 [WORKFLOW.md](WORKFLOW.md)。

### 工作台运行 TPS54202 官方模型

1. 安装并激活 PSpice for TI，关闭其他 PSpice 仿真窗口。将 [TI 官方原包](https://www.ti.com/lit/zip/slvmbj5c) 保存在项目根目录下的 `work/ti/slvmbj5c.zip`。程序会检查模型哈希和引脚顺序。TI 原包不入库。
2. 重新启动项目，打开「多轨实验台」，保留默认值，点「计算多轨预算」→「限流与补偿选料」→「TPS54202 官方仿真与修正」。保持工作台和后端开启，完成后可下载每次试算记录。
3. 基准通过就保留 C4、C6。若完整波形越限且使能和开关活动正常，依次复算每颗 2200、1500 pF，跳过不满足选料和相位裕量限制的组合。首个通过的组合写回 BOM 和 .eprj3 审查稿。仿真器出错、超时或缺失时停止，不签发修正稿。
4. 命令行单独验证基准可执行 `python -m packages.simulation.step_bench --auto-en`。无需浏览器的完整修正命令是 `python -m packages.healing.ti`，级联示例加 `--cascade`。标准输出为 JSON，通过时附带 BOM CSV。退出码 0 表示单轨通过，1 表示完成求解但未通过，2 表示无法完成求解。构建前端后运行 `python -m scripts.protected_browser --ti` 可通过浏览器执行完整链路，每组最多等待 60 分钟。请勿并行启动多个实例。

[官方模型实跑记录与 PWM 对照](docs/milestones/M5/ti-rc-step.json)　PSpice for TI 23.1.0 在 16 ms 冷启动和阶跃台架完成 320,002 点。14 ms 后最低 4.99744 V，全程最高 5.07477 V，L1 峰值 1.21302 A。基准通过，C4、C6 各保留 3300 pF。详细数值设置和限制见 [复现说明](WORKFLOW.md#官方模型与替代模型的同台架对照)。

仅适用于输入覆盖 12 V、5 V 直连负载 800 mA、6 × 47 µF 的审查稿。16 ms 台架使用规定的输入斜坡和等效负载，不覆盖 eFuse 芯片内部动作、三轨耦合、全温或实板。

### 三轨联合仿真（可选，需要 PSpice）

将以下四个 TI 原始压缩包放入 `work/ti/`，按表中小写文件名保存，不解压。模型原文、生成的索引和原始日志不入库。

| 用途 | TI 官方下载 | 保存名 |
| --- | --- | --- |
| 输入限流 | [TPS259570](https://www.ti.com/lit/zip/slvmcb4a) | slvmcb4a.zip |
| 5 V 降压 | [TPS54202](https://www.ti.com/lit/zip/slvmbj5c) | slvmbj5c.zip |
| 3.3 V 线性稳压 | [TLV75533P](https://www.ti.com/lit/zip/sbvm831) | sbvm831.zip |
| 12 V 升压 | [TPS61040](https://www.ti.com/lit/zip/slim251a) | slim251a.zip |

工作台选择「多轨实验台」→ 保留默认值或「填入级联示例」→「计算多轨预算」→「限流与补偿选料」→「三轨官方模型仿真与修正」。也可以直接运行以下命令之一。

```powershell
python -m packages.healing.ti --tree
python -m packages.healing.ti --tree --cascade
```

如需更严格的补偿筛查，在三轨按钮旁勾选「严格筛查」，或运行 `python -m packages.healing.ti --tree --cascade --margin55`。线性化 PWM 模型先筛选最低相位裕量，要求从默认 50° 提高到 55°。被筛掉的组合标记为 NOT_RUN。后续每个合格组合仍需通过两轮 PSpice 瞬态验证。相位裕量不是 PSpice 实测结果。

工作台导出通过的三轨审查稿时，在 ZIP 内随工程附上 `ti-review.json`，记录筛查过程、选中参数、双轮波形指标和 BOM 摘要。验证整条链路可运行 `python -m scripts.protected_browser --cascade --ti-tree --margin55 --create`。此命令会在本地新建嘉立创 EDA 工程并重新打开检查。

两个示例均取标称 12 V 输入，5 V 直连 800 mA。并联示例中 3.3 V 与 12 V 分别为 120、20 mA，级联示例分别为 60、15 mA。每轮都包含四颗芯片。外部库模式先记录三轨电压和 L2，再用同一电路记录 L1、输入电流、受保护电压和使能。每轮最多 180 分钟，每组一或两轮，最多三组。不要并行运行。缺少模型、求解失败、波形不完整、两轮电路不一致时停止，不降级为替代模型。

#### 复用结果与缩短首次求解

- 工作台三轨模式及 `python -m packages.healing.ti --tree` 默认检查本机缓存。命中显示 CACHE，部分命中显示 RESUMED，全新求解显示 LIVE。勾选「强制重新仿真」或追加 `--force` 可忽略已保存的组合。中断后取消强制重算再运行，会复用已完成的轮次。未完成的轮次从冷启动重新求解。
- 本机缓存位于 `%LOCALAPPDATA%\PowerTreeAgent\ti-cache`，设置 PT_HOME 后位于其 ti-cache 子目录。指纹覆盖实际网表、模型、求解器和解析规则。只保留校验后的测量摘要，不缓存共享项目中的历史 JSON。校验密钥与结果同属本机用户，不能防御能同时修改两者的人。缓存只省去求解，仍要重新筛查、绑定 BOM 和验证工程。
- 默认并联 12 V、C4/C6 各 3300 pF 且求解器、内置 TI 模型、配套签名文件及网表摘要均匹配时，自动使用 EIGHT 模式。一次 16 ms 求解同时输出两张表。级联、其他电容组合或内置库不匹配时仍用 DUAL 双轮。模型与求解方法变化会分开缓存。
- [八通道精度对照](docs/milestones/M5/ti-eight-parallel.json)使用原始最大步长 50 ns、相同数值容差和验收阈值。求解用时 2205.77 秒。三轨电压与 L2 的 320002 行打印值逐点相同，供电侧仅保存了原对照指标，所有可比指标相同。该工况的离线回放缓存读取耗时约 0.34 秒，不含选料、界面及工程导出。缺少同一工况的双轮总计时，不能由此给出准确提速倍数。

[并联示例双轮实跑记录](docs/milestones/M5/ti-tree-parallel.json)　每轮 320,002 点。三轨距 ±5% 边界的最小余量依次为 170.36、143.28、552.64 mV。L1 峰值 1.470 A，L2 峰值 422.44 mA，输入峰值 1.174 A。原配 C4/C6 各 3300 pF 通过，未换料。

[级联示例双轮实跑记录](docs/milestones/M5/ti-tree-cascade.json)　默认 50° 筛查下，两颗 3300 pF 对应的三轨电压余量为 172.75、141.07、551.60 mV。输入峰值 1.089 A，L1 峰值 1.376 A，L2 峰值 413.91 mA。供电轮首次进程异常退出，仅该轮按相同网表重新执行，核对网表与模型摘要后合并。

这是低容角、标称输入下的瞬态审查。SS14 使用简化二极管模型，电感串联电阻为建模值，未覆盖全温、实际 PCB 寄生、全范围容差和实板。详见 [联合验收口径](WORKFLOW.md#四芯片联合验收口径)。

### 固定容量假设下的历史结果

[历史精度复核](docs/milestones/M5/precision-loop.json)首选 wide，C2/C5/C13/C14 各 47 µF。标称余量 101.168 mV，六组寄生工况与四次精细复核合计最小余量 10.887 mV。16 V 负偏差点的 RELTOL 0.001 复算最低 4.762378 V 和 4.762385 V，最大极值差 0.304 mV。25 ns 求解首次不收敛，调整数值并联电容后通过。12 V 电阻负载冷启动 6 ms 后最低 4.777818 V。参见[工程回读](docs/milestones/M5/precision-audit.json)。结果不包含官方 Buck 模型或实板背书，188 µF 还需复查偏压退容、环路稳定性和浪涌。

### 历史对照

[前版仿真报告](docs/milestones/M5/validated-loop.json)记录六组候选。初始 reserve 在寄生条件下最高 18.11583 V，damped 在精细复核时出现 4.749885 V，最终选用 buffered。下表统计各组寄生与容差工况，并纳入已执行的临界点精度复核。

| 检查项 | reserve | buffered | 筛选边界 |
|---|---:|---:|---:|
| 12 V 范围 | 9.911574–18.11583 V | 11.84666–12.08662 V | 11.4–12.6 V |
| 5 V 最低 | 4.695629 V | 4.754540 V | ≥ 4.75 V |
| L2 峰值 | 453.0463 mA | 424.2224 mA | ≤ 450 mA |

标称 5 V 余量 95.367 mV。寄生与精度复核最低余量只剩 4.540 mV。另行运行 12 V 电阻负载冷启动，6–6.99 ms 内母线最低 4.76255 V。Buck 使用 PWM 行为模型。数据只适用于所列工况，不能作为实测或量产证明。参见[嘉立创重开记录](docs/milestones/M5/buffered-audit.json)。

### 启动验证边界
[输出电容充电轨迹](docs/milestones/M5/charge.json)按 0–5 V 线性上升 5 ms 计算，典型电荷 794.26 µC，平均 158.85 mA。该数据仅指电容支路。加入 211 µF 充电上界、输入 RC 与电流采样后的完整三轨 7 ms 开关仿真发生超时，无完整冷启动通过结论。旧版 188 µF 固定电容的仿真不能替代本次审查。输入 RC 的六次独立 ngspice 仿真与解析解吻合。
