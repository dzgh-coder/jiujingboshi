# ============================================================================
# 异步任务工作进程 (workers)
# ============================================================================
# 【功能】Celery 异步任务调度，用于耗时的后台操作:
#   - celery_app.py: Celery 应用实例 + Redis 消息队列配置
#   - scrape_tasks.py: 网页抓取任务 (HTTP GET + HTML 解析)
#   - audit_tasks.py: LLM 自动审核任务 (内容质量评分)
#
# 【启动方式】celery -A backend.workers.celery_app worker --loglevel=info
#
# 【引用】被 api/admin/scrape.py 的 .delay() 异步调用
#         被 seed_data/seed_loader.py 启动时调度
# ============================================================================
