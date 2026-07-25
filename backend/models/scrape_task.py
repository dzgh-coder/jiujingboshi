# ============================================================================
# 模块: models/scrape_task.py — 爬虫任务 ORM 模型
# ============================================================================
# 【功能】定义管理端提交网页抓取任务的数据表。记录抓取请求的生命周期。
#
# 【原理】异步任务生命周期 (状态机):
#   管理员提交 URL → pending → Celery Worker 拾取 → running
#   → 抓取成功/失败 → completed / failed
#   ScrapeTask 在 PG 中记录状态，Celery 在后台执行实际抓取。
#
# 【状态转换图】
#   pending ─(Worker 拾取)─→ running ─(抓取完成)─→ completed
#   pending ─(Worker 拾取)─→ running ─(抓取失败)─→ failed
#   每个状态转换记录时间戳 (created_at → completed_at)
#
# 【与 Contribution 的关系】
#   抓取成功后:
#   1. scrape_url 任务提取网页文本
#   2. 创建 Contribution (source_type=scraped)
#   3. 触发 auto_review_contribution (LLM 初筛)
#   4. ScrapeTask 标记为 completed
#
# 【引用】
#   - 被 api/admin/scrape.py 用于创建和查询任务
#   - 被 workers/scrape_tasks.py 用于更新任务状态
#
# 【技术栈】SQLAlchemy 2.0 Enum + UUID 主键
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ScrapeTaskStatus(str, enum.Enum):
    """爬虫任务状态枚举 — 定义任务生命周期的四个状态"""
    pending = "pending"       # 等待执行 — Celery Worker 尚未拾取
    running = "running"       # 执行中 — Worker 正在抓取网页
    completed = "completed"   # 已完成 — 网页内容成功提取并创建了 Contribution
    failed = "failed"         # 失败 — 网络错误或内容无法提取


class ScrapeTask(Base):
    """爬虫任务 ORM 模型 — 映射到 scrape_tasks 表

    【逻辑】每条记录是管理员提交的一次网页抓取请求。
           状态由 Celery Worker 异步更新，不占用 API 请求时间。
    """
    __tablename__ = "scrape_tasks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """任务主键 — UUID v4, 全局唯一"""

    url: Mapped[str] = mapped_column(
        String(2048), nullable=False
    )
    """待抓取的网页 URL — 最长 2048 字符 (RFC 7230 推荐的 URL 最大长度)
       【校验】前端和 API 层应验证 URL 格式的有效性"""

    status: Mapped[ScrapeTaskStatus] = mapped_column(
        SAEnum(ScrapeTaskStatus),
        default=ScrapeTaskStatus.pending,
        nullable=False
    )
    """任务状态 — 由 Celery Worker 在执行过程中更新
       【默认】pending — 新创建的任务等待 Worker 拾取"""

    result_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    """结果摘要 — 完成时写入抓取概要，失败时写入错误信息
       【示例】成功: "成功抓取，标题: 茅台酿造工艺，内容长度: 5432 字符"
               失败: "连接超时: Connection timed out" """

    created_by: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    """提交者 ID — 管理员用户 UUID
       【用途】审计追溯 — 谁提交了这个抓取任务"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """任务创建时间 — 数据库端自动填充"""

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    """任务完成时间 — completed 或 failed 时更新
       【用途】计算任务耗时 (completed_at - created_at)
       【可选】pending/running 状态时为 None"""
