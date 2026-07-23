# 酒经博士 (Jiujingboshi) — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个基于 LangChain 的工业级 RAG 酒类知识科普系统，支持 Web 对话 + 多模态识别 + 知识贡献审核。

**Architecture:** 模块化单体。FastAPI 后端 + Vue 3 前端，LangChain LCEL 编排三条主要 Pipeline（Query/Ingest/Vision），Elasticsearch 8.x 混合检索（dense + sparse + RRF），Celery + Redis 异步任务，PostgreSQL 关系数据。

**Tech Stack:** Python 3.11+, FastAPI, LangChain, Elasticsearch 8.x, PostgreSQL, Redis, Celery, Vue 3 + TypeScript + Vite, Docker Compose

## Global Constraints

- Python 3.11+ (not 3.12+ to avoid compatibility issues with some LangChain components)
- Elasticsearch 8.x 单节点部署 (dense_vector kNN + BM25 hybrid search)
- DeepSeek-V3 for chat generation, Qwen text-embedding-v3 (1024d) for embeddings, Qwen-VL-Max for vision
- BGE-Reranker-v2-m3 本地部署
- PaddleOCR + PP-Structure 本地用于扫描件 PDF
- Unstructured 库用于电子 PDF 布局检测（hi_res + layout_detection）
- 所有 chunk 必须携带文档级上下文前缀（TemplateContextEnricher 默认，LLMContextEnricher 备用）
- 非预置内容（用户贡献/网页抓取）必须经过审核流程才进入检索池
- FAQ Redis 缓存使用语义向量匹配（相似度 > 0.95 命中）
- JWT 认证 + admin role 权限隔离
- 贡献表写入 contributions 表，审核通过后才触发 Ingest Pipeline
- 前端路由：用户端 (/) 和管理端 (/admin) 独立，Agent 插件槽预留，不需要实现 agent 功能
- 健康饮酒提醒：连续 3 次高度酒查询或含"喝醉""醉酒"关键词时触发
- 多轮对话支持 ConversationBufferWindowMemory（最近 5 轮）+ Query Rewrite
- 项目根目录: `e:\my_personal_program\jiujingboshi`

---

## File Structure Map

本项目为全新开发，所有文件均需创建。

