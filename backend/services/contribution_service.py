# ============================================================================
# 服务: contribution_service.py — 用户知识贡献管理
# ============================================================================
# 【功能】管理用户知识贡献的提交和查询。处理三种来源:
#   1. user_submit_text: 用户文本提交
#   2. user_submit_doc: 用户文件上传
#   3. scraped: 爬虫抓取 (由管理员发起，也走贡献审核流程)
#
# 【原理】贡献服务是一个"创建型"服务:
#   - 所有提交都是新建 Contribution 记录 (status=pending)
#   - 不涉及审核逻辑 (审核由 audit_service.py 负责)
#   - 分离创建和审核的好处: 职责清晰，便于测试
#
# 【引用】被 api/public/contribution.py (用户提交)、
#         workers/scrape_tasks.py (爬虫结果) 调用
# ============================================================================

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType


class ContributionService:
    """用户知识贡献服务 — 提交 + 查询"""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def submit_text(
        self, user_id: str, title: str, content: str, category: str,
        references: str | None = None,
    ) -> Contribution:
        """提交文本形式的贡献 — 用户直接在文本框输入

        【流程】
          1. 创建 Contribution 对象 (source_type=user_submit_text, status=pending)
          2. db.add + flush → 写入 PostgreSQL, 获得 contribution.id
          3. 后续由 Celery auto_review_contribution 任务触发 LLM 初筛
        """
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            references=references,
            source_type=ContributionSourceType.user_submit_text,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def submit_document(
        self, user_id: str, title: str, content: str, category: str, filename: str,
    ) -> Contribution:
        """提交文档形式的贡献 — 用户上传文件

        与 submit_text 的区别: source_type 设为 user_submit_doc。
        content 中存储提取的文本 (或 PDF 占位标记)。
        """
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            source_type=ContributionSourceType.user_submit_doc,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def submit_scraped(
        self, user_id: str, title: str, content: str, category: str, source_url: str,
    ) -> Contribution:
        """提交爬虫抓取的贡献 — 由管理员发起，爬虫自动填充

        与用户提交的区别:
        - source_type = scraped
        - source_url 记录原始链接
        """
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            source_type=ContributionSourceType.scraped,
            source_url=source_url,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def get_my_contributions(
        self, user_id: str, page: int = 1, page_size: int = 20, status_filter: str | None = None,
    ) -> dict:
        """获取指定用户的贡献列表 (分页 + 状态筛选)

        【排序】最新提交在前 (created_at DESC)
        """
        stmt = select(Contribution).where(Contribution.contributor_id == user_id)

        if status_filter:
            stmt = stmt.where(Contribution.status == status_filter)

        # 计数
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # 分页
        offset = (page - 1) * page_size
        stmt = stmt.order_by(Contribution.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        contributions = result.scalars().all()

        return {"total": total, "page": page, "page_size": page_size, "items": list(contributions)}

    async def get_contribution_by_id(self, contribution_id: str) -> Contribution | None:
        """按 ID 获取单条贡献记录"""
        result = await self.db.execute(
            select(Contribution).where(Contribution.id == contribution_id)
        )
        return result.scalar_one_or_none()
