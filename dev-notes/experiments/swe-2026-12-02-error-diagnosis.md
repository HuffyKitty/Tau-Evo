# Tau-Evo 失败链路排查（2026-12-02）

本记录补充 [11 月 30 日四轮对照实验结果](swe-2026-11-30-outcome.md)。诊断请求不属于冻结实验，也不计入 RSI 效果对照。

## 已确认的中断原因

| 轮次 | 原始证据 | 结论 |
| --- | --- | --- |
| 16 题首轮、12 题替代轮 | 末条 Assistant 消息内容为空，`provider_error` 仅含 `attempts: 1`；耗时约 2.8 秒 | 命中 Provider 的传输异常处理分支。旧日志未保存异常子类型，不能定位到 TLS、连接重置或读错误中的某一种。 |
| 12 题传输重试轮 | `17630` 的 Reflect lesson 已保存；Compile 输出 `scope: "symbolic zero matrices"` | 编译结果不符合 `scope` 的 `topic/general` 枚举，验证器拒绝激活，首批未完成。后续提交加入独立的纠正调用和失败时保持原快照；不更改旧实验。 |
| 12 题 Compile 修正轮 | `19254` 的末条 Assistant 消息内容为空，`provider_error` 仅含 `attempts: 3`；耗时 14.6 秒 | 两次重试后仍发生传输异常，求解执行无效。此时间短于每次请求的 90 秒超时，但缺少异常子类型，无法进一步归因。 |

三次 Provider 失败都发生在模型调用阶段，与官方评分器、任务 Docker 镜像拉取和 Skill 选择不是同一故障。批次调度对执行无效的题立即停止，不自动重放已有副作用的任务；因此首轮没进入 Compile，替代轮与修正轮没进入学习组。传输重试轮则停在 Compile 校验。四轮均无后续任务实际使用 Skill。

## 独立检查

使用同一凭据和 `https://api.deepseek.com`，主机上的 5 次流式调用，以及验证 Docker 环境中的 20 次调用，都返回 HTTP 200、正常结束标记且没有流内错误。Docker 样本为 3 次短输入和 17 次约 4 万字符的重复文本输入；每次最多 256 输出 token。`/models` 两处都返回 200 并列出 `deepseek-flash`。记录保存在被 Git 忽略的 `.tau-evo/diagnostics-2026-12-02/`，不含凭据、提示词正文或模型回复。

这些检查排除了当前固定的密钥、模型名或端点配置错误。样本和请求形态不足以估计原实验中多轮、长上下文、工具调用时的间歇性断流概率；也不能反推旧日志中缺失的异常类型。

## 排查中发现的另一处缺陷

DeepSeek [Chat Completions 文档](https://api-docs.deepseek.com/api/create-chat-completion/)定义正常流以 `[DONE]` 结束；其[流内错误说明](https://api-docs.deepseek.com/guides/web_tools/)还展示 HTTP 200 流可能以带 `error`、空 `choices` 的错误块结束，且不发送 `[DONE]`。原 Tau 解析器忽略空 `choices`，随后把流末尾当作正常完成。MockTransport 回归先复现了“无内容”和“已有部分内容”两种误判，修复后均产生 `AssistantErrorEvent`，Provider 专项测试 94 项通过。

这处缺陷不解释旧三次 `provider_error`：它们已命中传输异常处理分支。修复用于避免未来把服务端流内错误计为正常求解。此前合入的终端诊断改动也会在新运行中记录传输异常的 `error_type`；旧审计不可补写。

## 后续实验边界

如重新预注册对照实验，应先在实验实际请求形态下监测异常类型、重试次数和中断率，并保留无效执行及官方评分分离的规则。旧四轮不得修改或接续为有效配对。