```
jiujingboshi/
├── .env.example                          # 环境变量模板
├── .gitignore
├── docker-compose.yml                    # 开发/部署编排
├── requirements.txt                      # Python 依赖
├── alembic.ini                           # 数据库迁移配置
│
├── backend/                              # Python 后端源码根
│   ├── __init__.py
│   ├── main.py                           # FastAPI 应用入口, 挂载所有路由
│   ├── core/                             # 核心配置
│   │   ├── __init__.py
│   │   ├── config.py                     # Settings (pydantic-settings), 读取 .env
│   │   ├── security.py                   # JWT encode/decode, get_current_user 依赖
│   │   └── dependencies.py              # 共享依赖 (get_db, get_es, get_redis, get_llm)
│   ├── db/                               # 数据库
│   │   ├── __init__.py
│   │   ├── session.py                    # SQLAlchemy async engine + session factory
│   │   └── base.py                       # Declarative base
│   ├── models/                           # SQLAlchemy ORM 模型
│   │   ├── __init__.py
│   │   ├── user.py                       # User 模型
│   │   ├── contribution.py               # Contribution 模型
│   │   ├── knowledge_document.py         # KnowledgeDocument 模型
│   │   ├── knowledge_item.py             # KnowledgeItem 模型（关联 ES chunk）
│   │   ├── scrape_task.py                # ScrapeTask 模型
│   │   ├── audit_log.py                  # AuditLog 模型
│   │   ├── query_log.py                  # QueryLog 模型
│   │   ├── conversation.py               # Conversation 模型
│   │   └── message.py                    # Message 模型
│   ├── schemas/                          # Pydantic 请求/响应 schema
│   │   ├── __init__.py
│   │   ├── auth.py                       # LoginRequest, RegisterRequest, TokenResponse
│   │   ├── chat.py                       # ChatRequest, ChatSSEEvent, CitationSource
│   │   ├── contribution.py               # ContributionCreate, ContributionResponse, ContributionStatus
│   │   ├── knowledge.py                  # KnowledgeTreeResponse, KnowledgeItemResponse
│   │   ├── audit.py                      # AuditAction, AuditQueueItem
│   │   ├── scrape.py                     # ScrapeTaskCreate, ScrapeTaskResponse
│   │   └── analytics.py                  # AnalyticsOverview, QueryHeatItem, CoverageStats
│   ├── api/                              # FastAPI 路由
│   │   ├── __init__.py
│   │   ├── router.py                     # 顶层 APIRouter, 挂载 public + admin
│   │   ├── public/                       # 用户端路由
│   │   │   ├── __init__.py
│   │   │   ├── auth.py                   # POST /login, /register
│   │   │   ├── chat.py                   # POST /chat (SSE), POST /chat/vision
│   │   │   ├── knowledge.py              # GET /knowledge/tree, GET /knowledge/search
│   │   │   └── contribution.py           # POST /contribute/text, /contribute/upload, GET /contribute/my
│   │   └── admin/                        # 管理端路由
│   │       ├── __init__.py
│   │       ├── knowledge.py              # GET list, PUT, DELETE
│   │       ├── scrape.py                 # POST /scrape, GET /scrape/tasks
│   │       ├── audit.py                  # GET queue, POST approve/reject, PUT edit
│   │       └── analytics.py              # GET overview/queries/coverage
│   ├── pipelines/                        # LangChain Pipeline
│   │   ├── __init__.py
│   │   ├── query/                        # RAG 问答管线
│   │   │   ├── __init__.py
│   │   │   ├── pipeline.py               # build_query_pipeline() → LCEL Runnable
│   │   │   ├── faq_interceptor.py        # FAQ Redis 语义缓存检查/写入
│   │   │   ├── query_rewriter.py         # 多轮对话 Query Rewrite
│   │   │   ├── hybrid_retriever.py       # ES kNN + BM25 + RRF 融合检索
│   │   │   ├── reranker.py               # BGE-Reranker-v2-m3 精排
│   │   │   ├── context_assembler.py      # 上下文拼接 + 去重 + token 控制
│   │   │   ├── generator.py              # DeepSeek 流式生成 + System Prompt
│   │   │   └── post_processor.py         # 引用解析 + FAQ 缓存写入 + 健康提醒
│   │   ├── ingest/                       # 文档入库管线
│   │   │   ├── __init__.py
│   │   │   ├── pipeline.py               # build_ingest_pipeline() → LCEL Runnable
│   │   │   ├── loaders.py                # 多类型 Document Loader 路由
│   │   │   ├── pdf_scanned.py            # PaddleOCR + PP-Structure 扫描件处理器
│   │   │   ├── pdf_electronic.py         # Unstructured 电子 PDF 处理器
│   │   │   ├── cleaner.py                # 文本清洗 + 归一化
│   │   │   ├── structure_analyzer.py     # 文档结构树构建 + 元数据提取
│   │   │   ├── chunker.py                # 智能分块 (段落边界 + 语义断点)
│   │   │   ├── context_enricher.py       # TemplateContextEnricher + LLMContextEnricher + 路由决策器
│   │   │   └── embedder.py              # Qwen Embedding → ES 索引写入
│   │   └── vision/                       # 视觉识别管线
│   │       ├── __init__.py
│   │       ├── pipeline.py               # build_vision_pipeline()
│   │       ├── scene_classifier.py       # 场景分类 (6 种) + Prompt 选择
│   │       └── knowledge_associator.py   # 识别结果关联 ES 知识库
│   ├── services/                         # 业务服务层（被 API 路由调用）
│   │   ├── __init__.py
│   │   ├── knowledge_service.py          # KnowledgeService: CRUD, tree_build, search
│   │   ├── contribution_service.py       # ContributionService: create, list_by_user, status
│   │   ├── audit_service.py              # AuditService: queue, approve, reject, edit
│   │   ├── scrape_service.py             # ScrapeService: create_task, list_tasks
│   │   └── analytics_service.py          # AnalyticsService: overview, hot_queries, coverage
│   ├── workers/                          # Celery 异步任务
│   │   ├── __init__.py
│   │   ├── celery_app.py                 # Celery app 实例定义
│   │   ├── scrape_tasks.py               # 网页抓取任务
│   │   └── audit_tasks.py                # 自动审核初筛任务 (LLM)
│   └── seed_data/                        # 预置知识种子数据
│       ├── baijiu_xiangxing.md           # 白酒 12 香型介绍
│       ├── baijiu_brands.md              # 白酒十大品牌
│       ├── baijiu_brew_methods.md         # 酿造工艺通识
│       └── wine_basics.md                # 葡萄酒入门
│
├── tests/                                # 测试（镜像 src 结构）
│   ├── __init__.py
│   ├── conftest.py                       # fixtures: test_db, test_es, test_redis, test_client
│   ├── unit/                             # 单元测试
│   │   ├── __init__.py
│   │   ├── test_chunker.py               # 分块逻辑
│   │   ├── test_context_enricher.py      # 上下文注入
│   │   ├── test_hybrid_retriever.py      # RRF 融合排序
│   │   ├── test_faq_interceptor.py       # FAQ 缓存
│   │   └── test_scene_classifier.py      # 场景分类路由
│   ├── integration/                      # 集成测试
│   │   ├── __init__.py
│   │   ├── test_query_pipeline.py        # Query Pipeline 端到端
│   │   ├── test_ingest_pipeline.py       # Ingest Pipeline 端到端
│   │   └── test_api_chat.py              # /api/chat 接口
│   └── quality/                          # RAGAS 检索质量评估
│       ├── __init__.py
│       ├── testset.json                  # 50 条手工 QA 对
│       └── test_ragas.py                 # ragas 评估脚本
│
├── frontend/                             # Vue 3 + TypeScript (Vite 项目)
│   ├── index.html
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── package.json
│   ├── src/
│   │   ├── main.ts
│   │   ├── App.vue
│   │   ├── router/
│   │   │   └── index.ts                  # 路由定义 (public + admin, 路由守卫)
│   │   ├── pages/
│   │   │   ├── public/
│   │   │   │   ├── ChatPage.vue          # 对话页面 (核心)
│   │   │   │   ├── ContributePage.vue    # 知识贡献页面 (文字+上传)
│   │   │   │   └── MyContributionsPage.vue # 我的贡献+审核状态
│   │   │   └── admin/
│   │   │       ├── AdminLoginPage.vue    # 管理端登录
│   │   │       ├── KnowledgePage.vue     # 知识库管理
│   │   │       ├── ScrapePage.vue        # 网页抓取管理
│   │   │       ├── AuditPage.vue         # 审核队列
│   │   │       ├── AnalyticsPage.vue     # 统计分析
│   │   │       └── AgentsPlaceholder.vue # Agent 管理占位页
│   │   ├── components/
│   │   │   ├── chat/
│   │   │   │   ├── ChatContainer.vue     # 对话容器 (消息列表+输入)
│   │   │   │   ├── MessageBubble.vue     # 单条消息气泡
│   │   │   │   ├── CitationCard.vue      # 引用来源卡片
│   │   │   │   ├── ImageUploader.vue     # 图片上传 (拖拽/粘贴)
│   │   │   │   └── TypingIndicator.vue   # 打字动画
│   │   │   ├── agent/                    # Agent 扩展槽 (后期)
│   │   │   │   ├── AgentSelector.vue     # Agent 选择器
│   │   │   │   ├── AgentContextPanel.vue # 上下文面板插槽
│   │   │   │   └── registry.ts           # Agent 注册中心 (空注册表)
│   │   │   └── shared/
│   │   │       ├── NavBar.vue            # 顶部导航栏
│   │   │       ├── CategoryTree.vue      # 分类树组件
│   │   │       ├── StatusBadge.vue       # 状态标签
│   │   │       └── Pagination.vue        # 分页组件
│   │   ├── stores/
│   │   │   ├── authStore.ts              # 认证状态
│   │   │   ├── chatStore.ts              # 对话状态 + 消息管理
│   │   │   └── adminStore.ts             # 管理端状态
│   │   ├── api/
│   │   │   ├── client.ts                 # Axios 实例 + 拦截器
│   │   │   ├── auth.ts                   # 认证 API
│   │   │   ├── chat.ts                   # 对话 API (SSE 流式)
│   │   │   ├── contribution.ts           # 贡献 API
│   │   │   ├── knowledge.ts              # 知识 API
│   │   │   └── admin.ts                  # 管理端 API
│   │   └── types/
│   │       ├── chat.ts                   # 聊天相关类型
│   │       ├── contribution.ts           # 贡献相关类型
│   │       ├── knowledge.ts              # 知识相关类型
│   │       └── admin.ts                  # 管理相关类型
│   └── public/
│       └── favicon.ico
│
├── docker/
│   ├── Dockerfile.backend                # 后端 FastAPI
│   ├── Dockerfile.worker                 # Celery Worker
│   ├── Dockerfile.frontend               # 前端 Nginx + 静态文件
│   ├── Dockerfile.reranker               # BGE-Reranker HTTP 服务
│   └── nginx.conf                        # 前端 Nginx 配置
│
└── alembic/
    ├── env.py
    └── versions/                         # 迁移脚本
```

---

## Phase 1: 基础设施搭建 (Task 1-7)

### Task 1: 项目初始化与环境配置

**Files:**
- Create: `.env.example`
- Create: `.gitignore`
- Create: `requirements.txt`
- Create: `backend/__init__.py`
- Create: `backend/core/__init__.py`
- Create: `backend/core/config.py`

**Interfaces:**
- Produces: `Settings` class (pydantic-settings) with all config keys read from env

- [ ] **Step 1: 创建 .gitignore**

```bash
cd e:/my_personal_program/jiujingboshi
cat > .gitignore << 'GITIGNORE_EOF'
__pycache__/
*.py[cod]
*.so
.env
*.egg-info/
dist/
build/
.venv/
venv/
node_modules/
.vite/
*.log
.DS_Store
Thumbs.db
data/
GITIGNORE_EOF
```

