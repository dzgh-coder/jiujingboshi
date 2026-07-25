# ============================================================================
# 服务: audit_service.py — 贡献审核流程服务
# ============================================================================
# 【功能】管理知识贡献的审核流程: 查看待审核队列、通过、驳回、修改后通过。
#         每次操作自动生成 AuditLog 记录用于审计追溯。
#
# 【原理】审核三阶段工作流 (Workflow):
#   Stage 1 — LLM 自动初筛 (auto_review_contribution Celery 任务):
#     贡献提交后自动触发，LLM 从 4 个维度评分 (事实/质量/广告/合规)。
#     结果写入 auto_score 和 auto_verdict 字段，供管理员参考。
#
#   Stage 2 — 管理员人工审核 (本服务):
#     管理员查看待审核队列 → 做出决策:
#       - approve: 直接通过 (内容质量好)
#       - reject: 驳回 (需提供驳回原因，用户可见)
#       - edit + approve: 修改内容后通过 (管理员修正了错误)
#
#   Stage 3 — 入库 (未来实现):
#     approved → 创建 KnowledgeDocument → ingest pipeline 入库 ES
#
# 【为什么需要两阶段审核?】
#   - LLM 初筛: 快速过滤垃圾/广告/敏感内容 (节省人力)
#   - 人工终审: 专业判断 (LLM 对酒类知识可能有幻觉，需人类专家把关)
#   - "半自动审核" 模式平衡了效率和质量
#
# 【审核日志 (AuditLog) 的设计原则】
#   - 只追加 (append-only): 一旦写入就不能修改或删除
#   - 全量记录: 谁 (reviewer_id)、做了什么 (action)、为什么 (reason)
#   - 通过 contribution_id 可追溯完整审核历史
#
# 【引用】
#   - 被 api/admin/audit.py 调用 (审核队列/通过/驳回/编辑)
#   - 使用 models/contribution.py (Contribution) 和 models/audit_log.py (AuditLog)
# ============================================================================

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update as sa_update

from backend.models.contribution import Contribution, ContributionStatus
from backend.models.audit_log import AuditLog


class AuditService:
    """审核服务 — 管理知识贡献的审核工作流

    【职责边界】
      - 本服务负责: 审核队列查询 + 审核操作执行 + 日志写入
      - 本服务不负责: LLM 自动初筛 (由 workers/audit_tasks.py 负责)
      - 本服务不负责: 审核通过后的 ES 入库 (由 ingest pipeline 负责)
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_queue(
        self,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> dict:
        """获取审核队列 (默认只显示 pending 状态的贡献)

        【原理】按创建时间升序排列 — "先提交的先审" (FIFO 原则)。
        这保证了公平性，避免后来者插队。

        【参数】
          page: 分页号 (从 1 开始)
          page_size: 每页条数 (默认 20)
          status_filter: 按状态筛选 — 默认为 "pending"

        【返回】{total, page, page_size, items: [Contribution, ...]}
        """
        if status_filter is None:
            status_filter = ContributionStatus.pending.value

        stmt = select(Contribution).where(Contribution.status == status_filter)

        # 计数 — 子查询方式 (SELECT COUNT(*) FROM (subquery))
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # 分页 + FIFO 排序
        offset = (page - 1) * page_size
        stmt = stmt.order_by(Contribution.created_at.asc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        contributions = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(contributions),
        }

    async def approve(self, contribution_id: str, reviewer_id: str) -> Contribution | None:
        """审核通过 — 将贡献状态改为 approved

        【原理】使用 UPDATE ... RETURNING 语法:
          1. SQLAlchemy 的 sa_update + .returning(Contribution)
          2. PostgreSQL 的 RETURNING 子句 — 更新后返回完整行
          3. 一次往返完成"更新 + 获取结果"，避免 SELECT + UPDATE 的两次查询

        【后续流程】
          1. 贡献状态变为 approved
          2. 将触发创建 KnowledgeDocument (由 audit_tasks 或定时任务处理)
          3. → ingest pipeline 入库 ES
          4. → contribution.knowledge_document_id 更新为入库后的文档 ID

        【审计】同时写入 AuditLog 记录 (action="approve")
        """
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                status=ContributionStatus.approved,
                reviewer_id=reviewer_id,
                reviewed_at=now,
            )
            .returning(Contribution)  # PostgreSQL RETURNING — 更新后返回完整行
        )
        result = await self.db.execute(stmt)

        # 记录审核日志 (不可变 — 只追加不修改)
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="approve",
            reviewer_id=reviewer_id,
            reason=None,  # 通过操作不需要理由
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def reject(
        self, contribution_id: str, reviewer_id: str, reason: str
    ) -> Contribution | None:
        """驳回贡献 — 将贡献状态改为 rejected，记录驳回原因

        【原则】驳回原因會被展示给贡献者:
          - 应该具体描述问题: "内容过于简短(仅80字)，缺乏实质性信息"
          - 而非笼统说: "不合格"

        【审计】同时写入 AuditLog 记录 (action="reject", reason=驳回原因)
        """
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                status=ContributionStatus.rejected,
                reviewer_id=reviewer_id,
                reject_reason=reason,  # 必须提供原因
                reviewed_at=now,
            )
            .returning(Contribution)
        )
        result = await self.db.execute(stmt)

        # 记录审核日志
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="reject",
            reviewer_id=reviewer_id,
            reason=reason,
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def edit_and_approve(
        self, contribution_id: str, reviewer_id: str, edited_content: str
    ) -> Contribution | None:
        """修改后通过 — 管理员编辑内容后再审核通过

        【使用场景】
          - 内容有价值但表述需润色 (管理员修复格式/错别字)
          - 修正了事实性错误 (如"茅台产于四川" → "茅台产于贵州")
          - 合并多个相似贡献

        【实现】同时更新 content + status 两个字段:
          content = edited_content (修改后的版本)
          status = approved (直接通过)

        【审计】同时写入 AuditLog 记录 (action="edit", reason="修改后通过")
        """
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                content=edited_content,  # 替换为管理员修改后的内容
                status=ContributionStatus.approved,
                reviewer_id=reviewer_id,
                reviewed_at=now,
            )
            .returning(Contribution)
        )
        result = await self.db.execute(stmt)

        # 记录审核日志
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="edit",
            reviewer_id=reviewer_id,
            reason="修改后通过",
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def get_logs(
        self,
        contribution_id: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """获取审核日志 — 支持按贡献 ID 筛选

        【用途】
          - 审核详情页展示"审核历史时间线"
          - 管理端查看"谁审批了什么"

        【排序】按创建时间降序 — 最新的审核操作在最上面

        【参数】
          contribution_id: 可选 — 为 None 则返回所有日志
          page: 分页号
          page_size: 每页条数 (默认 50, 审核日志页面需要更多条数)
        """
        stmt = select(AuditLog)
        if contribution_id:
            stmt = stmt.where(AuditLog.contribution_id == contribution_id)

        # 计数
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # 分页 + 排序
        offset = (page - 1) * page_size
        stmt = stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        logs = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(logs),
        }
