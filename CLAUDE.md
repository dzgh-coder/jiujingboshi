# CLAUDE.md — 酒经博士 (Jiujingboshi)

## 项目概述

酒经博士是一个基于 LangChain 的工业级 RAG 系统，提供全品类酒类知识科普服务（白酒、葡萄酒、啤酒、威士忌、清酒、烈酒）。用户通过 Vue 3 Web 对话界面提问，系统从知识库检索相关内容并结合大模型生成专业回答。支持多模态图像识别（酒标、酒厂、酿造工具等）、多轮对话、知识贡献与审核流程。

## 技术栈

| 层级 | 技术 |
|------|------|
| **前端** | Vue 3 + TypeScript + Vite + Pinia + Vue Router |
| **后端** | FastAPI (Python 3.11.14) |
| **RAG 框架** | LangChain + LCEL |
| **Chat 模型** | DeepSeek-V3 (langchain_deepsek) |
| **Embedding** | Qwen text-embedding-v3 (DashScopeEmbeddings / Tongyi) |
| **Vision** | Qwen-VL-Max (via DashScope OpenAI-compatible endpoint) |
| **向量+全文检索** | Elasticsearch 8.x (dense_vector kNN + BM25 + RRF 融合) |
| **ReRanker** | BGE-Reranker-v2-m3 (本地 HTTP 服务, FlagEmbedding) |
| **关系数据库** | PostgreSQL 16 + SQLAlchemy 2.0 (async) + Alembic |
| **缓存/Broker** | Redis 7 (FAQ 语义缓存 + Celery Broker) |
| **异步任务** | Celery |
| **OCR** | PaddleOCR + PP-Structure (扫描件 PDF) |
| **PDF 解析** | Unstructured (电子 PDF, hi_res + layout_detection) |
| **部署** | Docker Compose |

## Conda 环境

- **环境名**: `dev`
- **路径**: `D:\anaconda\envs\dev`
- **Python**: 3.11.14
- **所有 Python 命令前缀**: `conda run -n dev python`
- **所有 pip 命令前缀**: `conda run -n dev pip`

## 项目结构

```
e:\my_personal_program\jiujingboshi\
├── .env                    # 环境变量 (API Keys, DB URLs)
├── .env.example            # 环境变量模板
├── docker-compose.yml      # 8 个服务编排
├── requirements.txt        # Python 依赖
├── alembic.ini             # 数据库迁移配置 (在 backend/ 下)
│
├── backend/                # Python 后端
│   ├── main.py             # FastAPI 入口 (lifespan, CORS, /health)
│   ├── core/
│   │   ├── config.py       # Settings (pydantic-settings, @lru_cache)
│   │   ├── security.py     # JWT, hash_password, get_current_user/admin
│   │   ├── dependencies.py # get_db, get_es, get_redis
│   │   └── es_setup.py     # ES 索引创建 (chunks + documents)
│   ├── db/
│   │   ├── base.py         # SQLAlchemy DeclarativeBase
│   │   └── session.py      # async engine + get_db generator
│   ├── models/             # 10 个 ORM 模型
│   ├── schemas/            # Pydantic 请求/响应 (auth, chat, contribution, knowledge, audit, scrape, analytics)
│   ├── api/
│   │   ├── router.py       # 顶层 APIRouter, 挂载 public + admin
│   │   ├── public/         # auth, chat, knowledge, contribution 路由
│   │   └── admin/          # knowledge, scrape, audit, analytics 路由
│   ├── pipelines/
│   │   ├── query/          # RAG 问答: FAQ→Rewrite→Hybrid→Rerank→Generate→Post-process
│   │   ├── ingest/         # 文档入库: Load→Parse→Clean→Structure→Chunk→Enrich→Embed→Index
│   │   └── vision/         # 视觉识别: SceneClassify→Qwen-VL→KnowledgeAssociate
│   ├── services/           # 业务服务层 (被 API 路由调用)
│   ├── workers/            # Celery (celery_app, scrape_tasks, audit_tasks)
│   └── seed_data/          # 预置知识 (4 篇 MD) + scrapers/ (3 个爬虫)
│
├── tests/
│   ├── unit/               # 单元测试 (131 passed)
│   ├── integration/        # 集成测试 (FastAPI TestClient)
│   └── quality/            # RAGAS 质量评估 + testset.json (50 条 QA)
│
├── frontend/               # Vue 3 + TypeScript
│   └── src/
│       ├── pages/public/   # ChatPage, ContributePage, MyContributionsPage, Login, Register
│       ├── pages/admin/    # KnowledgePage, ScrapePage, AuditPage, AnalyticsPage, AgentsPlaceholder
│       ├── components/chat/ # ChatContainer, MessageBubble, CitationCard, ImageUploader, TypingIndicator
│       ├── components/agent/ # AgentSelector, AgentContextPanel, registry.ts
│       ├── components/shared/ # NavBar, CategoryTree, StatusBadge, Pagination
│       ├── stores/         # authStore, chatStore, adminStore (Pinia)
│       ├── api/            # client.ts (Axios+JWT), auth, chat (SSE), contribution, knowledge, admin
│       └── types/          # chat, contribution, knowledge, admin (TypeScript interfaces)
│
├── docker/
│   ├── Dockerfile.backend
│   ├── Dockerfile.worker
│   ├── Dockerfile.reranker
│   ├── Dockerfile.frontend # Node build → Nginx serve
│   ├── nginx.conf          # 反向代理 /api → FastAPI, SSE buffering off
│   └── serve_reranker.py   # BGE-Reranker HTTP 服务
│
└── docs/superpowers/
    ├── specs/2026-07-23-jiujingboshi-design.md   # 设计文档
    └── plans/2026-07-23-jiujingboshi-plan.md     # 实现计划 (39 tasks)
```