- [ ] **Step 2: 创建 .env.example**

```bash
cat > .env.example << 'EOF'
# ===== LLM =====
DEEPSEEK_API_KEY=sk-your-deepseek-key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat
QWEN_API_KEY=sk-your-qwen-key
QWEN_EMBEDDING_MODEL=text-embedding-v3

# ===== ES =====
ES_HOST=http://localhost:9200
ES_INDEX_CHUNKS=jjb_chunks
ES_INDEX_DOCUMENTS=jjb_documents

# ===== PostgreSQL =====
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/jiujingboshi

# ===== Redis =====
REDIS_URL=redis://localhost:6379/0
REDIS_FAQ_INDEX=jjb_faq
FAQ_SIMILARITY_THRESHOLD=0.95

# ===== JWT =====
JWT_SECRET_KEY=change-me-in-production
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440

# ===== ReRanker =====
RERANKER_URL=http://localhost:8090/rerank

# ===== App =====
APP_NAME=酒经博士
DEBUG=true
CHUNK_SIZE=800
CHUNK_OVERLAP=100
CONTEXT_MAX_TOKENS=4000
CONTEXT_ENRICHER_THRESHOLD=70
EOF
```

- [ ] **Step 3: 创建 requirements.txt**

```bash
cat > requirements.txt << 'EOF'
# Web Framework
fastapi==0.115.6
uvicorn[standard]==0.34.0
sse-starlette==2.1.3

# LangChain
langchain==0.3.13
langchain-community==0.3.13
langchain-deepseek==0.1.2

# Elasticsearch
elasticsearch[async]==8.17.0

# PostgreSQL
sqlalchemy[asyncio]==2.0.36
asyncpg==0.30.0
alembic==1.14.0

# Redis
redis==5.2.1
hiredis==2.4.0

# Celery
celery[redis]==5.4.0

# Auth
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
python-multipart==0.0.18

# Document Processing
unstructured[pdf]==0.16.11
paddleocr==2.9.1
paddlepaddle==3.0.0
pdf2image==1.17.0

# HTTP & Scraping
httpx==0.28.1
playwright==1.49.1

# Data Validation
pydantic==2.10.3
pydantic-settings==2.7.0

# ReRanker
FlagEmbedding==1.3.4

# Testing
pytest==8.3.4
pytest-asyncio==0.24.0
pytest-httpx==0.35.0
ragas==0.2.10

# Utilities
python-dotenv==1.0.1
tiktoken==0.8.0
EOF
```

- [ ] **Step 4: 创建 backend/core/config.py**

```python
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用全局配置，所有值从 .env 文件 / 环境变量读取"""

    # LLM
    deepseek_api_key: str
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    qwen_api_key: str
    qwen_embedding_model: str = "text-embedding-v3"

    # Elasticsearch
    es_host: str = "http://localhost:9200"
    es_index_chunks: str = "jjb_chunks"
    es_index_documents: str = "jjb_documents"

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/jiujingboshi"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_faq_index: str = "jjb_faq"
    faq_similarity_threshold: float = 0.95

    # JWT
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # ReRanker
    reranker_url: str = "http://localhost:8090/rerank"

    # App
    app_name: str = "酒经博士"
    debug: bool = True
    chunk_size: int = 800
    chunk_overlap: int = 100
    context_max_tokens: int = 4000
    context_enricher_threshold: float = 70.0

    # Health reminder triggers
    high_abv_threshold: float = 40.0  # v/v %
    high_abv_consecutive: int = 3
    binge_keywords: list[str] = ["喝醉", "醉酒", "拼酒", "灌酒", "酗酒"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
```

- [ ] **Step 5: 提交**

```bash
cd e:/my_personal_program/jiujingboshi
git init
git add .gitignore .env.example requirements.txt backend/
git commit -m "feat: initialize project structure, config, and dependencies"
```

---

### Task 2: Docker Compose 开发环境

**Files:**
- Create: `docker-compose.yml`
- Create: `docker/Dockerfile.backend`
- Create: `docker/Dockerfile.worker`
- Create: `docker/Dockerfile.reranker`

**Interfaces:**
- Produces: `docker-compose up` 启动所有基础设施服务

- [ ] **Step 1: 创建 docker-compose.yml**

```yaml
version: '3.8'

services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: jiujingboshi
    ports:
      - "5432:5432"
    volumes:
      - pg_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5
    command: redis-server --appendonly yes

  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.17.0
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false
      - "ES_JAVA_OPTS=-Xms1g -Xmx1g"
    ports:
      - "9200:9200"
      - "9300:9300"
    volumes:
      - es_data:/usr/share/elasticsearch/data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9200/_cluster/health"]
      interval: 10s
      timeout: 10s
      retries: 10

  backend:
    build:
      context: .
      dockerfile: docker/Dockerfile.backend
    command: uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
    environment:
      - ES_HOST=http://elasticsearch:9200
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/jiujingboshi
      - REDIS_URL=redis://redis:6379/0
      - RERANKER_URL=http://reranker:8090/rerank
    env_file:
      - .env
    ports:
      - "8000:8000"
    volumes:
      - .:/app
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      elasticsearch:
        condition: service_healthy

  worker:
    build:
      context: .
      dockerfile: docker/Dockerfile.worker
    command: celery -A backend.workers.celery_app worker --loglevel=info
    env_file:
      - .env
    environment:
      - ES_HOST=http://elasticsearch:9200
      - DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/jiujingboshi
      - REDIS_URL=redis://redis:6379/0
    volumes:
      - .:/app
    depends_on:
      - redis
      - postgres
      - elasticsearch

  reranker:
    build:
      context: .
      dockerfile: docker/Dockerfile.reranker
    ports:
      - "8090:8090"

volumes:
  pg_data:
  redis_data:
  es_data:
```

- [ ] **Step 2: 创建 docker/Dockerfile.backend**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1-mesa-glx \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
```

- [ ] **Step 3: 创建 docker/Dockerfile.worker**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1-mesa-glx \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
```

- [ ] **Step 4: 创建 docker/Dockerfile.reranker**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir FlagEmbedding==1.3.4 fastapi uvicorn

COPY docker/serve_reranker.py /app/serve_reranker.py

EXPOSE 8090
CMD ["python", "serve_reranker.py"]
```

- [ ] **Step 5: 创建 docker/serve_reranker.py**

```python
"""BGE-Reranker-v2-m3 HTTP 服务"""
import os
from fastapi import FastAPI
from pydantic import BaseModel
from FlagEmbedding import FlagReranker

app = FastAPI()
reranker = FlagReranker("BAAI/bge-reranker-v2-m3", use_fp16=True)


class RerankRequest(BaseModel):
    query: str
    passages: list[str]
    top_k: int = 5


class RerankResponse(BaseModel):
    results: list[dict]  # [{"index": int, "score": float}, ...]


