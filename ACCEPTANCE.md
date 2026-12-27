# Power-Tree Agent 目标验收表

状态按可复查的证据填写。软件用例通过只对列明的范围有效。原始目标和阈值以 [PLAN.md](PLAN.md) 为准，M1–M2 另见 [基础报告](docs/milestones/M1.md) 与 [工程计算报告](docs/milestones/M2.md)。

| 编号 | 交付目标 | 状态 | 证据及缺项 |
|---|---|---|---|
| M3-A | TB2 物料、电气、封装和复算签核 | 阻断 | [证据核对](docs/milestones/M3.2/evidence-audit.json) 有 11 个位号和 8 种唯一映射。36 个实测点未提交，偏压、磁件和焊盘工艺仍待核实 |
| M3-B | 采购与误选反例 | 软件通过 | [选料测试](tests/test_resolution.py) 与 [降额检查](tests/test_qualification.py) 覆盖错引脚、后缀、库存时效、数量及电气异常 |
| M3-C | 离线可重放，实时库存独立 | 离线通过 | [选型快照](docs/milestones/M3.2/revision.json)，未授权实时库存保持 UNKNOWN |
| M4-A | 隔离工程真实重开、网表与 DRC | 部分 | [TB2 草稿](WORKFLOW.md#tb2) 已真实重开，11 件、7 网、25 个连接引脚一致。DRC 和格式检查零警告，父文档 UUID 已核实，未放行生产 |
| M4-B | 重放不增图元，不改其他对象 | 部分 | [模拟重放](docs/milestones/M4/recovery.json) 返回 NOOP，未对真实工程验证 |
| M4-C | 故障与恢复 | 部分 | [子进程中断](docs/milestones/M4/process-drill.json) 的独占日志、部分写入判定和副本恢复通过。尚无实际 EDA 工程恢复证据 |
| M5-A | 经标定的芯片级动态模型 | 阻断 | [模型声明](docs/milestones/M5/models.json) 仅覆盖平均模型。现有 TI 下载包不能用于本机 ngspice |
| M5-B | 三种异常自动修复并全量回归 | 未通过 | [故障及修复差异](docs/milestones/M5/healing.json) 有 3 种定位和重新求解，参考组阶跃仍超限，未接受任何修复 |
| M5-C | 复跑稳定性 | 平均模型通过 | [测量窗口](docs/milestones/M5/bench.json) 和 [回归证据](docs/milestones/M5/recheck)，不外推到实物 |
| M6-A | TB1～TB7、三种拓扑实物及 EDA 回读 | 部分 | [计算记录](docs/milestones/M6/cases.json) 和 [预算](docs/milestones/M6/budget.json) 可核对。尚缺实际多轨工程与器件级验证 |
| M6-B | 真实模型解析与表单计算一致 | 指定 TB5 输入通过 | [Ollama 记录](docs/milestones/M6/local-llm.json)，qwen3:8b 的字段与本地规则一致，按同一输入独立调用 Python 后摘要相同。仅适用于受支持句式 |
| M6-C | 失效范围、离线、回放保护 | 部分 | [失效规则](docs/milestones/M6/invalidation.json) 与 [反例](tests/test_tree.py) 已覆盖，未实现全项目跨任务调度和任意节点锁定 |

## 工程验证边界

- 购买、出板与真实写图均未放行。当前候选 C 编号和网络用于工程检查。
- 本机模型按需接收实验台输入，仅连接回环地址。不发送工作目录、器件参数、账户信息或写图命令。模型不可用时仍可直接使用表单。
- 开发日志从首次真实提交开始。M1 至首次 M6 本地研究没有逐阶段 Git 记录，不能据此证明自项目启动以来的连续提交。后续工作按实际变更提交，保留原始时间与父提交。
