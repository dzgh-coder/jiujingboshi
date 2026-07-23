# 酒经博士 (Jiujingboshi) — 系统设计文档

> **版本**: v1.0
> **日期**: 2026-07-23
> **状态**: 待审核

---

## 1. 项目概述

**酒经博士**是一个基于 LangChain 的工业级 RAG（检索增强生成）系统，提供全品类酒类知识科普服务。用户通过 Web 对话界面提问，系统从知识库中检索相关内容并结合大模型生成专业回答。支持图片酒标识别、多轮对话、知识贡献与审核等完整功能。

### 1.1 核心目标

- 覆盖白酒、葡萄酒、啤酒、威士忌、清酒、烈酒等全品类酒类知识
- 通过 RAG 技术提供准确、有来源追溯的知识回答
- 支持网页知识抓取与用户知识贡献，持续丰富知识库
- 提供多模态酒类图像识别（酒标、酒厂、酿造工具等）
- 架构预留 Agent 扩展槽，后续可接入鸡尾酒查询等业务

### 1.2 技术栈总览

| 层级 | 技术选型 |
|------|---------|
| **前端** | Vue 3 + TypeScript + Pinia (状态管理) |
| **后端** | FastAPI (Python 3.11+) |
| **RAG 框架** | LangChain + LangChain Expression Language (LCEL) |
| **异步任务** | Celery + Redis (Broker) |
| **向量/全文检索** | Elasticsearch 8.x (dense_vector kNN + BM25 混合检索) |
| **缓存** | Redis (FAQ 热缓存 + 语义匹配) |
| **Chat 模型** | DeepSeek-V3 (文本生成) |
| **Embedding 模型** | Qwen text-embedding-v3 (1024维) |
| **Vision 模型** | Qwen-VL-Max (多模态图像识别) |
| **ReRanker** | BGE-Reranker-v2-m3 (本地部署) |
| **OCR** | PaddleOCR + PP-Structure (扫描件 PDF) |
| **PDF 解析** | Unstructured (电子 PDF 布局检测) |
| **部署** | Docker Compose (开发/个人) → 云部署 (后续扩展) |

---

## 2. 系统架构

### 2.1 架构总览

```
┌────────────────────────────────────────────────────────────────────┐
│  Vue 3 + TypeScript (Frontend)                                     │
│  ├─ 用户端: /chat, /contribute, /upload                            │
│  └─ 管理端: /admin/knowledge, /admin/scrape, /admin/audit,         │
│             /admin/analytics, /admin/agents (后期占位)               │
├─────────────────────────── 权限边界 ────────────────────────────────┤
│  FastAPI (REST API Layer)                                          │
│  ├─ /api/auth/*          → JWT 认证                                 │
│  ├─ /api/chat            → RAG 问答 + FAQ 拦截                      │
│  ├─ /api/chat/vision     → 多模态图像识别                            │
│  ├─ /api/contribute/*    → 用户知识贡献                              │
│  ├─ /api/knowledge/tree  → 知识分类树                                │
│  └─ /api/admin/*         → 管理端 API (JWT + admin role)            │
├────────────────────────────────────────────────────────────────────┤
│  Middleware Layer                                                   │
│  ├─ FAQ Cache Interceptor   → Redis 语义匹配, 命中则跳过 RAG          │
│  └─ Vision Router           → 图像场景分类 → 分场景 Prompt            │
├────────────────────────────────────────────────────────────────────┤
│  LangChain Orchestration Layer                                      │
│  ├─ Query Pipeline    → FAQ → Rewrite → Hybrid Search → Rerank      │
│  │                      → Context Assembly → DeepSeek Generate       │
│  ├─ Ingest Pipeline   → Load → Parse → Clean → Structure → Chunk    │
│  │                      → ContextEnrich → Embed → ES Index           │
│  └─ Vision Pipeline   → SceneClassify → Qwen-VL Analyze → Associate │
├────────────────────────────────────────────────────────────────────┤
│  Storage & Async Layer                                              │
│  ├─ Elasticsearch 8.x   → 向量索引 + BM25 全文索引 + 元数据过滤       │
│  ├─ PostgreSQL           → 关系数据 (用户、贡献、审核、配置)          │
│  ├─ Redis                → FAQ 热缓存 + Celery Broker                │
│  └─ Celery Worker        → 网页抓取 / 批量入库 / LLM自动审核初筛       │
└────────────────────────────────────────────────────────────────────┘
```

