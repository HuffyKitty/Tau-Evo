# Tau-Evo Django migration 题配对实验预注册

登记日期：2026-12-02。实验 ID：`4f4c4549e268404082c160d6197de19e`。本协议在任何本轮模型求解和官方评分前提交；参照[此前中断诊断](swe-2026-12-02-error-diagnosis.md)，不修改或合并旧四轮结果。

## 问题与判定

本轮检验 Tau + DeepSeek 能否完整执行“官方失败 → Reflect → Compile → 下一批实际选择并注入 Skill → 两组同题官方评分”。至少一条经验证的跨批次 Skill 使用及其有效配对评分，才算管线闭环。若 Skill 从未被选择、评分基础设施出错，或样本中无有效的 Skill 使用配对，则明确报告未闭环。本轮 12 题只用于流程与方向检查，不用于宣称 RSI 提升。

主结果是有效配对中，学习组相对冻结组的通过转变与退步数；单列实际使用 Skill 的配对及最后 4 题。报告每组官方通过、无效执行、求解 token/时间、学习 token、编译拒绝、激活快照、Skill 证据来源和提示词注入哈希。无效执行即使补丁获官方通过也不得计入有效配对。没有跨批次 Skill 暴露时不解释首批分数差。

## 冻结样本

数据集 `SWE-bench/SWE-bench_Lite` revision `b0dde1093fe417d83b7184254edf8199c1f0dff5`。只看题面、不看求解结果：在 `django/django` 中筛出题面包含独立单词 `migration` 的题目，按 instance ID 字典序取前 12 题。此规则使主题可能跨批次复用，但样本只代表所选主题。任务文件 SHA-256：`59f3c731bd2478654fa23e0679ad8f69b9794cbbc87cea198b82c0c308e88fc2`；manifest 文件 SHA-256：`4f57e884b02a78ac61beaf7f61054bc432e98054b31e94a869df72136430f99f`。

| 批次 | 固定任务 ID（均带 `django__django-` 前缀） |
| --- | --- |
| 0 | 10924、11039、11283、11815 |
| 1 | 11910、12708、13265、14580 |
| 2 | 14997、15252、15738、15996 |

冻结组一直用空 Skill；学习组从空 Skill 开始，仅从执行有效且官方失败的题提炼 lesson，在批次边界 Compile，下一批按字面主题触发。最后一批只消费先前 Skill。两组按上述同一顺序各尝试一次；不重跑已完成或执行无效的模型任务。冻结组先跑，模型抽样使用 Provider 默认值且无种子，顺序效应和服务端别名变化是限制。

## 固定运行政策

| 项目 | 本轮固定值 |
| --- | --- |
| 模型 | `deepseek-flash`，同一 Provider 配置；两组每次请求最多 4,096 输出 token |
| 求解 | 每题最多 20 轮、300 秒；单次 Provider 请求超时 90 秒；Shell 最多 60 秒 |
| 传输重试 | 仅无内容的 transient 请求最多额外 2 次；已有输出的断流不重放 |
| 官方评分 | `swebench==5.0.2`，每题最多 1,800 秒；先用 reference patch 做官方预检 |
| 无效执行 | 评分后保留、标记并继续下题；不 Reflect、不进入有效配对；评分状态未知仍停机 |
| Compile | 非法输出最多一次独立缓存的纠正；仍非法则保留旧快照并记录拒绝 |
| 容器 | 每题全新、无网络、无宿主挂载；2 CPU、3 GB、512 PID；两组复用相同镜像 digest |

研究代码来自提交 `fc5d839` 及其合入 PR；首次官方预检会把实际 solver、controller、learning、manifest 哈希与 grader image ID 写入 `protocol.json`，之后两组不得改变。原始结果保存在忽略的 `.tau-evo/swe-django-migration-12-2026-12-02/`。凭据只由可信驱动读取 `API_KEY.txt`，不进入任务容器、提示词或公开报告。

## 执行与停止规则

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-2026-12-02 prepare --revision b0dde1093fe417d83b7184254edf8199c1f0dff5 --repo django/django --issue-keyword migration --offset 0 --limit 12 --batch-size 4 --model deepseek-flash --max-turns 20 --solver-timeout 300 --eval-timeout 1800 --provider-retries 2 --continue-invalid-executions
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-2026-12-02 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-2026-12-02 run --arm frozen --api-key-file API_KEY.txt
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-2026-12-02 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-django-migration-12-2026-12-02 --output .tau-evo/swe-django-migration-12-2026-12-02/review-summary.json
```

若官方评分基础设施未知，保留原模型补丁并仅用既有 rescore 机制校准；若不可恢复，则报告本轮未完成。若最终无 Skill 暴露，保留零结果，不再换样本寻找有利分数。任何输赢分析只在完成、执行有效、同题且官方有判定的配对内进行；学习额外成本单列，不能称总预算匹配。
