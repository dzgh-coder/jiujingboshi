# ============================================================================
# 模块: models/audit_log.py — 审核日志 ORM 模型 (不可变审计记录)
# ============================================================================
# 【功能】永久记录每次审核操作，用于追溯和审计。
#         每条日志是不可变的 (append-only)，记录后不修改不删除。
#
# 【原理】审计日志 (Audit Log) 的"只追加"模式:
#   1. 不可变性: 一旦写入就不能修改或删除 (保证审计完整性)
#   2. 全量记录: 记录操作人 (reviewer_id) + 操作类型 (action) + 原因 (reason)
#   3. 追溯性: 通过 contribution_id 可以查看一条贡献的完整审核历史
#
# 【为什么用独立的 AuditLog 表而不是在 Contribution 上加字段?】
#   - 一次 Contribution 可能被审核多次 (如驳回后重新提交)
#   - 每个审核操作可能有不同的审核人
#   - 独立的日志表支持按时间线展示审核流水
#   - 满足合规要求 (谁、在什么时候、做了什么操作)
#
# 【三种操作类型】
#   - approve: 审核通过
#   - reject: 驳回 (reason 字段记录驳回原因)
#   - edit: 修改后通过 (管理员编辑了内容)
#
# 【引用】
#   - 被 api/admin/audit.py 在审核操作时写入
#   - 被 audit_service.py 的 approve/reject/edit_and_approve 方法创建
#
# 【技术栈】SQLAlchemy 2.0 — 索引在 contribution_id 上用于关联查询
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class AuditLog(Base):
    """审核日志 ORM 模型 — 映射到 audit_logs 表 (不可变审计记录)

    【逻辑】此表是"只追加"的 — 只 INSERT 不 UPDATE 不 DELETE。
           每行记录一次审核操作: 谁审批了哪条贡献，做了什么决定，为什么。
    """
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """日志主键 — UUID v4"""

    contribution_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    """被审核的贡献 ID — 关联 contributions 表
       【索引】有索引 — "查某个贡献的审核历史"是审核详情页的核心查询"""

    action: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    """操作类型 — approve (通过) / reject (驳回) / edit (修改后通过)
       【长度】20 字符足够存储这三种值，兼容未来扩展"""

    reviewer_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    """审核人 ID — 管理员用户 UUID
       【用途】追溯是谁做的审核决定 (不可抵赖)"""

    reason: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    """操作原因 — approve 时可能为空，reject 时必须提供具体理由
       【用户体验】驳回原因展示给贡献者，应具体说明问题所在
       【示例】"内容过于简短(仅50字)，缺乏实质性信息" 而非 "不合格" """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """审核操作时间 — 数据库端自动填充
       【用途】按时间线排列审核历史"""