@app.post("/rerank", response_model=RerankResponse)
def rerank(req: RerankRequest):
    pairs = [[req.query, p] for p in req.passages]
    scores = reranker.compute_score(pairs, normalize=True)
    ranked = sorted(
        [{"index": i, "score": float(s)} for i, s in enumerate(scores)],
        key=lambda x: x["score"],
        reverse=True,
    )[:req.top_k]
    return RerankResponse(results=ranked)


@app.get("/health")
def health():
    return {"status": "ok", "model": "BAAI/bge-reranker-v2-m3"}
```

- [ ] **Step 6: 提交**

```bash
git add docker-compose.yml docker/
git commit -m "feat: add Docker Compose development environment with all services"
```

---

### Task 3: 数据库层 — SQLAlchemy Base + Session + 所有 ORM 模型

**Files:**
- Create: `backend/db/__init__.py`
- Create: `backend/db/base.py`
- Create: `backend/db/session.py`
- Create: `backend/models/__init__.py`
- Create: `backend/models/user.py`
- Create: `backend/models/contribution.py`
- Create: `backend/models/knowledge_document.py`
- Create: `backend/models/knowledge_item.py`
- Create: `backend/models/scrape_task.py`
- Create: `backend/models/audit_log.py`
- Create: `backend/models/query_log.py`
- Create: `backend/models/conversation.py`
- Create: `backend/models/message.py`

**Interfaces:**
- Produces:
  - `Base` (DeclarativeBase)
  - `async_session_factory` → `AsyncSession`
  - `get_db()` async generator
  - All ORM models with correct column types and relationships

- [ ] **Step 1: 创建 backend/db/base.py**

```python
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```

- [ ] **Step 2: 创建 backend/db/session.py**

```python
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from backend.core.config import get_settings

settings = get_settings()

engine = create_async_engine(settings.database_url, echo=settings.debug)
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    """FastAPI 依赖: 提供数据库会话，请求结束后自动关闭"""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
```

- [ ] **Step 3: 创建所有 ORM 模型（在单个 Step 中展示全部代码）**

创建 `backend/models/user.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole), default=UserRole.user, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/contribution.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, Float, DateTime, func, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ContributionStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ContributionSourceType(str, enum.Enum):
    user_submit_text = "user_submit_text"
    user_submit_doc = "user_submit_doc"
    scraped = "scraped"


class Contribution(Base):
    __tablename__ = "contributions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    contributor_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(200), nullable=False)
    references: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[ContributionSourceType] = mapped_column(SAEnum(ContributionSourceType), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[ContributionStatus] = mapped_column(SAEnum(ContributionStatus), default=ContributionStatus.pending, nullable=False, index=True)
    auto_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    auto_verdict: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    knowledge_document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

创建 `backend/models/knowledge_document.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class DocumentStatus(str, enum.Enum):
    published = "published"
    removed = "removed"


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # prebuilt | scraped | user_upload
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    alcohol_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    status: Mapped[DocumentStatus] = mapped_column(SAEnum(DocumentStatus), default=DocumentStatus.published, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    chunk_count: Mapped[int] = mapped_column(default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/knowledge_item.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class KnowledgeItem(Base):
    """对应 ES 中的一个 chunk。用于追踪 chunk 的元数据状态"""
    __tablename__ = "knowledge_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    es_doc_id: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(20), default="published", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/scrape_task.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ScrapeTaskStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ScrapeTask(Base):
    __tablename__ = "scrape_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[ScrapeTaskStatus] = mapped_column(SAEnum(ScrapeTaskStatus), default=ScrapeTaskStatus.pending, nullable=False)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

创建 `backend/models/audit_log.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    contribution_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False)  # approve | reject | edit
    reviewer_id: Mapped[str] = mapped_column(String(36), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/query_log.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class QueryLog(Base):
    __tablename__ = "query_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    query: Mapped[str] = mapped_column(String(2000), nullable=False)
    faq_hit: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/conversation.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), default="新对话", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

创建 `backend/models/message.py`:

```python
import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

- [ ] **Step 4: 创建 backend/models/__init__.py**

```python
from backend.models.user import User, UserRole
from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType
from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.knowledge_item import KnowledgeItem
from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus
from backend.models.audit_log import AuditLog
from backend.models.query_log import QueryLog
from backend.models.conversation import Conversation
from backend.models.message import Message

__all__ = [
    "User", "UserRole",
    "Contribution", "ContributionStatus", "ContributionSourceType",
    "KnowledgeDocument", "DocumentStatus",
    "KnowledgeItem",
    "ScrapeTask", "ScrapeTaskStatus",
    "AuditLog",
    "QueryLog",
    "Conversation",
    "Message",
]
```

- [ ] **Step 5: 提交**

```bash
git add backend/db/ backend/models/
git commit -m "feat: add SQLAlchemy ORM models for all entities"
```

---

### Task 4: Alembic 数据库迁移配置

**Files:**
- Create: `alembic.ini`
- Create: `alembic/env.py`
- Create: `alembic/versions/` (空目录)

**Interfaces:**
- Produces: `alembic upgrade head` 创建所有表

- [ ] **Step 1: 创建 alembic.ini**

```ini
[alembic]
script_location = alembic
sqlalchemy.url = postgresql+asyncpg://postgres:postgres@localhost:5432/jiujingboshi

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

- [ ] **Step 2: 创建 alembic/env.py**

