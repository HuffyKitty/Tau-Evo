# Tau-Evo 传输重试后对照实验预注册

登记日期：2026-11-30；实验 ID：`e7298c41a1f54315b474481c23d09505`。本协议在本轮任何模型求解或模型评分之前固定。目标是在修复可恢复的空响应传输故障后，检查失败反馈生成的 Skill 是否进入后续任务，以及逐题官方评分的方向；12 题不能证明 RSI 有效。

## 中断历史与修改

- [第一轮 16 题](swe-followup-16-2026-11-30-protocol.md)：冻结组 16/16，官方通过 7；学习组第 4 题模型响应故障，批次未完成。
- [第二轮 12 题](swe-replacement-12-2026-11-30-protocol.md)：冻结组第 12 题模型响应故障，学习组未启动。
- 两次末条错误响应的内容均为空，诊断均为一次尝试的 `provider_error`；已有任务结果、失败现场和官方评分原样保留，不合并成有效配对，也不重放已评分任务。
- 代码提交 `715f897` 将 transient Provider 错误的最多 2 次重试写入实验 manifest；只在响应没有内容时重试。已输出部分内容时照旧停止。两组共用该策略；实际成功重试次数当前不随会话持久化，额外请求成本不能精确核算。

## 固定样本与预算

数据集 `SWE-bench/SWE-bench_Lite`，revision `b0dde1093fe417d83b7184254edf8199c1f0dff5`，取 `sympy/sympy` 按 instance ID 字典序排序后 `--offset 38 --limit 12` 的连续任务。与上述两轮不重叠；选择依据是下一段未运行任务，不是本段成绩。冻结任务文件 SHA-256：`969b8bc118214400bc270cd7ba132ad1b44b85100cd6a3b10cea3a53ebf0e28e`。

| 批次 | 任务 ID（均带 `sympy__sympy-` 前缀） |
| --- | --- |
| 0 | 17139、17630、17655、18057 |
| 1 | 18087、18189、18199、18532 |
| 2 | 18621、18698、18835、19007 |

冻结组始终空 Skill；学习组从空 Skill 开始，只对官方失败反馈 Reflect，在批次边界 Compile，后续任务按主题注入 Skill。最后 4 题只消费先前激活的 Skill，不再学习。两组使用同一 `deepseek-flash` 别名、任务顺序、镜像 digest、工具、求解器、官方评分器和预算；Provider 默认抽样、无种子，服务端别名版本可能变化。冻结组先运行，两组没有交错随机化。

| 约束 | 固定值 |
| --- | --- |
| 解题轮次、总时限 | 每题最多 20 轮、300 秒 |
| 单次模型输出、shell | 最多 4,096 token、60 秒 |
| 官方评分 | `swebench==5.0.2`，每题测试最多 1,800 秒 |
| Provider 传输重试 | 每次请求最多额外 2 次，仅无响应内容的 transient 故障 |
| 任务容器 | 全新、无网络、无宿主挂载；2 CPU、3 GB、512 PID |

主要观察值为有效逐题配对的学习组胜出/退步数及两组官方通过数；最后 4 题单列。辅助观察 Skill 产出、实际选中与注入、执行停止原因、solver/learning token 和时间。只用官方评分；基础设施错误保留原始证据、停止实验并报告无效配对，**不再通过换样本寻找有利结果**。学习调用及可能的 Provider 重试增加总成本；本轮仅匹配解题预算上限。结论必须区分工程管线是否闭环与 RSI 是否有稳定收益。

## 运行与哈希

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-retry-12-2026-11-30 prepare --revision b0dde1093fe417d83b7184254edf8199c1f0dff5 --repo sympy/sympy --offset 38 --limit 12 --batch-size 4 --model deepseek-flash --max-turns 20 --solver-timeout 300 --eval-timeout 1800 --provider-retries 2
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-retry-12-2026-11-30 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-retry-12-2026-11-30 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-retry-12-2026-11-30 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-retry-12-2026-11-30 --output .tau-evo/swe-retry-12-2026-11-30/review-summary.json
```

运行时协议：grader image `sha256:c2ed967fa3074ff1b716fdf97cb2e8518dd669f13daafb37b19b4a2ddad586f0`；solver `5fd00d4bc0021ee96ded4578bacbebd474795919c182cced4ff6f76804323111`；manifest `d3df0fe6c81825fdfe540c85aa50c530c1bff68cd4daa06d5d2364eb428fcbe0`；learning `e90cf29b226d8c9683ea57f67b4c52a1586056eaeb2de6428a6434b52e1da6c8`。

原始资料在忽略的 `.tau-evo/`；凭据仅由可信驱动容器读取 `API_KEY.txt`，不进入任务容器或公开报告。Windows 的 Python 子进程无法访问 Docker named pipe，求解和评分由可信 Linux 驱动容器执行；任务容器保持上述隔离。
