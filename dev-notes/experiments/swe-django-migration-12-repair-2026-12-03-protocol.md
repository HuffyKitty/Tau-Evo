# Django migration 对照实验的学习层修复分叉

登记日期：2026-12-03；新实验 ID `10b4756a636c423e93fd1b9fd460d8f4`。本协议在任何**新**模型调用前提交。它是 [12 题原协议](swe-django-migration-12-2026-12-02-protocol.md) 的审计分叉，不是另一轮独立抽样或独立效应检验。

## 分叉原因与已知结果

父实验 `4f4c4549e268404082c160d6197de19e` 的冻结组完成 12/12，官方 9 通过、3 失败、执行无效 0。学习组前三题用空 Skill 完成，官方 2 通过、1 失败；第三题 `django__django-11283` 的 Reflect 输出 `trigger: "duplicate key value violates unique constraint"`，超过最多 4 词的约束。原始回复已缓存，校验器正确拒绝，父实验停在首批且保持原样。此时任何 Skill 尚未编译或被使用。

修复提交 `370250d` 给不合规 Reflect 提案增加一次独立缓存的纠正调用，原回复不被覆写；再次不合规则写拒绝审计并跳过该 lesson。新的 literal 约束还要求 trigger 实际出现于题面。Compile 原有的一次纠正和失败回退规则不变；无效求解继续、排除配对的政策也不变。新增纠正调用计入学习 token。

## 继承边界与冻结输入

分叉复制父实验的固定 `tasks.json`、完整冻结组的求解/评分产物、学习组前三题的求解/评分产物与首批尚未完成的快照。复制前没有 Skill 激活。共 320 个继承文件逐项记录 SHA-256，保存在新实验的 `lineage.json`；其 SHA-256 `c2cb07116c3b09e84051cf80fda91124296d8e771c10950d051485cb2a135682` 固定于新 manifest。报告导出器会逐项复核，继承文件不能在后续运行中改写。父协议文件 SHA-256 `160eaf982ac212aa74ec620ee73fca3acbf5f179099700394f0d81554fbb66e4`。新 manifest 文件 SHA-256 `97c89b71185737e37a1fd86bddf0d18c537e5d1d126e46f671e9a3fe2e73d78d`；任务文件 SHA-256仍为 `59f3c731bd2478654fa23e0679ad8f69b9794cbbc87cea198b82c0c308e88fc2`。

任务、顺序、Django `migration` 题面筛选、`deepseek-flash`、每题 20 轮/300 秒、每次最多 4,096 输出 token、无内容请求最多额外重试 2 次、官方 `swebench==5.0.2` 评分 1,800 秒、镜像 digest、空 Skill 冻结组及批次大小 4 全部沿用父协议。求解器和批次控制器未变，只修改学习层验证/纠正与报告校验。新的首次 `preflight` 将固定实际 solver、controller、learning、manifest 哈希与 grader image ID。

## 判定与限制

继续学习组时先读取前三题已保存的求解结果和第三题原始 Reflect 回复，只对不合规回复调用纠正模型。随后按原顺序完成第 4 至 12 题。有效失败题才进入 Reflect；批次边界 Compile；后续任务按主题选择 Skill。至少一条“已评分失败来源 → 编译快照 → 下一批提示词实际包含 Skill → 同题两组官方判定”链路才算流程闭环。无 Skill 选择或评分未知时如实报告。无效执行、即使官方补丁通过，也从有效配对排除。

因为父实验分数和学习组前三题结果在修复前已知，而且冻结组被复用，任何胜出/退步只作探索性流程记录，不作为 RSI 收益证据。不得把父实验与本分叉相加为两次试验，也不得用这 12 题声明统计显著性或总成本匹配。后续若要测效应，需要新样本、事先固定的学习层和成本匹配设计。

```bash
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-repair-2026-12-03 preflight
uv run --extra benchmark tau-evo-swe --experiment .tau-evo/swe-django-migration-12-repair-2026-12-03 run --arm evolving --api-key-file API_KEY.txt
uv run python scripts/report_evo_experiment.py --experiment .tau-evo/swe-django-migration-12-repair-2026-12-03 --output .tau-evo/swe-django-migration-12-repair-2026-12-03/review-summary.json
```

原始和新实验目录都在忽略的 `.tau-evo/` 内；凭据仍只由可信驱动读取，不进入任务容器。分叉的首个新模型调用前，代码与本协议需先合入仓库。若 scorer 基础设施出错，只允许沿用原补丁进行评分恢复；不重放已执行的求解任务。