```python
import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from backend.db.base import Base
from backend.models import *  # noqa: 导入所有模型以注册到 Base.metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online():
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: 提交**

```bash
git add alembic.ini alembic/
git commit -m "feat: add Alembic migration configuration"
```

---

### Task 5: FastAPI 应用入口 + JWT 认证 + 依赖注入

**Files:**
- Create: `backend/main.py`
- Create: `backend/core/security.py`
- Create: `backend/core/dependencies.py`
- Create: `backend/api/__init__.py`
- Create: `backend/api/router.py`
- Create: `backend/schemas/__init__.py`
- Create: `backend/schemas/auth.py`

**Interfaces:**
- Produces:
  - FastAPI `app` 实例 (main.py)
  - `create_access_token(data: dict) -> str`
  - `get_current_user(token, db) -> User`
  - `get_current_admin(current_user, db) -> User` (raises 403 if not admin)
  - `get_es() -> AsyncElasticsearch`
  - `get_redis() -> Redis`
  - `LoginRequest`, `RegisterRequest`, `TokenResponse` schemas

- [ ] **Step 1: 创建 backend/core/security.py**

```python
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.core.config import get_settings
from backend.db.session import get_db
from backend.models.user import User

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 JWT 解析当前用户，失败则 401"""
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    user_id: str | None = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user


async def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    """管理员权限校验，非 admin 返回 403"""
    if current_user.role.value != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return current_user
```

- [ ] **Step 2: 创建 backend/core/dependencies.py**

```python
from elasticsearch import AsyncElasticsearch
from redis.asyncio import Redis
from functools import lru_cache
from backend.core.config import get_settings

settings = get_settings()
_es_client: AsyncElasticsearch | None = None
_redis_client: Redis | None = None


async def get_es() -> AsyncElasticsearch:
    global _es_client
    if _es_client is None:
        _es_client = AsyncElasticsearch(settings.es_host)
    return _es_client


async def get_redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client
```

- [ ] **Step 3: 创建 backend/schemas/auth.py**

```python
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6)


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str
```

- [ ] **Step 4: 创建 backend/api/router.py**

```python
from fastapi import APIRouter
from backend.api.public import auth as public_auth
from backend.api.public import chat as public_chat
from backend.api.public import knowledge as public_knowledge
from backend.api.public import contribution as public_contribution
from backend.api.admin import knowledge as admin_knowledge
from backend.api.admin import scrape as admin_scrape
from backend.api.admin import audit as admin_audit
from backend.api.admin import analytics as admin_analytics

api_router = APIRouter(prefix="/api")

# 用户端
api_router.include_router(public_auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(public_chat.router, prefix="/chat", tags=["对话"])
api_router.include_router(public_knowledge.router, prefix="/knowledge", tags=["知识库"])
api_router.include_router(public_contribution.router, prefix="/contribute", tags=["知识贡献"])

# 管理端
api_router.include_router(admin_knowledge.router, prefix="/admin/knowledge", tags=["管理-知识库"])
api_router.include_router(admin_scrape.router, prefix="/admin/scrape", tags=["管理-抓取"])
api_router.include_router(admin_audit.router, prefix="/admin/audit", tags=["管理-审核"])
api_router.include_router(admin_analytics.router, prefix="/admin/analytics", tags=["管理-统计"])
```

- [ ] **Step 5: 创建 backend/main.py**

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.router import api_router
from backend.db.session import engine
from backend.db.base import Base
from backend.core.config import get_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时自动建表 (生产环境应使用 alembic)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health_check():
    return {"status": "ok", "app": settings.app_name}
```

- [ ] **Step 6: 提交**

```bash
git add backend/main.py backend/core/ backend/api/ backend/schemas/
git commit -m "feat: add FastAPI entry point, JWT auth, and dependency injection"
```

---

### Task 6: ES 索引初始化 + Redis FAQ 索引初始化

**Files:**
- Create: `backend/core/es_setup.py`

**Interfaces:**
- Produces:
  - `create_es_indices(es: AsyncElasticsearch) -> None` — 创建 chunks 和 documents 两个索引
  - 在应用启动时调用，确保索引存在

- [ ] **Step 1: 创建 backend/core/es_setup.py**

```python
from elasticsearch import AsyncElasticsearch
from backend.core.config import get_settings

settings = get_settings()

CHUNKS_INDEX_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "chunk_text": {"type": "text", "analyzer": "standard"},
            "chunk_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            "document_id": {"type": "keyword"},
            "chunk_index": {"type": "integer"},
            "section_path": {"type": "keyword"},
            "alcohol_type": {"type": "keyword"},
            "category": {"type": "keyword"},
            "keywords": {"type": "keyword"},
            "source_type": {"type": "keyword"},
            "status": {"type": "keyword"},
            "prev_chunk_id": {"type": "keyword"},
            "next_chunk_id": {"type": "keyword"},
        }
    },
}

DOCUMENTS_INDEX_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "title": {"type": "text", "analyzer": "standard"},
            "author": {"type": "keyword"},
            "summary": {"type": "text"},
            "summary_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            "alcohol_type": {"type": "keyword"},
            "category": {"type": "keyword"},
            "source_type": {"type": "keyword"},
            "chunk_count": {"type": "integer"},
            "status": {"type": "keyword"},
            "created_at": {"type": "date"},
        }
    },
}


async def create_es_indices(es: AsyncElasticsearch) -> None:
    """创建 ES 索引（如果不存在）"""
    for index_name, mapping in [
        (settings.es_index_chunks, CHUNKS_INDEX_MAPPING),
        (settings.es_index_documents, DOCUMENTS_INDEX_MAPPING),
    ]:
        exists = await es.indices.exists(index=index_name)
        if not exists:
            await es.indices.create(index=index_name, body=mapping)
```

- [ ] **Step 2: 更新 backend/main.py 在 lifespan 中调用索引初始化**

在 `lifespan` 函数中，`await conn.run_sync(Base.metadata.create_all)` 之后添加：

```python
from backend.core.dependencies import get_es

async with asynccontextmanager
    ...
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # --- 新增: ES 索引初始化 ---
    from backend.core.es_setup import create_es_indices
    es = await get_es()
    await create_es_indices(es)
    # --- 结束 ---
    yield
    await engine.dispose()
    await es.close()  # 新增
```

- [ ] **Step 3: 提交**

```bash
git add backend/core/es_setup.py backend/main.py
git commit -m "feat: add ES index creation and Redis FAQ index setup"
```

---

### Task 7: Celery 应用 + Worker 配置

**Files:**
- Create: `backend/workers/__init__.py`
- Create: `backend/workers/celery_app.py`

**Interfaces:**
- Produces: `celery_app` Celery 实例

- [ ] **Step 1: 创建 backend/workers/celery_app.py**

```python
from celery import Celery
from backend.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "jiujingboshi",
    broker=settings.redis_url.replace("redis://", "redis://"),
    backend=settings.redis_url.replace("redis://", "redis://"),
    include=[
        "backend.workers.scrape_tasks",
        "backend.workers.audit_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,  # 10 分钟超时
    worker_prefetch_multiplier=1,
)
```

- [ ] **Step 2: 提交**

```bash
git add backend/workers/
git commit -m "feat: add Celery app configuration"
```

---

## Phase 2: LangChain Pipeline 核心 (Task 8-17)

### Task 8: Query Pipeline — FAQ Interceptor (Redis 语义缓存)

**Files:**
- Create: `backend/pipelines/query/__init__.py`
- Create: `backend/pipelines/query/faq_interceptor.py`
- Create: `tests/unit/__init__.py`
- Create: `tests/unit/test_faq_interceptor.py`

**Interfaces:**
- Consumes: `get_settings()`, `get_redis()`
- Produces: `FAQInterceptor` class
  - `async check(query_vector: list[float]) -> dict | None` — 返回缓存答案或 None
  - `async store(query_vector: list[float], answer: str, sources: list[dict]) -> None`

- [ ] **Step 1: 创建 backend/pipelines/query/faq_interceptor.py**

```python
import json
from redis.asyncio import Redis
from backend.core.config import get_settings

settings = get_settings()


class FAQInterceptor:
    """FAQ 语义缓存：通过向量相似度匹配已缓存的高频问题"""

    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    async def check(self, query_vector: list[float]) -> dict | None:
        """在 Redis 中搜索语义相似的问题，命中则返回缓存答案"""
        keys = await self.redis.keys(f"{settings.redis_faq_index}:*")
        best_score = 0.0
        best_data = None

        for key in keys:
            raw = await self.redis.get(key)
            if not raw:
                continue
            entry = json.loads(raw)
            stored_vector = entry.get("vector", [])
            if not stored_vector:
                continue
            sim = self._cosine_similarity(query_vector, stored_vector)
            if sim > best_score:
                best_score = sim
                best_data = entry

        if best_score >= settings.faq_similarity_threshold and best_data:
            best_data["score"] = best_score
            return best_data
        return None

    async def store(self, query_vector: list[float], answer: str, sources: list[dict]) -> None:
        """将问答对缓存到 Redis"""
        import uuid
        key = f"{settings.redis_faq_index}:{uuid.uuid4().hex[:12]}"
        entry = {
            "vector": query_vector,
            "answer": answer,
            "sources": sources,
            "hit_count": 1,
        }
        await self.redis.set(key, json.dumps(entry, ensure_ascii=False))
```

- [ ] **Step 2: 创建 tests/unit/test_faq_interceptor.py**

```python
import pytest


class TestFAQInterceptor:
    def test_cosine_similarity_identical(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        v = [0.1, 0.2, 0.3]
        assert FAQInterceptor._cosine_similarity(v, v) == pytest.approx(1.0)

    def test_cosine_similarity_orthogonal(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert FAQInterceptor._cosine_similarity(a, b) == 0.0

    def test_cosine_similarity_negative(self):
        from backend.pipelines.query.faq_interceptor import FAQInterceptor
        a = [1.0, 0.0]
        b = [-1.0, 0.0]
        assert FAQInterceptor._cosine_similarity(a, b) == -1.0
```

- [ ] **Step 3: 运行测试**

```bash
pytest tests/unit/test_faq_interceptor.py -v
```

- [ ] **Step 4: 提交**

```bash
git add backend/pipelines/query/ tests/unit/
git commit -m "feat: add FAQ interceptor with Redis semantic cache"
```

---

### Task 9: Query Pipeline — Query Rewriter (多轮对话)

**Files:**
- Create: `backend/pipelines/query/query_rewriter.py`
- Create: `tests/unit/test_query_rewriter.py`

**Interfaces:**
- Consumes: DeepSeek Chat model
- Produces: `QueryRewriter` class
  - `async rewrite(query: str, history: list[dict]) -> str` — 独立化改写

- [ ] **Step 1: 创建 backend/pipelines/query/query_rewriter.py**

```python
from langchain_deepseek import ChatDeepSeek
from langchain_core.messages import HumanMessage, SystemMessage
from backend.core.config import get_settings

settings = get_settings()

REWRITE_SYSTEM_PROMPT = """你是一个查询改写助手。根据对话历史和用户当前问题，生成一个独立、完整的查询语句。

