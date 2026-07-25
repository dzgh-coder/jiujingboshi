# ============================================================================
# 模块: workers/celery_app.py — Celery 异步任务调度器
# ============================================================================
# 【功能】创建和配置 Celery 应用实例，管理异步任务的分发和执行。
#
# 【原理】
# Celery 是一个分布式任务队列，架构如下:
#   Producer (API) → Broker (Redis) → Consumer (Celery Worker) → Result Backend (Redis)
#
#   - Producer: 提交任务 (.delay() 调用) — API 服务器 (FastAPI)
#   - Broker: 消息队列 (存储待执行的任务) — Redis
#   - Consumer: 执行任务的工作进程 — celery -A backend.workers worker
#   - Result Backend: 存储任务结果 — Redis (同上)
#
# 【为什么需要 Celery】
#   - 网页抓取 (scrape_url): 可能需要几十秒 → 不能让 API 用户等待
#   - LLM 自动审核 (auto_review): 调用 DeepSeek → 需要几秒
#   - 异步执行 + 立即返回: 提升 API 响应速度
#
# 【配置项说明】
#   task_serializer="json": 用 JSON 序列化任务 (跨语言兼容)
#   task_time_limit=600: 单任务 10 分钟超时 (防止僵尸任务)
#   worker_prefetch_multiplier=1: 每个 worker 同一时间只预取 1 个任务
#     (设为 1 适合长时间运行的任务，防止任务积压)
#
# 【引用】
#   - 被 scrape_tasks.py 和 audit_tasks.py 注册任务
#   - 启动命令: celery -A backend.workers.celery_app worker --loglevel=info
# ============================================================================

from celery import Celery
from backend.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "jiujingboshi",
    # Broker: Redis 作为消息队列 — .delay() → push 到队列 → worker pop
    broker=settings.redis_url.replace("redis://", "redis://"),
    # Result Backend: Redis 存储任务执行结果 — AsyncResult 可查询状态和返回值
    backend=settings.redis_url.replace("redis://", "redis://"),
    include=[
        "backend.workers.scrape_tasks",
        "backend.workers.audit_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",        # JSON 序列化 (默认 pickle 有安全风险)
    accept_content=["json"],       # 只接受 JSON 格式
    result_serializer="json",      # 结果也用 JSON
    timezone="Asia/Shanghai",      # 时区: 北京时间
    enable_utc=True,               # 内部用 UTC 统一处理
    task_track_started=True,       # 记录任务开始状态 (可用于状态查询)
    task_time_limit=600,           # 10 分钟硬超时 — 超时强制终止
    worker_prefetch_multiplier=1,  # 不预取 — 适合长任务，防止不均衡
)
