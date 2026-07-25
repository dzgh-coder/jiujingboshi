# ============================================================================
# 模块: schemas/auth.py — 认证相关的 Pydantic 请求/响应模型
# ============================================================================
# 【功能】定义登录、注册接口的请求体和响应体结构。
#
# 【原理】Pydantic 数据校验 (Validation)：
#   FastAPI 在路由函数执行前自动用 Pydantic 校验请求体。
#   - 字段类型不对 → 422 Unprocessable Entity (自动生成错误信息)
#   - 字段缺失 → 同上
#   - 约束违反 (如 min_length) → 同上
#   这省去了大量的手动 if/else 校验代码。
#
# 【Schema vs Model】
#   - Model (models/): SQLAlchemy ORM 模型 — 数据库表
#   - Schema (schemas/): Pydantic 模型 — API 请求/响应结构
#   两者分离的原因:
#     1. API 返回的结构 ≠ 数据库表结构 (API 可能合并/隐藏/转换字段)
#     2. 安全性: 不直接暴露数据库模型，防止敏感字段泄露
#     3. 版本控制: API 格式可以独立于数据库 schema 演变
# ============================================================================

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """登录请求体
    【校验】username: 2-50 字符 / password: 最少 6 字符
    """
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6)


class RegisterRequest(BaseModel):
    """注册请求体
    【校验】与登录相同，但语义上用于创建新用户
    """
    username: str = Field(..., min_length=2, max_length=50)
    password: str = Field(..., min_length=6)


class TokenResponse(BaseModel):
    """登录/注册成功后返回的 JWT 令牌响应"""
    access_token: str
    """JWT 令牌字符串 — 客户端存储在内存/localStorage，每次请求带在 Authorization 头中"""

    token_type: str = "bearer"
    """令牌类型 — 固定为 "bearer" (RFC 6750 标准)"""

    username: str
    """用户名 — 前端用于显示当前登录用户"""

    role: str
    """用户角色 — 前端据此决定是否显示管理端入口"""