### 2.2 模块化单体设计

采用模块化单体架构，一个代码仓库内按领域划分模块，业务边界清晰，后续可平滑拆分为微服务：

```
jiujingboshi/
├── api/                    # FastAPI 路由层
│   ├── public/             #   用户端路由
│   └── admin/              #   管理端路由
├── core/                   # 核心配置与依赖注入
│   ├── config.py           #   配置管理
│   ├── security.py         #   JWT 认证
│   └── dependencies.py     #   依赖注入
├── pipelines/              # LangChain Pipeline
│   ├── query/              #   RAG 问答管线
│   ├── ingest/             #   文档入库管线
│   └── vision/             #   视觉识别管线
├── services/               # 业务服务层
│   ├── knowledge.py        #   知识管理服务
│   ├── contribution.py     #   用户贡献服务
│   ├── audit.py            #   审核服务
│   ├── scraping.py         #   网页抓取服务
│   └── analytics.py        #   统计分析服务
├── models/                 # 数据模型 (SQLAlchemy)
├── schemas/                # Pydantic 请求/响应模型
├── workers/                # Celery 异步任务
├── tests/                  # 测试
├── docker/                 # Docker 配置
├── frontend/               # Vue 3 前端
│   ├── src/
│   │   ├── pages/          #   页面组件
│   │   │   ├── public/     #     用户端页面
│   │   │   └── admin/      #     管理端页面
│   │   ├── components/     #   可复用组件
│   │   │   ├── chat/       #     对话相关组件
│   │   │   ├── agent/      #     Agent 扩展槽 (后期)
│   │   │   └── shared/     #     通用组件
│   │   ├── stores/         #   Pinia 状态管理
│   │   └── api/            #   API 请求层
│   └── ...
└── docs/                   # 文档
```

---

## 3. 核心 Pipeline 设计

### 3.1 Query Pipeline（RAG 问答管线）

```
用户输入 query + filters (可选 alcohol_type, category)
  │
  ├─ [Step 1] FAQ Interceptor (Redis 语义缓存)
  │   ├─ query → Qwen Embedding → Redis 向量搜索 (余弦相似度)
  │   ├─ 相似度 > 0.95 → 直接返回缓存答案 ✅ (响应 < 100ms)
  │   └─ 未命中 → 继续
  │
  ├─ [Step 2] Query Rewrite (多轮对话独立化改写)
  │   ├─ ChatHistory (最近5轮) + 当前问题 → DeepSeek 改写
  │   └─ 例: "那茅台呢？" → "那茅台酒是哪一年创立的？"
  │
  ├─ [Step 3] Hybrid Retrieval (ES 混合检索)
  │   ├─ Dense (语义): query → Qwen Embedding → ES kNN (top_k=10)
  │   ├─ Sparse (关键词): query → ES BM25 (top_k=10)
  │   └─ Fusion: Reciprocal Rank Fusion (RRF) → top 15
  │
  ├─ [Step 4] Metadata Filtering
  │   └─ ES filter: { alcohol_type, category, status: "published" }
  │
  ├─ [Step 5] ReRanker 精排 (BGE-Reranker-v2-m3)
  │   └─ Cross-encoder 重排序 → top 5 最相关 chunks
  │
  ├─ [Step 6] Context Assembly
  │   ├─ 拼接 top-5 chunks 的 chunk_text (含上下文前缀)
  │   ├─ 去重 (同一文档同一段落只保留最高分)
  │   └─ 限制总 context ≤ 4000 tokens
  │
  ├─ [Step 7] Generate (DeepSeek Chat, Streaming SSE)
  │   ├─ System Prompt:
  │   │   "你是酒经博士，一位精通全球酒类知识的专家…
  │   │    1. 基于提供的参考文档，不编造信息
  │   │    2. 使用自然亲切的中文，适当引用专业术语
  │   │    3. 回答结尾附上参考来源"
  │   ├─ User Prompt: "参考文档:\n{context}\n\n用户问题: {query}"
  │   └─ 流式 SSE → 前端逐字显示
  │
  ├─ [Step 8] Post-process
  │   ├─ 解析引用标注 → 来源卡片
  │   ├─ 存入 Redis FAQ Cache (query_vector → answer + sources)
  │   ├─ 健康饮酒提醒检查 (见 §8)
  │   └─ 异步记录查询日志
  │
  └─→ 返回用户
```

