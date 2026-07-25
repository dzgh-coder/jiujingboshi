# ============================================================================
# 路由: api/public/auth.py — 认证接口 (登录/注册)
# ============================================================================
# 【功能】提供用户登录和注册的 RESTful API 端点。
#
# 【接口】
#   POST /api/auth/login    — 用户名+密码 → JWT Token
#   POST /api/auth/register — 用户名+密码 → 创建用户 + JWT Token
#
# 【认证流程】
#   注册: 校验用户名唯一性 → bcrypt 哈希密码 → 存入数据库 → 签发 JWT → 返回
#   登录: 查询用户 → bcrypt 验证密码 → 签发 JWT → 返回
#
# 【HTTP 状态码规范】
#   200 OK — 登录成功
#   201 Created — 注册成功 (资源创建)
#   401 Unauthorized — 密码错误或用户不存在
#   409 Conflict — 用户名已存在 (重复注册)
#
# 【引用】被 api/router.py 挂载到 /api/auth 路径
# ============================================================================

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from backend.db.session import get_db
from backend.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
)
from backend.models.user import User, UserRole
from backend.schemas.auth import LoginRequest, RegisterRequest, TokenResponse

router = APIRouter()
"""认证路由 — 注意没有 prefix，因为主路由已设 prefix="/auth" """


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """用户登录 — 验证用户名密码，返回 JWT Token

    【原理】
      1. Pydantic 自动校验 request body (username 2-50, password ≥6)
      2. 用 username 查数据库 (SELECT ... WHERE username = ...)
      3. scalar_one_or_none() 返回 User 或 None
      4. 验证密码: bcrypt 哈希比对 (用时约 200-300ms)
      5. 签发 JWT: sub=user.id, role=user.role, exp=当前+1440分钟

    【安全性】
      - 不区分"用户不存在"和"密码错误" → 防止用户枚举攻击
      - 统一返回 401 "用户名或密码错误"
      - JWT 不含明文密码，只有用户 ID 和角色

    【响应示例】
      {"access_token": "eyJ...", "token_type": "bearer", "username": "admin", "role": "admin"}
    """
    result = await db.execute(
        select(User).where(User.username == request.username)
    )
    user = result.scalar_one_or_none()

    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    token = create_access_token(data={"sub": user.id, "role": user.role.value})
    return TokenResponse(
        access_token=token,
        username=user.username,
        role=user.role.value,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """用户注册 — 创建新账户并返回 JWT Token

    【原理】
      1. 检查用户是否已存在 (unique 约束)
      2. bcrypt 哈希密码 → hash_password() → 60+ 字符哈希值
      3. 创建 User 对象 → db.add → db.flush → 获得 user.id
      4. 用新 user.id 签发 JWT
      5. 返回 201 Created + Token

    【为什么不返回 409 状态码时前端有提示】
      在路由中显式检查并返回中文错误信息，避免让用户看到原始异常。

    【flush vs commit】
      flush(): SQL 发送到数据库但事务未提交 (本请求内可见)
      commit(): 由 get_db() 在请求成功后自动执行
      这里用 flush() 因为 commit 由框架管理
    """
    # 检查用户名是否已存在
    existing = await db.execute(
        select(User).where(User.username == request.username)
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名已存在",
        )

    user = User(
        username=request.username,
        password_hash=hash_password(request.password),
        role=UserRole.user,  # 新用户默认普通角色
    )
    db.add(user)
    await db.flush()  # 触发 INSERT → 生成 user.id

    token = create_access_token(data={"sub": user.id, "role": user.role.value})
    return TokenResponse(
        access_token=token,
        username=user.username,
        role=user.role.value,
    )