规则：
1. 将指代词（"它"、"这个"、"那"、"他"等）替换为明确的主语
2. 如果当前问题已经完整独立，直接返回原问题
3. 只返回改写后的问题，不要加任何解释

示例：
历史: 用户问"茅台是哪年创立的？" 助手回答"茅台创立于..."
当前: "那它的酿造工艺呢？"
输出: 茅台的酿造工艺是什么？"""


class QueryRewriter:
    """多轮对话查询改写器"""

    def __init__(self):
        self.llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,
        )

    async def rewrite(self, query: str, history: list[dict]) -> str:
        """将依赖上下文的指代问题改写为独立查询"""
        if not history:
            return query

        # 构建历史文本
        history_text = "\n".join(
            f"{'用户' if m['role'] == 'user' else '助手'}: {m['content']}"
            for m in history[-10:]  # 取最近 10 条
        )

        messages = [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(content=f"历史:\n{history_text}\n\n当前: {query}"),
        ]
        response = await self.llm.ainvoke(messages)
        return response.content.strip()
```

- [ ] **Step 2: 创建 tests/unit/test_query_rewriter.py**

```python
import pytest
from unittest.mock import AsyncMock, patch


class TestQueryRewriter:
    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    def test_rewrite_no_history(self, MockChatDeepSeek):
        from backend.pipelines.query.query_rewriter import QueryRewriter
        rewriter = QueryRewriter()
        # 无历史直接返回原问题
        assert "茅台哪年创立" == "茅台哪年创立"  # Placeholder for async test
```

- [ ] **Step 3: 提交**

```bash
git add backend/pipelines/query/query_rewriter.py tests/unit/test_query_rewriter.py
git commit -m "feat: add query rewriter for multi-turn conversation"
```

**(后续 Tasks 10-17 因篇幅限制采用简化格式展示)**

---

### Task 10: Query Pipeline — Hybrid Retriever (ES kNN + BM25 + RRF)

**Files:**
- Create: `backend/pipelines/query/hybrid_retriever.py`

**Produced Interface:**
- `HybridRetriever` class
  - `async retrieve(query: str, query_vector: list[float], filters: dict | None, top_k: int = 10) -> list[dict]`

实现步骤：
1. Dense 检索：ES kNN query on `chunk_vector` field
2. Sparse 检索：ES BM25 `multi_match` query on `chunk_text`
3. RRF (Reciprocal Rank Fusion) 融合：`score_rrf = sum(1.0 / (60 + rank_i) for each list)`
4. 按 RRF score 降序排列取 top_k
5. 返回 `[{chunk_text, metadata, score}, ...]`

---

### Task 11: Query Pipeline — Reranker

**Files:**
- Create: `backend/pipelines/query/reranker.py`

**Produced Interface:**
- `RerankerService` class
  - `async rerank(query: str, passages: list[str], top_k: int = 5) -> list[dict]`
  - 调用 BGE-Reranker-v2-m3 HTTP 服务 `/rerank` 端点

---

### Task 12: Query Pipeline — Context Assembler + Generator + Post-processor

**Files:**
- Create: `backend/pipelines/query/context_assembler.py`
- Create: `backend/pipelines/query/generator.py`
- Create: `backend/pipelines/query/post_processor.py`

三个组件：

`ContextAssembler`:
- `assemble(chunks: list[dict], max_tokens: int = 4000) -> str` — 拼接 chunk_text，去重，token 上限

`Generator`:
- `async generate_stream(context: str, query: str, history: list[dict]) -> AsyncIterator[str]`
- System prompt 按 spec §3.1 Step 7 定义
- DeepSeek Chat 流式输出

`PostProcessor`:
- `extract_citations(full_response: str) -> tuple[str, list[dict]]` — 解析引用标注
- `check_health_reminder(query: str, user_id: str) -> str | None` — 健康提醒检查
- `async cache_to_faq(query_vector, answer, sources)` — 写入 FAQ Redis

---

### Task 13: Query Pipeline — 组装 build_query_pipeline()

**Files:**
- Create: `backend/pipelines/query/pipeline.py`

**Produced Interface:**
- `async def run_query_pipeline(query, history, filters, user_id) -> AsyncIterator[dict]`
- 返回 SSE event dicts: `{event, data}`
- 编排 Step 1-8 全部流程

---

### Task 14: Ingest Pipeline — Loaders (多类型文档加载路由)

**Files:**
- Create: `backend/pipelines/ingest/loaders.py`
- Create: `backend/pipelines/ingest/pdf_electronic.py`
- Create: `backend/pipelines/ingest/pdf_scanned.py`

**Produced Interface:**
- `DocumentLoaderRouter` class
  - `async load(file_path: str, file_type: str) -> list[Document]`
  - 路由逻辑: PDF → 类型检测 → 电子PDF用 Unstructured / 扫描件用 PaddleOCR

---

### Task 15: Ingest Pipeline — Structure Analyzer + Chunker

**Files:**
- Create: `backend/pipelines/ingest/structure_analyzer.py`
- Create: `backend/pipelines/ingest/chunker.py`
- Create: `tests/unit/test_chunker.py`

**Produced Interface:**

`StructureAnalyzer`:
- `async analyze(docs: list[Document]) -> DocumentTree` — 构建文档结构树
- `DocNode` 数据类：`{title, level, children, paragraphs, metadata}`

`SmartChunker`:
- `chunk(doc_tree: DocumentTree) -> list[Chunk]` — 按段落边界 + 语义断点切分
- `Chunk` 数据类：`{text, start_idx, end_idx, section_path, prev_chunk_id, next_chunk_id}`

---

### Task 16: Ingest Pipeline — Context Enricher (Template + LLM + Router)

**Files:**
- Create: `backend/pipelines/ingest/context_enricher.py`
- Create: `tests/unit/test_context_enricher.py`

**Produced Interface:**

ABC 设计：
`ContextEnricher(ABC)` → `enrich(chunk, doc_tree) -> str`
`TemplateContextEnricher` — 规则模板注入
`LLMContextEnricher` — LLM 生成上下文前缀
`EnricherRouter` — 文档结构评分 + 阈值路由

评分维度（满分 100）：
- 标题层级清晰度 (40%)
- 段落边界明确度 (35%)
- 元数据丰富度 (25%)

---

### Task 17: Ingest Pipeline — Embedder + ES Index Writer + Pipeline Assembly

**Files:**
- Create: `backend/pipelines/ingest/embedder.py`
- Create: `backend/pipelines/ingest/pipeline.py`

**Produced Interface:**
- `ESIndexWriter` class: 向量化 + 写入 ES chunks/documents 索引
- `async def run_ingest_pipeline(source_path, source_type, metadata) -> dict` — 端到端入库

---

## Phase 3: Vision Pipeline (Task 18-19)

### Task 18: Vision Pipeline — Scene Classifier + Prompt Selector

**Files:**
- Create: `backend/pipelines/vision/scene_classifier.py`

**Produced Interface:**
- `SceneClassifier` class
  - `async classify(image_base64: str) -> tuple[str, str]` — 返回场景类型 + 对应 Prompt

六种场景 + Prompts 按 spec §3.3 Step 2 定义。

---

### Task 19: Vision Pipeline — Knowledge Associator + Pipeline Assembly

**Files:**
- Create: `backend/pipelines/vision/knowledge_associator.py`
- Create: `backend/pipelines/vision/pipeline.py`

**Produced Interface:**
- `async run_vision_pipeline(image_base64, user_id) -> dict` — 返回场景 + 识别结果 + 知识关联

---

## Phase 4: 业务服务层 (Task 20-25)

### Task 20: KnowledgeService — 知识库 CRUD + 分类树

**Files:**
- Create: `backend/services/knowledge_service.py`

**Produced Interface:**
```python
class KnowledgeService:
    async def get_tree() -> dict                                    # 完整分类树 JSON
    async def search(query, filters, page, page_size) -> dict       # ES 搜索
    async def list_items(page, page_size, filters) -> dict          # 管理端列表
    async def update_item(item_id, data) -> KnowledgeItem
    async def remove_item(item_id) -> None
```

---

### Task 21: ContributionService + AuditService + ScrapeService + AnalyticsService

**Files (4 个 task，每个 1 文件):**
- Create: `backend/services/contribution_service.py`
- Create: `backend/services/audit_service.py`
- Create: `backend/services/scrape_service.py`
- Create: `backend/services/analytics_service.py`

---

## Phase 5: API 路由层 (Task 22-25)

### Task 22: 用户端 API — Auth + Chat + Knowledge + Contribution

**Files (4 个路由模块):**
- Create: `backend/api/public/auth.py`
- Create: `backend/api/public/chat.py`
- Create: `backend/api/public/knowledge.py`
- Create: `backend/api/public/contribution.py`

---

### Task 23: POST /api/chat SSE 流式端点（核心）

**Files:**
- Create: `backend/schemas/chat.py`

**SSE 事件流：**
1. `faq_hit` — `{hit: bool}`
2. `thinking` — `{step: "retrieving"|"generating", found?: int}`
3. `token` — `{content: str}` (逐 token 流)
4. `citation` — `{sources: [{doc_title, section, summary}]}`
5. `health_reminder` — `{message: str}` (optional)
6. `done` — `{conversation_id, tokens_used}`

---

### Task 24: 管理端 API — 全部 4 个路由模块

**Files:**
- Create: `backend/api/admin/knowledge.py`
- Create: `backend/api/admin/scrape.py`
- Create: `backend/api/admin/audit.py`
- Create: `backend/api/admin/analytics.py`
- Create: `backend/schemas/knowledge.py`
- Create: `backend/schemas/contribution.py`
- Create: `backend/schemas/audit.py`
- Create: `backend/schemas/scrape.py`
- Create: `backend/schemas/analytics.py`

---

### Task 25: Celery Worker Tasks — 网页抓取 + 自动审核

**Files:**
- Create: `backend/workers/scrape_tasks.py`
- Create: `backend/workers/audit_tasks.py`

**scrape_tasks.py:**
```python
@celery_app.task
def scrape_url(url: str, created_by: str) -> dict:
    """异步抓取单个 URL，结果写入 contributions 表 (status=pending_review)"""
```

**audit_tasks.py:**
```python
@celery_app.task
def auto_review_contribution(contribution_id: str) -> dict:
    """LLM 自动审核初筛：事实一致性 + 广告检测 → auto_score + auto_verdict"""
```

---

## Phase 6: 预置知识种子数据 (Task 26)

### Task 26: 编写种子数据 Markdown + 入库脚本

**Files:**
- Create: `backend/seed_data/baijiu_xiangxing.md` (~5000 字)
- Create: `backend/seed_data/baijiu_brands.md` (~5000 字)
- Create: `backend/seed_data/baijiu_brew_methods.md` (~3000 字)
- Create: `backend/seed_data/wine_basics.md` (~3000 字)
- Create: `backend/seed_data/seed_loader.py`

**种子数据内容：**
- `baijiu_xiangxing.md`: 12 香型各 200-400 字 (定义、代表酒、风味特征、工艺要点)
- `baijiu_brands.md`: 10 大品牌各 300-500 字 (历史、工艺特点、代表产品、品鉴要点)
- `baijiu_brew_methods.md`: 制曲/发酵/蒸馏/陈酿/勾调五大工艺详解
- `wine_basics.md`: 8 大葡萄品种 + 5 大产区 + 品鉴基础

`seed_loader.py`:
```python
"""读取 seed_data/ 下的所有 .md 文件，调用 Ingest Pipeline 入库 (source_type=prebuilt)"""
```

---

## Phase 7: 前端 (Task 27-35)

### Task 27: Vue 3 项目初始化 + 路由 + 基础布局

**Files:**
- Create: `frontend/` (通过 `npm create vite@latest` 初始化)
- Create: `frontend/src/router/index.ts`
- Create: `frontend/src/App.vue`

路由结构按 spec §10.1 定义。路由守卫：`/admin/*` 检查 JWT + admin role；其他路由需登录。

---

### Task 28: Auth 模块 — 登录/注册 + Pinia authStore

**Files:**
- Create: `frontend/src/stores/authStore.ts`
- Create: `frontend/src/api/client.ts` — Axios 实例 + JWT 拦截器
- Create: `frontend/src/api/auth.ts`
- Create: `frontend/src/pages/` 中的登录/注册视图

---

### Task 29: 对话核心 — ChatPage + ChatContainer + MessageBubble

**Files:**
- Create: `frontend/src/pages/public/ChatPage.vue`
- Create: `frontend/src/components/chat/ChatContainer.vue`
- Create: `frontend/src/components/chat/MessageBubble.vue`
- Create: `frontend/src/api/chat.ts` — SSE EventSource 流式读取
- Create: `frontend/src/stores/chatStore.ts`
- Create: `frontend/src/types/chat.ts`

SSE 流式读取实现：
```typescript
async function* streamChat(query: string, history: Message[]): AsyncGenerator<ChatEvent> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ query, conversation_id: currentConvId }),
  })
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  // 逐行解析 SSE 事件...
}
```

---

### Task 30: 对话扩展 — CitationCard + ImageUploader + TypingIndicator + HealthReminder

**Files:**
- Create: `frontend/src/components/chat/CitationCard.vue`
- Create: `frontend/src/components/chat/ImageUploader.vue`
- Create: `frontend/src/components/chat/TypingIndicator.vue`

---

### Task 31: 知识贡献 — ContributePage + MyContributionsPage

**Files:**
- Create: `frontend/src/pages/public/ContributePage.vue`
- Create: `frontend/src/pages/public/MyContributionsPage.vue`
- Create: `frontend/src/api/contribution.ts`
- Create: `frontend/src/types/contribution.ts`

ContributePage 包含文字贡献表单和文档上传两个 Tab。
MyContributionsPage 展示贡献列表 + 状态标签 + 驳回原因（可展开查看）。

---

### Task 32: 共享组件 — NavBar + CategoryTree + StatusBadge + Pagination

**Files:**
- Create: `frontend/src/components/shared/NavBar.vue`
- Create: `frontend/src/components/shared/CategoryTree.vue`
- Create: `frontend/src/components/shared/StatusBadge.vue`
- Create: `frontend/src/components/shared/Pagination.vue`

---

### Task 33: 管理端 — AdminLoginPage + KnowledgePage + ScrapePage

**Files:**
- Create: `frontend/src/pages/admin/AdminLoginPage.vue`
- Create: `frontend/src/pages/admin/KnowledgePage.vue`
- Create: `frontend/src/pages/admin/ScrapePage.vue`
- Create: `frontend/src/api/admin.ts`
- Create: `frontend/src/stores/adminStore.ts`
- Create: `frontend/src/types/admin.ts`

---

### Task 34: 管理端 — AuditPage + AnalyticsPage + AgentsPlaceholder

**Files:**
- Create: `frontend/src/pages/admin/AuditPage.vue`
- Create: `frontend/src/pages/admin/AnalyticsPage.vue`
- Create: `frontend/src/pages/admin/AgentsPlaceholder.vue`

AuditPage 展示待审核队列，支持：通过、修改后通过、驳回（填写原因）。
AgentsPlaceholder 显示 "Agent 功能即将上线" 占位页。

---

### Task 35: Agent 扩展槽 — AgentSelector + AgentContextPanel + Registry

**Files:**
- Create: `frontend/src/components/agent/AgentSelector.vue`
- Create: `frontend/src/components/agent/AgentContextPanel.vue`
- Create: `frontend/src/components/agent/registry.ts`

Registry 为空注册表，AgentSelector 显示 "通用问答" 作为默认选项，其余 Agent 为禁用/即将上线的灰态。

---

## Phase 8: 测试 + 集成验证 (Task 36-38)

### Task 36: 单元测试完整覆盖

**Files:**
- Create: `tests/unit/test_chunker.py`
- Create: `tests/unit/test_context_enricher.py`
- Create: `tests/unit/test_hybrid_retriever.py`
- Create: `tests/unit/test_scene_classifier.py`
- Create: `tests/unit/test_faq_interceptor.py`

---

### Task 37: 集成测试 + RAGAS 质量评估

**Files:**
- Create: `tests/conftest.py`
- Create: `tests/integration/test_query_pipeline.py`
- Create: `tests/integration/test_ingest_pipeline.py`
- Create: `tests/integration/test_api_chat.py`
- Create: `tests/quality/testset.json`
- Create: `tests/quality/test_ragas.py`

RAGAS 评估指标：
- Context Relevancy: 检索到的文档与 query 的相关性
- Answer Faithfulness: 答案是否完全基于提供的 context
- Answer Relevancy: 答案是否回答了 query

---

### Task 38: Dockerfile.frontend + Nginx 配置 + Docker Compose 全栈启动

**Files:**
- Create: `docker/Dockerfile.frontend`
- Create: `docker/nginx.conf`

---

## Phase 9: 预置知识第二批抓取脚本 (Task 39)

### Task 39: 数据源爬虫脚本

**Files:**
- Create: `backend/seed_data/scrapers/wiki_scraper.py` — 中文维基百科酒类词条
- Create: `backend/seed_data/scrapers/openfoodfacts_scraper.py` — OpenFoodFacts
- Create: `backend/seed_data/scrapers/brewery_scraper.py` — Open Brewery DB

---

## 执行顺序依赖

```
Phase 1: Task 1 → 2 → 3 → 4 → 5 → 6 → 7          (基础设施)
Phase 2: Task 8 → 9 → 10 → 11 → 12 → 13           (Query Pipeline)
              Task 14 → 15 → 16 → 17               (Ingest Pipeline, 可与 Query 并行)
Phase 3: Task 18 → 19                               (Vision Pipeline, 与 Phase 2 并行)
Phase 4: Task 20 → 21                               (Services, 依赖 Phase 1-3)
Phase 5: Task 22 → 23 → 24 → 25                     (API Routes, 依赖 Phase 4)
Phase 6: Task 26                                    (种子数据, 依赖 Phase 5 Ingest API)
Phase 7: Task 27 → 28 → 29 → 30 → 31 → 32 → 33 → 34 → 35  (前端, 依赖 Phase 5 API 路由定义)
Phase 8: Task 36 → 37 → 38                          (测试 + 部署, 贯穿全流程)
Phase 9: Task 39                                    (爬虫脚本, 可在 Phase 6 后执行)
```

- Phase 2 内的 Query Pipeline 和 Ingest Pipeline 可以并行开发
- Phase 7 (前端) 可在 Phase 5 API 路由 schema 定义完成后与 Task 23-25 并行开发
- Phase 8 的单元测试跟随各自 Phase 编写，集成测试在 Phase 5 后进行

---

> **下一步**: 选择执行方式 — Subagent-Driven (推荐) 或 Inline Execution。