### 3.2 Ingest Pipeline（文档入库管线）

```
文档输入 (预置/网页抓取/用户上传)
  │
  ├─ [Step 0] 来源路由
  │   ├─ prebuilt → 直接入库 (已审核)
  │   └─ scraped / user_upload → 先写 contributions 表，审核通过后触发入库
  │
  ├─ [Step 1] Load & Parse
  │   ├─ PDF 电子版 → Unstructured (hi_res + layout_detection)
  │   │   ├─ 检测双栏/单栏布局 → 按阅读顺序重建文本流
  │   │   └─ 图文混排 → 分离文本块和图片块，图片传给 Qwen-VL
  │   ├─ PDF 扫描件 → pdf2image (300 DPI) → PaddleOCR + PP-Structure
  │   │   └─ 文档预处理 (纠偏/去噪) + 表格识别 + 布局分析
  │   ├─ TXT/MD/Word → LangChain Document Loaders
  │   ├─ 网页 → WebBaseLoader / PlaywrightURLLoader
  │   └─ 图片 → Qwen-VL 提取文字描述
  │
  ├─ [Step 2] Clean & Normalize
  │   ├─ 去 HTML 标签/广告文本/页眉页脚
  │   ├─ 空行归一化、全角半角统一
  │   └─ 图片描述文本归位到文档流的相应位置
  │
  ├─ [Step 3] Structure Analysis
  │   ├─ 构建文档结构树 (标题层级检测: H1→H2→H3→段落)
  │   ├─ 元数据提取:
  │   │   ├─ LLM 辅助分类 → alcohol_type + category + keywords
  │   │   └─ 来源信息: source_type, source_url, uploaded_by
  │   └─ 生成文档级摘要 (2-3 句, 存入 Document Summary Index)
  │
  ├─ [Step 4] Smart Chunking
  │   ├─ 策略: 按自然段落边界切分 → 段内语义断点检测
  │   ├─ Token 上限: ~800 tokens/chunk (中文约 400 字/块)
  │   ├─ Overlap: 上一 chunk 最后 2 句 (上下文桥接)
  │   └─ 硬上限: 800 tokens → 合并相邻 chunk → 软上限触发语义断点
  │
  ├─ [Step 5] Context Enrichment (智能路由)
  │   ├─ 评估文档结构完整性 (标题层级清晰度 40% + 段落边界 35% + 元数据丰富度 25%)
  │   ├─ 评分 ≥ 阈值(默认 70 分, 可配置) → TemplateContextEnricher (规则模板注入)
  │   └─ 评分 < 阈值 → LLMContextEnricher (LLM生成上下文前缀, 仅此文档)
  │
  ├─ [Step 6] Embed & Index
  │   ├─ Qwen text-embedding-v3 → 1024维向量
  │   ├─ ES chunks index:
  │   │   ├─ chunk_text: 含上下文前缀的完整文本 (BM25 索引)
  │   │   ├─ chunk_vector: 1024d dense_vector (cosine 相似度)
  │   │   └─ metadata: { document_id, section_path, alcohol_type,
  │   │                   category, keywords, source_type, status }
  │   └─ ES documents index: 文档级摘要索引 (粗粒度匹配)
  │
  └─→ 入库完成
```

