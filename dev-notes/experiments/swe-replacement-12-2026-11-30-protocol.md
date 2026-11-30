# Tau-Evo 中断后替代对照实验预注册

登记日期：2026-11-30。实验 ID：`7d2aa8de82e84717affc4992a8538850`。本协议在本轮任何模型求解和模型评分之前固定。

## 为什么另开一轮

[原 16 题协议](swe-followup-16-2026-11-30-protocol.md)的冻结组完成 16/16、官方通过 7 题；学习组在第 4 题的模型流中途出现 `ProviderError`。该题已有补丁且官方测试通过，但执行无效，批次学习按既定规则停止。保留原始记录；不重放、删改或把这一题计为有效通过。替代轮选择原样本之后连续的 12 题。选择只根据事先确定的字典序与中断位置，不按这些新题的结果挑选。两轮不能合并成一次完整实验。

## 固定任务与处理

- 数据：`SWE-bench/SWE-bench_Lite`，revision `b0dde1093fe417d83b7184254edf8199c1f0dff5`；`sympy/sympy` 按 instance ID 字典序排序，`--offset 26 --limit 12`，与既有两轮任务不重叠。
- 本地冻结任务文件 SHA-256：`ec1c8b1ca257bdd8dfafe2380f4b0ee49abc9b0a05a5c8577af284c7a7270a29`。
- 批次 0：`sympy__sympy-15011`、`15308`、`15345`、`15346`。
- 批次 1：`sympy__sympy-15609`、`15678`、`16106`、`16281`。
- 批次 2：`sympy__sympy-16503`、`16792`、`16988`、`17022`；这批只读先前激活的 Skill，不再产生学习调用。表中省略的 ID 均带 `sympy__sympy-` 前缀。

冻结组始终使用空 Skill；学习组从空 Skill 开始，对官方失败反馈 Reflect，在批次边界 Compile，后续任务按主题选择并注入 Skill。严格按相同任务顺序运行两组，每题只跑一次；不根据评分挑选重试。两组使用相同 `deepseek-flash` 别名、求解器、工具、任务镜像 digest、官方评分器和解题上限。Provider 默认抽样，不设种子；服务端别名版本可能变化。额外学习 token 单列，**总计算成本并未匹配**。

| 约束 | 值 |
| --- | --- |
| 模型轮次 | 每题最多 20 |
| 解题时限 | 每题 300 秒 |
| 每次模型输出 | 最多 4,096 token |
| 单条 shell | 60 秒 |
| 官方评分 | `swebench==5.0.2`，每题最多 1,800 秒 |
| 任务容器 | 每题全新、无网络、无宿主挂载；2 CPU、3 GB、512 PID |
| Provider 重试 | 0；模型流异常使该次求解无效 |

主要观察逐题有效配对中的学习组胜出与退步数，以及两组官方通过数。单列最后 4 题、Skill 实际选择和注入、停止原因、解题与学习 token、时间。只用官方评分报告；基础设施错误保留原始记录并停止，不把无效执行算失败或胜利。若再次中断，本轮如实报告缺失配对，不继续换样本直到得到有利结果。

12 题同仓库、单次运行只能检查管线和方向，不能据此声称 RSI 有效。要检验稳定效果，还需跨仓库、重复运行、独立保留集及总成本匹配对照。

## 执行和冻结哈希

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-replacement-12-2026-11-30 prepare --revision b0dde1093fe417d83b7184254edf8199c1f0dff5 --repo sympy/sympy --offset 26 --limit 12 --batch-size 4 --model deepseek-flash --max-turns 20 --solver-timeout 300 --eval-timeout 1800
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-replacement-12-2026-11-30 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-replacement-12-2026-11-30 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-replacement-12-2026-11-30 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-replacement-12-2026-11-30 --output .tau-evo/swe-replacement-12-2026-11-30/review-summary.json
```

已冻结的运行时协议：grader image `sha256:c2ed967fa3074ff1b716fdf97cb2e8518dd669f13daafb37b19b4a2ddad586f0`；solver `0a6134930d4378670f8d95f20076ea0c77c8eb6a302bd007cbaefc58fd4bf2e6`；manifest `e96280edf7fdc21249e2a5cc7f79d7b3b08647e620dec279f9fadba3a643c242`；learning `e90cf29b226d8c9683ea57f67b4c52a1586056eaeb2de6428a6434b52e1da6c8`。

原始实验资料和凭据留在忽略的 `.tau-evo/` 与 `API_KEY.txt`，不进入公开报告或任务容器。本机 Windows Python 子进程无法访问 Docker named pipe；可信 Linux 驱动容器挂载 Docker socket，任务容器仍遵守上表隔离。
