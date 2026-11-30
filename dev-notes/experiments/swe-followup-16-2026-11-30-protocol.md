# Tau-Evo 第二轮预注册对照协议

登记日期：2026-11-30，**在任何本轮模型求解或官方评分结果产生之前**。实验 ID：`188cfa7bde1d423d8cd1b0374ca7fa9c`。本轮检验的是 [PR #4](https://github.com/HuffyKitty/Tau-Evo/pull/4) 修复后的同一 Tau 基座上，失败反馈形成的 Skill 是否帮助后续任务；不是 Evo-Harness 论文原分数复现。

## 固定样本

- 数据：`SWE-bench/SWE-bench_Lite`，revision `b0dde1093fe417d83b7184254edf8199c1f0dff5`。
- 取 `sympy/sympy` 按 instance ID 字典序排序后第 11–26 题（CLI `--offset 10 --limit 16`）。与第一轮 10 题交集为空；选取过程没有查看这些题的结果。
- 本地冻结任务文件 SHA-256：`a6e8e419d172c75ee2b4a76292a4a41b6c5b387a516a915f6e659b106611ca75`。
- 严格按下列顺序运行，批量大小为 4：

| 批次 | 任务 ID |
| --- | --- |
| 0 | 13146、13177、13437、13471 |
| 1 | 13480、13647、13773、13895 |
| 2 | 13915、13971、14024、14308 |
| 3 | 14317、14396、14774、14817 |

表中数字均带 `sympy__sympy-` 前缀。最后一批不产生新的学习调用，只接受前面批次已经激活的 Skill，作为时间顺序上的保留批；没有独立仓库保留集。

## 两组与预算

冻结组始终使用空 Skill；学习组从空 Skill 开始，仅从官方失败反馈执行 Reflect/Compile，并在批次边界激活主题 Skill。两组使用同一个 `deepseek-flash` 服务端模型别名、相同求解器实现、任务顺序、镜像 digest、工具、评分器及每题求解上限。两组各 16 题，单次执行，不按分数挑选重跑。

| 条件 | 固定值 |
| --- | --- |
| 模型轮次 | 每题最多 20 |
| 解题时限 | 每题 300 秒 |
| 单次输出 | 最多 4,096 token |
| 单条 shell | 60 秒 |
| 官方评分 | `swebench==5.0.2`，单题测试上限 1,800 秒，Linux 评分容器 |
| 任务容器 | 每题全新、无网络、无宿主挂载；2 CPU、3 GB、512 PID |
| 抽样 | Provider 默认；不设置种子，报告这一限制 |

主要观察值是 16 个逐题配对中“学习组通过而冻结组失败”与反向退步的数量，以及两组官方通过数。最后 4 题单独列出但不据此作显著性宣称。辅助观察值为 Skill 实际选中次数与触发词、空补丁、轮次停止、服务故障、模型 token、学习 token、求解时间。学习成本单列；本轮只匹配解题预算上限，并非总计算成本匹配。

所有候选补丁用官方评分器判断；即使解题轮次用尽也评分已有补丁。若出现 provider/评分基础设施错误，记录原始错误并停止自动学习，不重抽样、不把缺失结果计为失败。需要重试时另建预登记的成对实验；本轮有效配对数如实减少。分数与反馈不能通过离线重评分自行选择较优结果。报告同时给出数据、日志哈希、运行时协议哈希和重要偏差。

10–20 题规模仍只作工程和方向性检验；即使某组领先，也不能仅凭本轮宣称 RSI 有效。严格结论需要跨仓库、重复运行、独立保留集以及总成本匹配对照。

## 执行入口

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-followup-16-2026-11-30 prepare --revision b0dde1093fe417d83b7184254edf8199c1f0dff5 --repo sympy/sympy --offset 10 --limit 16 --batch-size 4 --model deepseek-flash --max-turns 20 --solver-timeout 300 --eval-timeout 1800
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-followup-16-2026-11-30 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-followup-16-2026-11-30 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-followup-16-2026-11-30 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-followup-16-2026-11-30 --output .tau-evo/swe-followup-16-2026-11-30/review-summary.json
```

`API_KEY.txt` 仅由可信运行容器读取；绝不传入任务容器、模型提示词或公开报告。原始实验资料留在忽略的 `.tau-evo/`。本机 Windows 的 Python 子进程无法访问 Docker named pipe，因此 Docker 求解与评分通过带 Docker CLI/socket 的可信 Linux 驱动容器运行；求解器容器保持上述隔离。