### 3.3 Vision Pipeline（多模态图像识别）

```
图片/视频帧输入
  │
  ├─ [Step 1] Scene Classification (Qwen-VL 自动判断场景)
  │   ├─ 🏷️ 酒标识别    → LabelRecognition
  │   ├─ 🏭 酒厂/产区    → BreweryRecognition
  │   ├─ 🎪 酒类活动    → EventRecognition
  │   ├─ 🛠️ 酿造工具    → ToolRecognition
  │   ├─ 🍷 品鉴场景    → TastingRecognition
  │   └─ 📜 酒类文物    → HeritageRecognition
  │
  ├─ [Step 2] 分场景 Prompt 分析
  │
  │   🏷️ 酒标识别:
  │   "提取: 品牌名、酒种类型、产地、年份、酒精度、等级、生产批号"
  │
  │   🏭 酒厂/产区识别:
  │   "识别: 酒厂名称、所在地、建筑风格、窖池规模、
  │    储酒容器类型(橡木桶/陶坛/不锈钢罐)、可推断的产能和历史信息"
  │
  │   🎪 酒类活动识别:
  │   "识别: 活动类型(品鉴会/酒展/拍卖/封坛大典/开酿节)、主办方、
  │    参展品牌、活动规模、是否有行业影响力的评选或发布"
  │
  │   🛠️ 酿造工具识别:
  │   "识别: 工具/设备名称、用途(制曲/发酵/蒸馏/过滤/灌装)、
  │    适用酒种、传统工艺vs现代设备、工作原理简述"
  │
  │   🍷 品鉴场景:
  │   "分析: 酒体色泽(年份推断)、挂杯情况(酒精度/糖度推断)、
  │    气泡形态(起泡酒品质)、杯型选用是否得当"
  │
  │   📜 酒类文物:
  │   "识别: 文物年代/朝代、出土地点、与何种酒类文化相关、
  │    历史意义、现藏何处"
  │
  ├─ [Step 3] 结构化输出
  │   └─ JSON: { scene_type, entities[], description, knowledge_links[] }
  │
  └─ [Step 4] 关联已有知识库
      └─ 识别到的品牌/工具/活动 → ES 检索知识库中相关内容 → 附在回答里
```

### 3.4 Chunk 示例（Template Context Enrichment）

