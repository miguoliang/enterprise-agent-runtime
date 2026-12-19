# ADR-002 模型部署与网关选型

- 状态：已采纳
- 日期：2026-12-19

## 背景

企业同时面临：研发阶段要离线可测、生产要控成本与数据出境、部分场景要低延迟私有化推理。直接把 OpenAI/Anthropic SDK 散落在 Agent 节点中，无法统一做预算、缓存、熔断与提示版本回滚。

## 决策

引入 **LiteLLM 兼容的统一 Model Gateway**：

- Provider 抽象：`mock`（默认离线）、OpenAI 兼容（含 vLLM）、Anthropic、可选 LiteLLM 适配。
- 治理：按任务/租户 Token 预算、路由缓存、QPS 限流、熔断 + 回退模型、Prompt/模型版本注册与 rollback。
- 观测：OpenTelemetry span（`llm.complete`），可选 Langfuse hook。

部署形态是**混合**：开发与 CI 走 Mock；生产默认可走云端 API；对敏感租户或高 QPS 批处理走 vLLM 私有化（同一 OpenAI 兼容协议）。

## 权衡

- **云端 API**：上线快、模型新，但有数据出境、单价高、限流不可控。适合低敏感、突发流量。
- **vLLM 私有化**：数据不出域，可用量化（AWQ/GPTQ/FP8）换显存与吞吐；代价是运维、批处理调度、以及量化带来的质量回归，必须用本仓库评测集把关，而不是引用外部榜单。
- **量化**：降低延迟与成本，但 faithfulness 可能下降。网关侧用 Prompt 版本绑定「模型+量化档」，回滚是一等公民。
- **Mock**：契约测试与 Demo 的基线，不冒充真实模型质量。

不在节点内直连厂商 SDK，是为了让熔断回退、缓存命中、预算拒绝发生在同一层，审计日志只记录脱敏后的 I/O。

## 后果

- 新模型 = 新 provider 或新 `model` 前缀，而不是改四个 Agent 节点。
- 真实质量评估必须在目标模型上重跑 `scripts/run_eval.py`；README 中的数字只标注「样本集」。
- vLLM 与 GPU 不进入默认 `docker compose up`，以免把参考实现绑死在加速器上。
