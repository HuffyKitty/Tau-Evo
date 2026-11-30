# Tau-Evo 修正 Compile 后的对照实验预注册

登记日期：2026-11-30；实验 ID `a0503cf41fcb4b99bb935db41c2f4dca`。本协议在本轮任何模型求解和模型评分之前提交。此轮用于验证修正后的 Reflect → Compile → Skill 注入 → 官方评分闭环及逐题对照方向，**不用于宣称 RSI 有效**。

## 历史透明度

先前连续三轮不得合并统计：[16 题轮](swe-followup-16-2026-11-30-protocol.md)在学习组第 4 题遇到无内容 `ProviderError`；[第二轮](swe-replacement-12-2026-11-30-protocol.md)在冻结组第 12 题遇到同类错误；[第三轮](swe-retry-12-2026-11-30-protocol.md)的冻结组完成 12 题、官方通过 7 题，学习组首批完成后因 Compile 输出 `scope` 格式错误停止。三轮原始产物及失败日志保留，不重放、不视为完整配对。

提交 `715f897` 将最多 2 次无内容 transient Provider 请求重试写进 manifest；提交 `30c5317` 对不合规 Compile 输出做一次有审计记录的纠正调用，仍不合规则保留旧快照，不激活坏 Skill。新轮同时使用这两项修复。继续从数据集下一段未运行题目取样，是为了检验管线是否闭环；前述中断和重复尝试使任何效果估计都只能是探索性的。

## 固定任务与预算

数据集 `SWE-bench/SWE-bench_Lite` revision `b0dde1093fe417d83b7184254edf8199c1f0dff5`。从 `sympy/sympy` 按 instance ID 字典序排序后取 `--offset 50 --limit 12`；与前三轮不重叠。任务文件 SHA-256：`d1eb14694e8ddf6e7c6d388f243ff06596dccf3da28891cad4fdc490e90b9073`。

| 批次 | 任务 ID（均带 `sympy__sympy-` 前缀） |
| --- | --- |
| 0 | 19254、19487、20049、20154 |
| 1 | 20212、20322、20442、20590 |
| 2 | 20639、21055、21171、21379 |

冻结组始终空 Skill；学习组从空 Skill 开始，只对官方失败反馈 Reflect，批次边界 Compile，下一批才可按主题选用 Skill。最后 4 题只消费先前 Skill，不再学习。两组依同一顺序各跑一次，使用相同 `deepseek-flash` 别名、镜像 digest、工具、求解器、官方评分器与预算。Provider 默认抽样，无种子；冻结组先运行，服务端别名可能变化，顺序没有随机交错。

| 条件 | 固定值 |
| --- | --- |
| 解题 | 每题最多 20 轮、300 秒；每次输出最多 4,096 token；shell 最多 60 秒 |
| 官方评分 | `swebench==5.0.2`，每题最多 1,800 秒 |
| Provider | 无内容 transient 请求最多额外重试 2 次；部分响应不重试 |
| Compile | 失败输出最多纠正一次；再次失败则保持原快照并记录拒绝 |
| 容器 | 每题全新、无网络、无宿主挂载；2 CPU、3 GB、512 PID |

主要结果是有效逐题配对的学习组胜出/退步数与官方通过数；最后 4 题单列。必须核验 Skill 的失败来源、批次隔离、快照、提示词注入和官方报告哈希。辅助报告解题与学习 token、时间、停止原因、被拒绝的编译结果和零 Skill 暴露的可能性。学习及纠正调用另耗模型资源，实际成功重试次数当前不持久化；**总计算成本不匹配**。若出现不可恢复基础设施错误，本轮停止并报告不完整，不再继续换样本寻找有利结果。

## 执行入口与哈希

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-corrected-12-2026-11-30 prepare --revision b0dde1093fe417d83b7184254edf8199c1f0dff5 --repo sympy/sympy --offset 50 --limit 12 --batch-size 4 --model deepseek-flash --max-turns 20 --solver-timeout 300 --eval-timeout 1800 --provider-retries 2
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-corrected-12-2026-11-30 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-corrected-12-2026-11-30 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-corrected-12-2026-11-30 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-corrected-12-2026-11-30 --output .tau-evo/swe-corrected-12-2026-11-30/review-summary.json
```

运行协议 hash：grader image `sha256:c2ed967fa3074ff1b716fdf97cb2e8518dd669f13daafb37b19b4a2ddad586f0`；solver `5fd00d4bc0021ee96ded4578bacbebd474795919c182cced4ff6f76804323111`；manifest `8e74d35cc63d676cf3534d51b6b758c0e4f2c8bb6e659cbb098dce29f06dbee1`；learning `0469d951f725a4060c65901b4df365ddfca1a17b6295fbbfc6f849380b87367a`。

原始数据保留在忽略的 `.tau-evo/`；凭据在忽略的 `API_KEY.txt`，只由可信 Linux 驱动容器读取，不进入任务容器或公开报告。本机 Windows 子进程无法访问 Docker named pipe，求解/评分通过带 Docker socket 的可信驱动容器执行。