```
用户问题: 「茅台和郎酒的工艺有什么区别？」

ES 混合检索命中:

┌─ Chunk #2 (chunk_id: doc_2023_001_chunk_002) ─────────────────┐
│ chunk_text:                                                     │
│   [文档] 《中国白酒品鉴指南（第二版）》| 作者: 张某某 | 出版: 2023 │
│   [章节] 第一章 酱香型白酒 → 1.1 贵州茅台                         │
│   [类别] 白酒 > 酱香型 > 酿造工艺                                 │
│   [上文衔接] ...是世界三大蒸馏名酒之一。                           │
│   [内容] 其酿造工艺以"12987"传统工艺著称，即一年一个生产周期、     │
│   两次投料、九次蒸煮、八次发酵、七次取酒。整个过程历时五年，        │
│   其中包括至少三年的陶坛贮存老熟。                                 │
│                                                                  │
│ metadata: { doc_id: "doc_2023_001", alcohol_type: "baijiu",      │
│             alcohol_subtype: "酱香型", keywords: ["茅台","12987"] }│
└──────────────────────────────────────────────────────────────────┘

┌─ Chunk #5 (chunk_id: doc_2023_001_chunk_005) ─────────────────┐
│ chunk_text:                                                     │
│   [文档] 《中国白酒品鉴指南（第二版）》| 作者: 张某某 | 出版: 2023 │
│   [章节] 第一章 酱香型白酒 → 1.2 四川郎酒                         │
│   [类别] 白酒 > 酱香型 > 酿造工艺                                 │
│   [上文衔接] ...共享赤水河流域的独特生态环境...                    │
│   [内容] 郎酒采用与茅台类似的"四高两长"工艺（高温制曲、高温堆积、  │
│   高温发酵、高温馏酒，生产周期长、贮存时间长），但在曲药配比和       │
│   窖池管理上有所不同，形成了"酱香突出、陈香舒适、醇厚净爽、         │
│   回味悠长"的独特风格。                                           │
│                                                                  │
│ metadata: { doc_id: "doc_2023_001", alcohol_type: "baijiu",      │
│             alcohol_subtype: "酱香型", keywords: ["郎酒","四高两长"]}│
└──────────────────────────────────────────────────────────────────┘

LLM 生成答案（带引用）:
> 茅台与郎酒在酿造工艺上的主要区别：
> 1. 工艺体系：茅台采用"12987"工艺... [1]
> 2. 曲药配比：郎酒在曲药配比和窖池管理上有所不同... [2]
>
> 🔖 参考来源:
> - [1] 《中国白酒品鉴指南》第1章 §1.1 贵州茅台 · 酿造工艺段
> - [2] 《中国白酒品鉴指南》第1章 §1.2 四川郎酒 · 工艺与风格段
```

---

## 4. 知识分类体系

```
酒类知识分类树
├── 🥃 白酒 (Baijiu)
│   ├── 香型       → 酱香/浓香/清香/米香/兼香/凤香/特香/豉香/芝麻香/老白干/馥郁香/董香
│   ├── 品牌       → 茅台/五粮液/泸州老窖/汾酒/洋河/剑南春/古井贡酒/郎酒/习酒/水井坊...
│   ├── 酿造工艺   → 制曲/发酵/蒸馏/陈酿/勾调
│   ├── 品鉴指南   → 观色/闻香/品味/空杯留香
│   └── 历史文化   → 起源/典故/名人轶事/诗词酒文化
│
├── 🍷 葡萄酒 (Wine)
│   ├── 品种       → 赤霞珠/梅洛/黑皮诺/霞多丽/雷司令/长相思...
│   ├── 产区       → 波尔多/勃艮第/纳帕/宁夏/烟台...
│   ├── 酿造工艺   → 浸皮/发酵/陈年/装瓶
│   ├── 品鉴指南   → 观色/摇杯/闻香/品味
│   └── 餐酒搭配   → 中餐搭配/西餐搭配
│
├── 🍺 啤酒 (Beer)
│   ├── 类型       → 拉格/艾尔/IPA/世涛/小麦/酸啤/波特...
│   ├── 品牌       → 青岛/雪花/精酿品牌...
│   ├── 酿造工艺   → 糖化/煮沸/发酵/熟成/干投酒花
│   └── 品鉴指南   → 外观/泡沫/香气/口感
│
├── 🥃 威士忌 (Whisky)
│   ├── 产区       → 苏格兰/爱尔兰/美国/日本/中国台湾...
│   ├── 类型       → 单一麦芽/调和/波本/黑麦...
│   ├── 酿造工艺   → 发麦/糖化/发酵/蒸馏/桶陈
│   └── 品鉴指南   → 色泽/香气/口感/余韵
│
├── 🍶 清酒 (Sake)
│   ├── 等级       → 大吟酿/吟酿/纯米/本酿造...
│   ├── 酿造工艺   → 精米/洗米/蒸米/制麴/发酵/压榨
│   └── 品鉴指南   → 熏酒/爽酒/醇酒/熟酒分类
│
├── 🍸 其他烈酒 (Spirits)
│   ├── 白兰地     → 干邑/雅文邑...
│   ├── 伏特加/金酒/朗姆酒/龙舌兰
│   └── 鸡尾酒     → 经典配方/现代创新 (后期 Agent 扩展)
│
└── 📋 通用知识
    ├── 健康饮酒    → 适量标准/注意事项
    ├── 酒器鉴赏    → 杯型/醒酒器/开瓶器
    └── 法律法规    → 禁酒令/酒税法/未成年人保护
```

