# Power-Tree Agent 开发记录

## M1–M6 · 首次 Git 归档

本次提交为已有本地工作区的一次快照。早期阶段未使用 Git，不补造历史提交。验收结论按阶段记录，后续开发以此快照为基线。

| 阶段 | 已实现 | 结论与证据 |
|---|---|---|
| M1 | 本地 API、工程草稿、契约和工作台 | [基础验收](docs/milestones/M1.md) |
| M2 | Python 确定性 Buck 计算、反馈选值与角点 | [计算基准](docs/milestones/M2.md) |
| M3 | 物料库快照、C 编号、候选 BOM 复算 | [物料复算](docs/milestones/M3.1.md) · 采购及生产阻断 |
| M3.2–3.5 | 焊盘与工况核验、引脚网络、安全演练、符号几何 | [测量](docs/milestones/M3.2.md) · [网络](docs/milestones/M3.3.md) · [演练](docs/milestones/M3.4.md) · [几何](docs/milestones/M3.5.md) |
| M4 | 电路中间表示与布局草稿、端点一致性检测 | [只读预检](docs/milestones/M4/preflight.json) · 未实写与重开 |
| M5 | ngspice 平均模型、三类故障和回归 | [修复记录](docs/milestones/M5/healing.json) · 12 个场景、9 次回归，阶跃超限，未接受修复 |
| M6 | 两种三轨架构、需求摘录、反向预算、选料复算、接线图 | [验收报告](docs/milestones/M4-M6.md) · [并联图](docs/milestones/M6/parallel.svg) · [级联图](docs/milestones/M6/cascade.svg) |

### 复核结论

Python 155 项通过。Ruff、契约、TypeScript、Vitest、生产构建及 Chrome 交互回归通过。离线 M6 总验收返回 2，工程未放行。默认并联方案的 Buck 母线负载约 0.982 A。39 µH 未匹配，47 µH 复算后仍需器件及实测验证。级联方案触发热约束。

### 未闭合项

- [ ] M3-A 器件降额、封装审核、36 个工况实测及模板签核。
- [ ] M4 专用隔离目标、用户审批、真实写入、重开回读、DRC 和故障恢复。
- [ ] M5 合法可执行的器件动态模型、基准标定、阶跃问题修复与全量回归。
- [ ] M6 真实模型解析记录、三类芯片实物闭环与多轨工程回读。

当前仅供设计研究，禁止把诊断草稿作为生产文件。

## M3 复核 · 实测证据完整性

新增 `uv run --frozen python -m scripts.qualify`。将本机 CSV 保存在 work/qualification/measurements.csv，原始文件放在同级 raw 目录。按工况逐一核对摘要和指标，仅报告缺失与异常，不自动签核。原始文件不进 Git。物料、采购、封装、工况及证据相关 41 项测试通过。[本次证据清单](docs/milestones/M3.2/evidence-audit.json) 仍缺 36 组实测，M3-A 保持阻断。

## M4 复核 · 跨进程故障与恢复

新增 [隔离进程演练](docs/milestones/M4/process-drill.json)。子进程落盘 5/19 项后异常退出，父进程重读意图、拒绝重试、连续读取并归类部分写入，只在独立文件恢复备份。47 项网络与安全测试通过。该演练使用临时 JSON，未调用真实编辑器，不代替 M4-C 的 EDA 工程演练。
