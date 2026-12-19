# ADR-003 企业检索架构选型

- 状态：已采纳
- 日期：2026-12-19

## 背景

企业知识以政策编号、SKU、SLA 时限等**精确标识符**为主，同时存在「如何买笔记本」这类语义问法。纯向量检索会在编号类问题上丢失；纯 BM25 对改写问句召回不足。GraphRAG 能表达实体关系，但构建与维护成本高，且不是所有语料都有稳定图谱。

## 决策

采用 **BM25 + 向量 + Reciprocal Rank Fusion + Rerank** 的混合管线：

- 默认向量后端为内存哈希嵌入，保证 pytest 与 Demo 零外部服务。
- 生产可切换 Milvus；Rerank 可切换 BGE Cross-Encoder，本地回退为可解释的重叠/短语/余弦混合。
- 用本仓库 `data/eval` 做 Ragas 风格闭环：Recall@K、MRR、faithfulness、relevancy，对比 **vector-only vs hybrid+rerank**，输出 Markdown/JSON。

## GraphRAG 的适用边界

| 适合混合检索 + Rerank | 适合 GraphRAG / 知识图谱 |
| --- | --- |
| 政策、手册、SLA、SKU 目录、FAQ | 多跳组织关系、股权/权限传导、事故根因跨系统实体 |
| 问句能被词项或近义改写命中 | 必须沿边推理（A 的供应商的母公司的合规条款） |
| 语料更新频繁、切块即可 | 有稳定实体对齐与关系抽取预算 |

本参考实现选择混合检索，是因为样本语料与企业 Copilot 的第一批需求（政策/资产/工单）都属于左列。若后续出现多跳合规推理，应在 Researcher 之后加图谱工具，而不是替换第一段召回。

## 评测闭环

- 禁止把外部公开榜单数字写进文档冒充本系统效果。
- 每次改切块、嵌入、RRF `k`、Rerank 权重，必须跑 `python scripts/run_eval.py`。
- faithfulness / relevancy 在离线模式用启发式实现（基于上下文重叠），用于回归而非宣称「等同官方 Ragas 论文数字」。

## 后果

- 标识符类查询应看到 hybrid 不低于 vector-only 的 Recall/MRR（以样本集为准）。
- Milvus/BGE 仅作为适配器存在，缺依赖时自动回退，避免 Demo 无法启动。