---

## 5. API 设计

### 5.1 用户端 API

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/auth/login` | 用户登录 (返回 JWT) |
| POST | `/api/auth/register` | 用户注册 |
| POST | `/api/chat` | RAG 问答 (SSE 流式响应) |
| POST | `/api/chat/vision` | 图片酒标/酒厂/工具识别 |
| GET | `/api/knowledge/tree` | 知识分类树 (浏览用) |
| GET | `/api/knowledge/search` | 简单知识搜索 |
| POST | `/api/contribute/text` | 提交文字知识贡献 |
| POST | `/api/contribute/upload` | 上传文档贡献 |
| GET | `/api/contribute/my` | 我的贡献记录 + 审核状态 + 驳回原因 |
| GET | `/api/faq/hot` | 热门问题列表 |

### 5.2 管理端 API (需 JWT + admin role)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/knowledge/list` | 知识库条目列表 (分页+筛选) |
| PUT | `/api/admin/knowledge/{id}` | 编辑知识条目 |
| DELETE | `/api/admin/knowledge/{id}` | 下架知识条目 |
| POST | `/api/admin/scrape` | 提交网页抓取任务 |
| GET | `/api/admin/scrape/tasks` | 抓取任务列表 + 状态 |
| GET | `/api/admin/audit/queue` | 审核队列 (分页+筛选) |
| POST | `/api/admin/audit/{id}/approve` | 通过审核 → 触发入库 |
| POST | `/api/admin/audit/{id}/reject` | 驳回 (附原因) |
| PUT | `/api/admin/audit/{id}/edit` | 修改后通过 |
| GET | `/api/admin/analytics/overview` | 统计概览 |
| GET | `/api/admin/analytics/queries` | 查询热榜 |
| GET | `/api/admin/analytics/coverage` | 知识覆盖率 |

### 5.3 核心 API 示例

#### `POST /api/chat` (SSE 流式)

```
Response Stream:
  event: faq_hit       data: {"hit": false}
  event: thinking      data: {"step": "retrieving", "found": 5}
  event: token         data: {"content": "茅台酒起源于..."}
  event: citation      data: {"sources": [{"doc_title": "...", "section": "§1.1", "summary": "..."}]}
  event: done          data: {"conversation_id": "conv_xxx", "tokens_used": 420}
```

---

## 6. 数据模型 (核心表)

### PostgreSQL

| 表名 | 用途 | 核心字段 |
|------|------|---------|
| `users` | 用户 | id, username, password_hash, role(user/admin), created_at |
| `contributions` | 知识贡献 | id, contributor_id, title, content, category, source_type, status(pending/approved/rejected), auto_score, reject_reason, reviewer_id, created_at, reviewed_at |
| `knowledge_documents` | 文档元数据 | id, title, author, source_type, source_url, alcohol_type, category, status, summary, doc_metadata(JSONB), created_at |
| `knowledge_items` | 知识条目(对应ES chunks) | id, document_id, chunk_index, chunk_text, chunk_vector_id, status, created_at |
| `scrape_tasks` | 抓取任务 | id, url, status, result_summary, created_by, created_at, completed_at |
| `audit_logs` | 审核日志 | id, contribution_id, action, reviewer_id, reason, created_at |
| `query_logs` | 查询日志 | id, user_id, query, faq_hit, tokens_used, created_at |
| `conversations` | 对话记录 | id, user_id, title, created_at |
| `messages` | 消息记录 | id, conversation_id, role, content, sources(JSONB), created_at |
| `faq_cache` | FAQ 缓存(Redis) | key: query_vector, value: {answer, sources, hit_count, created_at} |

