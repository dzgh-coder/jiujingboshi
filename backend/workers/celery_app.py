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
