# ============================================================================
# 服务: scrape_service.py — 网页抓取任务管理服务
# ============================================================================
# 【功能】管理网页抓取任务的全生命周期: 创建、查询、状态更新。
#         注意: 实际抓取由 Celery Worker 异步执行 (workers/scrape_tasks.py)。
#
# 【原理】同步任务创建 + 异步任务执行:
#   1. 同步 (本服务): 在 API 请求内创建 ScrapeTask 记录 (status=pending)
#      → 立即返回给前端 (毫秒级响应)
#   2. 异步 (scrape_tasks.py): Celery Worker 从 Redis 队列取任务
#      → 后台执行 HTTP 抓取 + HTML 解析 (秒级/分钟级)
#      → 通过 update_status() 更新任务进度
#
# 【为什么拆分为同步+异步?】
#   抓取网页是耗时操作:
#     - 网络请求: 1-30 秒 (取决于目标网站响应速度)
#     - HTML 解析: 0.1-1 秒
#     - 文本提取: 0.1 秒
#   如果同步执行 → API 响应时间 30+ 秒 → 超时 + 用户体验差
#   用 Celery 异步 → API 毫秒级响应 + Worker 后台默默完成
#
# 【状态转换流程】
#   pending → Worker 拾取 (隐式) → 抓取中... → completed/failed
#
# 【引用】
#   - 被 api/admin/scrape.py 调用 (创建任务 + 查询列表)
#   - 被 workers/scrape_tasks.py 的 update_scrape_task_status 辅助函数调用
#   - 使用 models/scrape_task.py (ScrapeTask, ScrapeTaskStatus)
# ============================================================================

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus


class ScrapeService:
    """爬虫任务管理服务 — 任务的 CRUD + 状态生命周期管理

    【职责边界】
      - 本服务负责: 任务记录的创建和查询
      - 本服务不负责: 实际的 HTTP 抓取 (由 workers/scrape_tasks.py 负责)
      这确保了"管理"和"执行"的分离。
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_task(self, url: str, created_by: str) -> ScrapeTask:
        """创建新的抓取任务 — 状态为 pending

        【流程】
          1. 创建 ScrapeTask 对象 (status=pending)
          2. db.add + flush → 写入数据库 → 获得 task.id
          3. 返回 ScrapeTask 对象给调用方
          4. 调用方通过 scrape_url.delay() 提交 Celery 异步任务

        参数:
            url: 待抓取的网页 URL (会做基本的格式校验)
            created_by: 管理员用户 UUID (用于审计追溯)

        返回:
            新创建的 ScrapeTask ORM 对象 (含自动生成的 UUID)
        """
        task = ScrapeTask(
            id=str(uuid.uuid4()),
            url=url,
            status=ScrapeTaskStatus.pending,  # 新建任务默认等待执行
            created_by=created_by,
        )
        self.db.add(task)
        await self.db.flush()  # 触发 INSERT → 获得完整的 ORM 对象
        return task

    async def get_tasks(
        self,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> dict:
        """获取所有爬虫任务列表 — 支持按状态筛选和分页

        【排序】按创建时间降序 — 最新提交的任务在最上面

        【参数】
          page: 分页号 (从 1 开始)
          page_size: 每页条数 (默认 20)
          status_filter: 可选状态筛选 (pending/running/completed/failed)

        【返回】{total, page, page_size, items: [ScrapeTask, ...]}
        """
        stmt = select(ScrapeTask)

        if status_filter:
            stmt = stmt.where(ScrapeTask.status == status_filter)

        # 计数 — 子查询方式避免两次构建相同的查询条件
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # 分页 + 排序 (最新的在前面)
        offset = (page - 1) * page_size
        stmt = stmt.order_by(ScrapeTask.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        tasks = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(tasks),
        }

    async def update_status(
        self, task_id: str, status: ScrapeTaskStatus, result_summary: str | None = None
    ) -> ScrapeTask | None:
        """更新爬虫任务状态 — 由 Celery Worker 在执行过程中调用

        【调用时机】
          - 抓取开始 → status=running
          - 抓取完成 → status=completed + result_summary="成功抓取..."
          - 抓取失败 → status=failed + result_summary="连接超时: ..."

        【实现】先 SELECT 获取 ORM 对象 → 修改属性 → flush
                这种方式比 UPDATE 语句更"ORM 友好" (触发 ORM 事件和验证)

        参数:
            task_id: 任务 UUID
            status: 新状态 (running/completed/failed)
            result_summary: 可选结果摘要 (成功时写入概要，失败时写入错误)

        返回:
            更新后的 ScrapeTask ORM 对象；任务不存在则返回 None
        """
        result = await self.db.execute(
            select(ScrapeTask).where(ScrapeTask.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            return None

        task.status = status
        if result_summary is not None:
            task.result_summary = result_summary
        await self.db.flush()
        return task