---

## 7. 预置知识获取方案

### 7.1 数据源

| 来源 | 覆盖品类 | 数据类型 | 获取方式 | 质量 |
|------|---------|---------|---------|:--:|
| 中文维基百科 | 白酒品牌、酿造工艺、酒类文化 | 结构化 Wiki 文本 | `wikipedia-api` Python 库 | ⭐⭐⭐⭐ |
| OpenFoodFacts | 葡萄酒、啤酒、烈酒 (300万+ 商品) | JSON (酒名/产地/酒精度) | 免费 REST API | ⭐⭐⭐ |
| Open Brewery DB | 全球啤酒厂/精酿 | JSON (厂名/地址/类型) | 免费 API | ⭐⭐⭐ |
| TheCocktailDB | 600+ 鸡尾酒配方 | JSON (配方/步骤/图片) | 免费 API | ⭐⭐⭐ |
| Whisky Hunter | 威士忌拍卖/蒸馏厂数据 | JSON (品牌/年份/价格) | 免费 API | ⭐⭐⭐ |
| 英文维基百科 | 葡萄酒产区/威士忌/清酒 | 结构化 Wiki 文本 | `wikipedia-api` | ⭐⭐⭐⭐ |
| 自建种子数据 | 中国白酒核心知识 (香型体系/品牌) | 手工 Markdown | 手动编写 | ⭐⭐⭐⭐⭐ |

### 7.2 分批入库计划

| 批次 | 内容 | 数量 | 方式 |
|------|------|------|------|
| 第一批 | 中国白酒核心 (12 香型 + 10 大品牌 + 酿造工艺通识) + 葡萄酒入门 | 50-100 篇 | 手工编写 Markdown |
| 第二批 | 中文维基百科酒类分类树 + OpenFoodFacts + Open Brewery DB | 200-500 条 | 爬虫自动 |
| 第三批 | 英文维基翻译 + TheCocktailDB + Whisky Hunter | 100-300 条 | 爬虫 + LLM 翻译 |

---

## 8. 健康合规提醒

```
触发规则:
  - 用户连续 3 次查询涉及高度酒 (>40% vol) → 温和提醒
  - 用户查询内容包含 "喝醉" "醉酒" "拼酒" 等 → 友情提示

API 响应字段: health_reminder (nullable string)

示例提醒:
  "🍃 酒经博士温馨提示：小酌怡情，大饮伤身。根据《中国居民膳食指南》，
   成年男性每日酒精摄入不超过 25g（约 50 度白酒 50ml），女性不超过 15g。
   未成年人、孕妇、驾驶员请勿饮酒。"
```

---

## 9. 审核流程

```
用户贡献/网页抓取 → contributions 表 (status: pending_review)
  │
  ├─ [自动初筛] Celery Worker + LLM
  │   ├─ 事实一致性检查 (与知识库已有内容交叉验证)
  │   ├─ 广告/低质内容检测
  │   ├─ 敏感内容过滤
  │   └─ → auto_score (0-100) + auto_verdict (建议通过/建议驳回)
  │
  ├─ [人工审核] 管理端 /admin/audit
  │   ├─ 通过   → 触发 Ingest Pipeline → ES 入库 (status: published)
  │   ├─ 修改后通过 → 编辑内容 → Ingest Pipeline
  │   └─ 驳回   → 填写原因 → 用户可在 /contribute/my 查看
  │
  └─ 审核日志 → audit_logs 表
```

---

## 10. 前端设计

### 10.1 路由结构

