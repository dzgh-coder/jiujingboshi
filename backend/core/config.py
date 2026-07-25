# ============================================================================
# 模块: config.py — 应用全局配置
# ============================================================================
# 【功能】管理应用的全局配置参数。所有配置项都可以通过 `.env` 文件或
#         环境变量传入，提供开发/生产环境分离能力。
#
# 【原理】
# 1. Pydantic Settings 机制：
#    Pydantic 是 Python 生态中事实标准的数据校验库。`BaseSettings` 是其
#    特殊子类，它会自动从环境变量和 `.env` 文件中读取值，并按照字段名
#    自动匹配。例如 `deepseek_api_key` 字段会自动匹配环境变量
#    `DEEPSEEK_API_KEY`。
#
# 2. @lru_cache 单例模式：
#    `@lru_cache()` 是 Python 标准库 functools 提供的装饰器。
#    它会在函数第一次调用时执行并缓存结果，后续调用直接返回缓存值。
#    这里用它保证整个应用中只有一个 Settings 实例（单例模式），
#    避免重复读取 .env 文件和重复创建对象。
#
# 3. model_config：
#    Pydantic v2 的配置字典，替代了旧的 `class Config` 内嵌类。
#    - env_file: 指定环境变量文件路径
#    - env_file_encoding: 文件编码
#    - extra="ignore": 忽略 .env 中未在此定义的额外字段
#
# 【逻辑】Settings 类将所有配置集中管理，每个字段有默认值。
#         环境变量中的值会自动覆盖默认值，优先级：环境变量 > .env > 默认值。
#
# 【引用】被以下模块引用:
#   - core/security.py: JWT 密钥、过期时间
#   - core/dependencies.py: ES/Redis 连接地址
#   - core/es_setup.py: ES 索引名称
#   - db/session.py: 数据库连接串
#   - pipelines/*: LLM API Key、模型名、分块/上下文参数
#   - workers/celery_app.py: Redis Broker 地址
#   - main.py: 应用名称
#
# 【技术栈】pydantic-settings ≥ 2.0 (BaseSettings, model_config 语法)
# ============================================================================

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用全局配置，所有值从 .env 文件 / 环境变量读取

    【原理】继承 pydantic_settings.BaseSettings，它会：
      1. 先使用字段的默认值
      2. 再从 .env 文件中查找同名变量覆盖
      3. 最后从系统环境变量中查找同名变量覆盖
      优先级递增：默认值 → .env → 环境变量

    【约定】所有字段命名遵循 Python snake_case 风格 (PEP 8)。
            Pydantic 自动匹配环境变量的大写风格 (如 deepseek_api_key ↔ DEEPSEEK_API_KEY)。
    """

    # =====================================================================
    # LLM (大语言模型) 配置
    # =====================================================================
    # 【原理】DeepSeek 是对话生成模型，Qwen 是嵌入模型和视觉模型。
    #         两者分别提供 API Key，通过各自的 base_url 访问。
    #         DeepSeek 用 OpenAI 兼容接口 (https://api.deepseek.com/v1)。
    #         Qwen 通过阿里云 DashScope 平台调用 (在 embedder.py 中使用)。

    deepseek_api_key: str = ""
    """DeepSeek API 密钥 — 用于 Chat 生成层 (generator.py) 和查询改写 (query_rewriter.py)"""

    deepseek_base_url: str = "https://api.deepseek.com/v1"
    """DeepSeek API 端点 — OpenAI 兼容接口地址"""

    deepseek_model: str = "deepseek-chat"
    """DeepSeek 模型名 — 注意：实际端点可能只支持 v4 系列 (deepseek-v4-pro/flash)"""

    qwen_api_key: str = ""
    """阿里云 DashScope API 密钥 — 用于 Embedding (DashScopeEmbeddings) 和 Vision (Qwen-VL)"""

    qwen_embedding_model: str = "text-embedding-v3"
    """Qwen 嵌入模型名 — 输出 1024 维向量"""

    # =====================================================================
    # Elasticsearch 配置
    # =====================================================================
    # 【原理】ES 8.x 同时承担向量检索 (dense_vector kNN) 和全文检索 (BM25)，
    #         是本系统的"单一检索引擎"。jjk_chunks 存分块级别数据，
    #         jjk_documents 存文档级别摘要。

    es_host: str = "http://localhost:9200"
    """Elasticsearch 服务地址 — 默认本机 9200 端口"""

    es_index_chunks: str = "jjb_chunks"
    """chunks 索引名 — 存储每个文本块的向量和元数据，是检索的主数据源"""

    es_index_documents: str = "jjb_documents"
    """documents 索引名 — 存储文档摘要向量，用于高层级语义匹配"""

    # =====================================================================
    # PostgreSQL 配置
    # =====================================================================
    # 【原理】使用 asyncpg 驱动实现异步数据库操作。
    #         asyncpg 是 Python 生态中性能最好的 PostgreSQL 异步驱动 (纯 Python 实现)。

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/jiujingboshi"
    """数据库连接串 — 格式: postgresql+asyncpg://用户:密码@主机:端口/数据库名"""

    # =====================================================================
    # Redis 配置
    # =====================================================================
    # 【原理】Redis 承担两个角色:
    #   1. FAQ 语义缓存 — 键值对存储高频问题向量和答案，命中后跳过完整 RAG 流程
    #   2. Celery 消息队列 — 异步任务 (网页抓取、自动审核) 的 Broker

    redis_url: str = "redis://localhost:6379/0"
    """Redis 连接串 — 数据库编号 0"""

    redis_faq_index: str = "jjb_faq"
    """FAQ 缓存的 Redis 键前缀 — 实际键格式为 jjb_faq:{uuid}"""

    faq_similarity_threshold: float = 0.95
    """FAQ 语义缓存命中阈值 — 用户查询向量与缓存向量的余弦相似度 ≥ 0.95 才命中"""

    # =====================================================================
    # JWT (JSON Web Token) 认证配置
    # =====================================================================
    # 【原理】JWT 是一种无状态认证机制：
    #   1. 用户登录 → 服务端生成一个包含用户信息的 Token (签名防篡改)
    #   2. 客户端在请求头 Authorization: Bearer <token> 中携带
    #   3. 服务端用密钥验签，从 Token 中提取用户身份
    #   无状态 = 服务端不需要存储 session，适合分布式部署。

    jwt_secret_key: str = "change-me-in-production"
    """JWT 签名密钥 — 生产环境必须更换为随机强密钥！"""

    jwt_algorithm: str = "HS256"
    """JWT 签名算法 — HMAC-SHA256 对称加密"""

    jwt_expire_minutes: int = 1440
    """JWT 过期时间 (分钟) — 1440 = 24 小时"""

    # =====================================================================
    # ReRanker 配置
    # =====================================================================
    # 【原理】ReRanker 是检索流程的精确排序阶段：
    #   混合检索 (粗排) 从 ES 召回 top_k=10 → ReRanker (精排) 保留 top_k=5
    #   使用 BGE-Reranker-v2-m3 交叉编码器，比向量相似度更准确但更慢。
    #   独立为 HTTP 服务便于资源隔离和独立扩缩容。

    reranker_url: str = "http://localhost:8090/rerank"
    """ReRanker HTTP 服务地址 — 本地 8090 端口"""

    # =====================================================================
    # 应用通用配置
    # =====================================================================

    app_name: str = "酒经博士"
    """应用名称 — 显示在 Swagger 文档标题和 /health 端点"""

    debug: bool = True
    """调试模式 — True 时打印 SQL 语句，生产环境应设为 False"""

    chunk_size: int = 800
    """文档分块大小 (token 数) — 影响检索粒度和生成上下文长度"""

    chunk_overlap: int = 100
    """相邻块重叠 token 数 — 防止关键信息被切分到两个块之间"""

    context_max_tokens: int = 4000
    """LLM 上下文窗口上限 — 控制送进模型的文档总量，防止超过模型限制"""

    context_enricher_threshold: float = 70.0
    """上下文注入策略阈值 — 文档结构评分 ≥70 用模板注入，<70 用 LLM 注入"""

    # =====================================================================
    # 健康饮酒提醒触发条件
    # =====================================================================
    # 【原理】后处理器 (post_processor.py) 在每次生成回答后检查:
    #   1. 用户消息是否含有拼酒/醉酒等高风险关键词 → 立即触发提醒
    #   2. 用户连续 N 次查询高度酒 (≥40°) → 触发提醒并重置计数器
    #   这是一个社会责任功能 (CSR)，与核心 RAG 逻辑解耦。

    high_abv_threshold: float = 40.0
    """高度酒阈值 (体积百分比) — ≥40% vol 视为高度酒"""

    high_abv_consecutive: int = 3
    """连续高度酒查询触发阈值 — 连续 N 次高度酒查询后提醒"""

    binge_keywords: list[str] = ["喝醉", "醉酒", "拼酒", "灌酒", "酗酒"]
    """高风险饮酒关键词 — 命中任一立即触发健康提醒"""

    # ------------------------------------------------------------------
    # Pydantic v2 配置
    # ------------------------------------------------------------------
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}
    """Pydantic 模型配置:
       - env_file: 从项目根目录的 .env 读取环境变量
       - env_file_encoding: UTF-8 编码
       - extra="ignore": 忽略未定义的环境变量，避免报错
    """


@lru_cache()
def get_settings() -> Settings:
    """获取全局 Settings 单例

    【原理】`@lru_cache()` 是 functools 提供的 LRU (Least Recently Used) 缓存装饰器。
       - 不带参数调用 lru_cache() 表示无限缓存 (maxsize=None)
       - 函数第一次被调用时，执行 Settings() 创建实例
       - 后续调用直接返回缓存的实例，不会重复创建

    【为什么用单例】
       - Settings() 的构造过程涉及读取文件和环境变量，有 I/O 开销
       - 整个应用只需要一组配置，单例保证一致性
       - FastAPI 依赖注入系统中每次 `get_settings()` 调用都拿到同一个实例
    """
    return Settings()
