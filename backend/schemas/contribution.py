# ============================================================================
# 模块: schemas/contribution.py — 知识贡献相关的 Pydantic 模型
# ============================================================================
# 【功能】定义用户贡献的请求体和响应体结构。
#
# 【from_attributes=True】
#   Pydantic v2 配置项 (等价于 v1 的 orm_mode=True)。
#   允许 Pydantic 直接从 ORM 对象 (如 Contribution 实例) 的属性读取值，
#   而不需要 dict() 转换。例如: ContributionResponse.model_validate(contribution_orm_obj)
# ============================================================================

from pydantic import BaseModel, Field
from datetime import datetime


class ContributionCreate(BaseModel):
    """文本贡献请求体"""
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=10)
    """正文最少 10 字符 — 防止提交空白内容"""
    category: str = Field(..., max_length=200)
    references: str | None = None
    """参考文献 (可选) — 用户填写的参考来源"""


class ContributionResponse(BaseModel):
    """贡献详情响应体 (含审核信息)"""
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
    auto_verdict: str | None = None
    reject_reason: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}
    """允许从 ORM 对象直接序列化 — 否则 Pydantic 期望 dict 参数"""


class ContributionStatus(BaseModel):
    """贡献状态摘要响应体 (列表视图用，不含完整内容)"""
    id: str
    title: str
    status: str
    reject_reason: str | None = None
    auto_score: float | None = None
    auto_verdict: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}
