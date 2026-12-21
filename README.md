# Enterprise Agent Runtime

[![CI](https://github.com/miguoliang/enterprise-agent-runtime/actions/workflows/ci.yml/badge.svg)](https://github.com/miguoliang/enterprise-agent-runtime/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

生产级企业 AI Agent 平台参考实现：多 Agent 编排与持久化执行、MCP 工具与安全合规、混合检索与自动评测、模型网关与成本治理、可运行的 FastAPI / CLI。

默认 **离线 Mock 模式**，无需任何 API Key。

## 系统架构

```mermaid
flowchart TB
  subgraph Clients
    CLI[CLI Demo]
    API[FastAPI]
  end

  subgraph Orch["LangGraph 编排"]
    P[Planner]
    R[Researcher]
    E[Executor]
    H[HITL interrupt]
    V[Reviewer]
    P --> R --> E --> H --> V
    CK[(SQLite / Postgres Checkpoints)]
    H -.resume.-> CK
  end

  subgraph Tools["MCP Tooling"]
    REG[Tool Registry + RBAC]
    ERP[ERP / CRM / Ticketing]
    REG --> ERP
  end

  subgraph RAG["Hybrid RAG"]
    BM25[BM25]
    VEC[Vector / Milvus adapter]
    RRF[RRF]
    RR[Rerank / BGE adapter]
    BM25 --> RRF
    VEC --> RRF --> RR
  end

  subgraph GW["Model Gateway"]
    MOCK[Mock Provider]
    LLM[OpenAI / Anthropic / vLLM]
    GOV[Budget · Cache · RateLimit · CircuitBreaker]
    MOCK --> GOV
    LLM --> GOV
  end

  subgraph Obs["Observability"]
    OTEL[OpenTelemetry]
    LF[Langfuse hook]
    AUD[PII-redacted Audit]
  end

  CLI --> API
  API --> Orch
  R --> RAG
  E --> REG
  P --> GW
  R --> GW
  E --> GW
  V --> GW
  Orch --> CK
  Orch --> OTEL
  REG --> AUD
  GW --> OTEL
  GW --> LF
```

## 工程要点

1. **编排**：Planner → Researcher → Executor → Reviewer；高风险写在 `approval_gate` 调用 LangGraph `interrupt()`，检查点可跨进程恢复。
2. **MCP + 安全**：工具注册、RBAC 最小权限、HITL、输入输出过滤、PII 脱敏审计。
3. **检索**：BM25 + 向量 + RRF + Rerank；Milvus / BGE 为可插拔适配器，测试走内存后端。
4. **网关**：LiteLLM 兼容抽象；Token 预算、缓存、限流、熔断回退、Prompt 版本回滚。
5. **可运行**：`scripts/run_demo.py` 零依赖演示全链路；`pytest` 覆盖五大支柱。

## 快速开始

### 离线 Mock（推荐）

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # 默认 EAR_MOCK_MODE=true

python scripts/run_demo.py
python scripts/run_eval.py --out reports
pytest -q
```

一次实际本地运行（demo 全链路 + 评测 MRR **0.917 → 1.000** + **32 passed**）：

![Offline mock demo, hybrid RAG eval (MRR 0.917 to 1.000), and 32 passing tests](docs/assets/offline-run.png)

启动 API：

```bash
uvicorn enterprise_agent_runtime.app:app --port 8000
# POST /v1/tasks
# GET  /v1/tasks/{id}
# POST /v1/tasks/{id}/approvals/{approval_id}
# GET  /v1/audit
# GET  /v1/metrics
```

### 真实 LLM / Docker

```bash
# 云端 OpenAI 兼容接口
export EAR_MOCK_MODE=false
export EAR_LLM_PROVIDER=openai
export EAR_LLM_MODEL=openai/gpt-4o-mini
export EAR_OPENAI_API_KEY=sk-...

# 或私有 vLLM
export EAR_LLM_PROVIDER=vllm
export EAR_LLM_MODEL=vllm/qwen2.5-14b-instruct
export EAR_VLLM_BASE_URL=http://localhost:8001/v1

docker compose up --build           # API + SQLite
docker compose --profile full up    # + Postgres
docker compose --profile otel up    # + Jaeger OTLP
docker compose --profile milvus up  # + Milvus
```

将 `EAR_CHECKPOINT_BACKEND=postgres` 并设置 `EAR_POSTGRES_DSN` 即可切换生产检查点。

## Demo 在做什么

1. Planner 拆解「查 ACME + 检索 POL-PROC-004 + 创建 50 台 ThinkPad PO」。
2. Researcher 走混合检索，引用采购阈值（¥100,000）与白名单。
3. Executor 调用 `crm.get_account`（读），对 `erp.create_po`（高风险写）**中断等待审批**。
4. 检查点写入 SQLite；批准后从断点恢复并落库。
5. 打印脱敏审计与 Token 预算。

样本输出（Mock，结构稳定、措辞可能随版本微调）：

```
=== task after first run (expect awaiting_approval) ===
{
  "status": "awaiting_approval",
  "pending_action": {"tool": "erp.create_po", "arguments": {"qty": 50, ...}}
}

Human-in-the-loop: approving ...
=== task after resume ===
{
  "status": "completed",
  "review": {"verdict": "pass"}
}
```

## 评测说明

`python scripts/run_eval.py` 在本仓库 `data/eval`（6 条样本问句、6 篇知识文档）上的一次实际运行结果如下。**这不是第三方公开榜单**，换切块或嵌入后请重新跑脚本。

| 管线 | Recall@4 | MRR | Faithfulness | Relevancy |
| --- | ---: | ---: | ---: | ---: |
| `vector_only` | 1.000 | 0.917 | 0.985 | 1.000 |
| `hybrid_rerank` | 1.000 | **1.000** | 0.974 | 1.000 |

在该样本集上，混合检索 + Rerank 把 MRR 从 0.917 提升到 1.000（标识符/政策编号类问句排序更好）。faithfulness / relevancy 为基于上下文重叠的启发式实现，用于回归而非宣称等同官方 Ragas 论文数字。

## 项目结构

```
src/enterprise_agent_runtime/
  agents/          LangGraph 状态机与节点
  checkpointing/   SQLite / Postgres / Memory
  mcp/             工具协议、RBAC、HITL、样例 ERP/CRM
  safety/          PII、内容过滤、审计
  rag/             BM25、向量、RRF、Rerank、适配器
  eval/            Ragas 风格评测
  gateway/         模型网关与治理
  observability/   OTEL + Langfuse hook
  api/             FastAPI 路由
docs/adr/          架构决策记录（中文）
```

## ADR

- [ADR-001 编排引擎选型](docs/adr/ADR-001-agent-orchestration.md)
- [ADR-002 模型部署与网关选型](docs/adr/ADR-002-model-serving-and-gateway.md)
- [ADR-003 企业检索架构选型](docs/adr/ADR-003-retrieval-and-evaluation.md)
