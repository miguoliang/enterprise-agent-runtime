# ADR-001 编排引擎选型

- 状态：已采纳
- 日期：2026-12-19

## 背景

企业 Agent 平台需要：多角色协作（Planner → Researcher → Executor → Reviewer）、显式状态、任务依赖、以及可在人工审批或故障后从断点恢复的长任务。候选方案包括 LangGraph（代码级状态机）、Dify 类低代码编排、Temporal 工作流引擎。

## 决策

**以 LangGraph 作为编排内核**，用 SQLite 作为默认 checkpointer（零外部依赖本地运行），生产通过适配器切换 Postgres。人工审批使用 `interrupt()` / `Command(resume=...)`，与检查点共用同一条 thread。

## 理由

| 维度 | LangGraph | Dify 等低代码 | Temporal |
| --- | --- | --- | --- |
| 状态与依赖 | TypedDict/reducer，边与条件一目了然，适合评审与测试 | 画布直观，但策略、RBAC、HITL 难以及版本化进 Git | 工作流可靠，但 LLM 图的细粒度节点与提示版本要另砌一层 |
| 持久化 | Checkpointer 与 interrupt 原生集成，SQLite/Postgres 可插拔 | 平台绑定，二次开发成本高 | 事件历史极强，但运维重量大 |
| 可测性 | 纯 Python，pytest 可直接 `invoke`/`resume` | 多依赖运行时 | Worker 与测试夹具偏重 |
| 组合 | 与 MCP、网关、RAG 同进程组合，延迟可控 | 插件模型受平台约束 | 适合「已编排好的业务工作流」，不适合快速迭代提示 |

低代码适合业务人员改提示与简单工具；Temporal 适合跨系统、以小时/天计的确定性业务 Saga。本仓库的目标是**可审查的 Agent 工程**：图、策略、评测、治理都在代码里。因此选择 LangGraph，并在 HITL 与故障恢复处保持与 Temporal 相同的「检查点 + 重放」心智，而不是把 LLM 节点硬塞进 Temporal Activity。

## 后果

- 团队需要具备 Python 图编排能力，而不是只操作 GUI。
- 超长、跨服务补偿事务仍可在 Executor 之后把「已批准的写操作」投递给 Temporal；本运行时不替代那一层。
- 检查点 schema 随 LangGraph 版本演进，升级需回归 `tests/test_checkpoint_resume.py` 与 `tests/test_hitl.py`。