## 核心架构决策

1. **模块化单体**: 代码按领域模块化划分，Celery 异步处理耗时任务，后续可平滑拆分为微服务
2. **混合检索**: ES 单引擎承载 dense (kNN) + sparse (BM25) + RRF 融合，不用 Chroma
3. **智能分块 + 上下文注入**: TemplateContextEnricher (规则模板) 默认，LLMContextEnricher 备用 (按文档结构评分路由)
4. **FAQ 语义缓存**: Redis 向量搜索 (>0.95 命中跳过完整 RAG)
5. **审核流程**: 用户贡献/网页抓取 → contributions 表 (pending) → LLM 自动初筛 → 管理端人工确认 → ES 入库
6. **多轮对话**: ConversationBufferWindowMemory (5 轮) + Query Rewrite
7. **健康饮酒提醒**: 连续 3 次高度酒查询或含"喝醉/醉酒"关键词触发
8. **Agent 插槽**: 前端预留 Agent 注册中心 + 路由占位，后续新增 Agent 只需注册配置对象

## 模型选型

| 环节 | 模型 | 调用方式 |
|------|------|------|
| Embedding | Qwen text-embedding-v3 (1024d) | `DashScopeEmbeddings` (langchain_community) |
| Chat 生成 | DeepSeek-V3 | `ChatDeepSeek` (langchain_deepsek) |
| Vision 识别 | Qwen-VL-Max | `ChatOpenAI` → DashScope compatible endpoint |
| ReRanker | BGE-Reranker-v2-m3 | 本地 HTTP 服务 (FlagEmbedding) |
| OCR | PaddleOCR + PP-Structure | 本地 Python 库 (延迟导入) |

## 启动方式

```bash
# 1. 填写 API Keys
#    编辑 .env: DEEPSEEK_API_KEY, QWEN_API_KEY

# 2. 启动基础设施
docker-compose up -d postgres redis elasticsearch

# 3. 启动后端
conda run -n dev python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload

# 4. 启动前端
cd frontend && npm run dev

# 5. 运行测试
conda run -n dev python -m pytest tests/unit/ -v
```

## Git 状态 (暂停时)

- **分支**: main
- **Commits**: 22
- **所有任务已完成 (1-39)**: 131 单元测试通过, 前端 build 成功
- **最后 commit**: `bf11ea1` — Docker frontend + nginx + 集成测试 + RAGAS
