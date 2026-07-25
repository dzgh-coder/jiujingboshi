# ============================================================================
# 模块: dependencies.py — FastAPI 外部资源依赖注入
# ============================================================================
# 【功能】为 FastAPI 依赖注入系统提供 ES 和 Redis 的客户端实例。
#         使用全局单例模式，整个应用生命周期中只创建一次连接。
#
# 【原理】
# 1. FastAPI Depends() 依赖注入：
#    - 路由函数中声明参数 `es = Depends(get_es)` 即可获得 ES 客户端
#    - 框架在调用路由处理函数前自动执行 get_es()
#    - 这是"IoC (控制反转)"的一种形式：路由函数不自己创建依赖，而是"声明需要什么"
#
# 2. 全局单例 (Global Singleton)：
#    - 模块级变量 `_es_client` / `_redis_client` 初始为 None
#    - 首次调用 get_es()/get_redis() 时创建连接对象
#    - 后续调用直接复用已创建的连接，避免重复建立 TCP 连接
#    - 所有协程共享同一个连接池 (连接池在驱动内部管理)
#
# 3. AsyncElasticsearch vs 同步 Elasticsearch：
#    - async 版本使用 asyncio 事件循环 + 非阻塞 I/O
#    - 在 FastAPI (async 框架) 中必须使用 async 版本
#    - 否则会阻塞事件循环，降低并发能力
#
# 4. Redis decode_responses=True：
#    - 默认 Redis 返回 bytes 类型
#    - decode_responses=True 自动将 bytes 解码为 str
#    - 省去每次 .decode('utf-8') 的麻烦
#
# 【逻辑】所有需要 ES 或 Redis 的模块都通过这两个函数获取客户端，
#         不直接创建，确保全应用只有一个连接池。
#
# 【引用】被以下模块引用:
#   - api/public/chat.py: 查询时获取 ES 和 Redis
#   - api/public/knowledge.py: 知识搜索时获取 ES
#   - api/admin/knowledge.py: 管理知识时获取 ES
#   - pipelines/query/pipeline.py: RAG 查询时需要两者
#   - pipelines/vision/knowledge_associator.py: 视觉识别后搜索 ES
#
# 【技术栈】elasticsearch-py[async] + redis-py[asyncio]
# ============================================================================

from elasticsearch import AsyncElasticsearch
from redis.asyncio import Redis
from backend.core.config import get_settings

settings = get_settings()

# 模块级全局变量 — 用于实现连接单例
# 【原理】Python 模块在首次 import 时初始化，后续 import 共享同一模块对象。
#         因此模块级变量天然是"进程级单例"。
_es_client: AsyncElasticsearch | None = None
"""ES 异步客户端全局单例 — None 表示尚未初始化"""

_redis_client: Redis | None = None
"""Redis 异步客户端全局单例 — None 表示尚未初始化"""


async def get_es() -> AsyncElasticsearch:
    """获取 Elasticsearch 异步客户端 (单例模式)

    【原理】懒加载 (Lazy Initialization):
      - 第一次调用时创建连接 (连接池由 elasticsearch-py 内部管理)
      - 后续调用直接返回已有实例
      - 不创建多个客户端，避免浪费资源

    【为什么是 async】FastAPI 在 asyncio 事件循环中运行，
      同步客户端会阻塞整个事件循环，导致所有请求排队等待。

    【连接配置】ES 地址来自 settings.es_host，默认 http://localhost:9200

    返回:
        全局唯一的 AsyncElasticsearch 实例
    """
    global _es_client
    if _es_client is None:
        _es_client = AsyncElasticsearch(settings.es_host)
    return _es_client


async def get_redis() -> Redis:
    """获取 Redis 异步客户端 (单例模式)

    【原理】同上，懒加载创建并缓存 Redis 客户端。
      - from_url() 从连接串解析主机、端口、数据库编号
      - decode_responses=True 自动将 bytes 转为 str

    【连接配置】Redis 地址来自 settings.redis_url，默认 redis://localhost:6379/0
      数据库编号 0 用于 FAQ 缓存和 Celery Broker。

    返回:
        全局唯一的 redis.asyncio.Redis 实例
    """
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client
