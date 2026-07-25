# ============================================================================
# 模块: schemas/audit.py — 审核相关的 Pydantic 模型
# ============================================================================
# 【功能】定义审核操作请求、审核队列、审核日志的 Schema。
#
# 【审核操作枚举】
#   - approve: 直接通过 (质量好的贡献)
#   - reject: 驳回 (需提供原因)
#   - edit: 修改后通过 (管理员编辑了内容后再通过)
# ============================================================================

from pydantic import BaseModel, Field
from datetime import datetime


class AuditAction(BaseModel):
    """审核操作请求体"""
    action: str = Field(..., pattern="^(approve|reject|edit)$")
    """操作类型 — 正则校验只能是这三个值之一"""

    reason: str | None = None
    """驳回原因 — reject 时必须提供"""

    edited_content: str | None = None
    """修改后的内容 — edit 操作时必须提供"""


class AuditQueueItem(BaseModel):
    """审核队列条目 (贡献待审核列表)"""
    id: str
    contributor_id: str
    title: str
    content: str
    category: str
    references: str | None = None
    source_type: str
    source_url: str | None = None
    status: str
    auto_score: float | None = None
    """LLM 自动评分 (0-100) — 供管理员参考"""
    auto_verdict: str | None = None
    """LLM 建议: "建议通过" / "建议驳回" """
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditQueueResponse(BaseModel):
    """审核队列分页响应"""
    total: int
    page: int
    page_size: int
    items: list[AuditQueueItem]


class AuditLogResponse(BaseModel):
    """审核日志条目"""
    id: str
    contribution_id: str
    action: str
    reviewer_id: str
    reason: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