```
用户端 (Public) — 需登录 (JWT)
├─ /chat              → 💬 酒类知识对话 (核心)
├─ /contribute        → ✍️ 知识贡献提交
│   ├─ /contribute/text  → 文字知识贡献
│   └─ /contribute/upload → 文档上传
├─ /contribute/my     → 📋 我的贡献 + 审核状态 + 驳回原因

管理端 (Admin) — 需 JWT + admin role
├─ /admin/knowledge   → 📚 知识库管理 (浏览/编辑/下架)
├─ /admin/scrape      → 🌐 网页抓取任务管理
├─ /admin/audit       → ✅ 审核队列
├─ /admin/analytics   → 📊 统计分析
└─ /admin/agents      → 🤖 Agent 管理 (后期扩展占位)
```

### 10.2 Agent 插件机制 (后期扩展)

前端预留 Agent 注册中心 + 插件槽，后续新增 Agent 只需注册一个配置对象：

```typescript
interface AgentPlugin {
  id: string
  name: string
  icon: string
  description: string
  contextPanel?: Component       // Agent 专属 UI 面板
  inputEnhancer?: {               // 输入增强
    acceptFileTypes?: string[]
    placeholder?: string
    quickPrompts?: string[]
  }
  messageRenderer?: Component    // 自定义消息渲染
}
```

---

## 11. 测试策略

| 层级 | 内容 | 工具 |
|------|------|------|
| 单元测试 | Chunk 切分逻辑、ContextEnricher 模板注入、RRF 融合排序、FAQ 拦截器 | `pytest` |
| Pipeline 集成测试 | Ingest Pipeline 端到端、Query Pipeline 端到端 | `pytest` + ES 测试容器 |
| 检索质量评估 | RAGAS: Context Relevancy、Answer Faithfulness、Answer Relevancy | `ragas` + 50 条手工 QA 对 |
| API 集成测试 | /chat, /contribute, /audit 核心接口 | `httpx` + `pytest-asyncio` |
| 前端 E2E | 对话流程、上传流程、审核流程 | `playwright` |

---

## 12. 部署方案

### 12.1 开发/个人部署 (Docker Compose)

```yaml
services:
  fastapi:         # FastAPI 主服务
  celery-worker:   # 异步任务
  celery-beat:     # 定时任务 (FAQ缓存淘汰等)
  elasticsearch:   # ES 8.x 单节点
  postgres:        # PostgreSQL
  redis:           # FAQ缓存 + Celery Broker
  vue-frontend:    # Nginx + Vue 静态文件
  reranker:        # BGE-Reranker-v2-m3 服务
```

### 12.2 云端部署预留

- FastAPI → 容器化 (阿里云 ECS / 任意 K8s)
- ES → ES Cloud / 阿里云 ES 托管版
- PG → 云数据库 RDS
- Redis → 云 Redis
- 前端 → CDN + OSS 静态托管

---

## 13. 模型选型总览

| 环节 | 模型 | 厂商 | 调用方式 |
|------|------|------|---------|
| Embedding | text-embedding-v3 (1024d) | Qwen (Tongyi) | `TongyiEmbeddings` |
| Chat 生成 | DeepSeek-V3 | DeepSeek | `ChatDeepSeek` |
| Vision 识别 | Qwen-VL-Max | Qwen (Tongyi) | `ChatTongyi` (model="qwen-vl-max") |
| ReRanker | BGE-Reranker-v2-m3 | BAAI (本地) | 本地服务调用 |
| OCR | PaddleOCR + PP-Structure | Baidu (本地) | 本地 Python 库 |
| PDF 解析 | Unstructured | Unstructured.io (本地) | Python 库 |

---

## 14. 非功能需求

| 维度 | 目标 |
|------|------|
| FAQ 缓存命中延迟 | < 100ms |
| 完整 RAG 问答延迟 | < 5s (端到端) |
| 流式首 token 延迟 | < 1.5s |
| 单文档入库时间 | < 30s (含 OCR 的扫描件 < 2min) |
| 并发用户 | 初期支持 10 并发查询 |
| 知识库容量 | 初期 1000+ 文档, 5000+ chunks |

---

> **下一步**: 待用户审核设计文档，确认后进入实现计划编写阶段。
