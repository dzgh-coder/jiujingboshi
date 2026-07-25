# ============================================================================
# 模块: security.py — 安全认证与授权
# ============================================================================
# 【功能】提供用户认证和授权所需的核心工具函数：
#   1. 密码哈希/验证 (bcrypt)
#   2. JWT Token 签发/解析 (python-jose)
#   3. FastAPI 依赖注入 (get_current_user, get_current_admin)
#
# 【原理】
# 1. bcrypt 密码哈希：
#    - 单向哈希：明文密码→哈希值，不可逆推。即使数据库泄露，攻击者也得不到原密码。
#    - 盐值 (salt): 每次哈希自动生成随机盐，相同密码两次哈希的结果也不同。
#    - passlib: Python 密码哈希的封装库，自动处理 salt 生成和多轮哈希。
#
# 2. JWT (JSON Web Token)：
#    - 结构: Header.Payload.Signature 三部分用 `.` 连接
#    - Header: 签名算法 (如 HS256)
#    - Payload: 载荷数据 (用户 ID、过期时间)
#    - Signature: 用密钥对 Header+Payload 的签名，防止篡改
#    - "无状态": 服务端不需要存储 session，密钥即权力
#
# 3. FastAPI 依赖注入 (Depends)：
#    - FastAPI 的 DI 系统：路由函数参数中的 Depends() 会在调用前自动执行
#    - 执行链: get_db() → get_current_user() → get_current_admin()
#    - 每个依赖可抛出 HTTPException 中断请求
#
# 【引用】
#   - 被 api/public/auth.py 引用 (登录/注册)
#   - 被 api/public/chat.py, contribution.py 引用 (需要认证)
#   - 被 api/admin/* 引用 (需要管理员权限)
#
# 【技术栈】python-jose (JWT) + passlib[bcrypt] (密码哈希)
# ============================================================================

from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.core.config import get_settings
from backend.db.session import get_db
from backend.models.user import User

settings = get_settings()

# ------------------------------------------------------------------------
# CryptContext — bcrypt 密码哈希上下文
# ------------------------------------------------------------------------
# 【原理】passlib.CryptContext 抽象了哈希算法的细节。
#   schemes=["bcrypt"]: 使用 bcrypt 算法
#   deprecated="auto": 自动处理算法升级 (如未来更换为 argon2)
#   bcrypt 4.x 是此项目兼容的版本 (bcrypt 5.x 与 passlib 不兼容)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ------------------------------------------------------------------------
# HTTPBearer — Bearer Token 提取器
# ------------------------------------------------------------------------
# 【原理】FastAPI 的 HTTPBearer 安全方案：
#   - 自动从请求头 `Authorization: Bearer <token>` 中提取 token
#   - 没有 Authorization 头则返回 401
#   - 这是一个 FastAPI "安全方案" (Security Scheme)
security_scheme = HTTPBearer()


# ==========================================================================
# 密码工具函数
# ==========================================================================

def hash_password(password: str) -> str:
    """对明文密码进行 bcrypt 哈希

    【原理】bcrypt 算法:
      1. 生成一个随机盐值 (内置在哈希结果中)
      2. 对 "盐 + 密码" 进行多轮 Blowfish 加密
      3. 结果格式: $2b$12$<22字符盐><31字符哈希>
      4. 验证时从结果中提取盐，对输入密码同样计算后比较

    【安全性】
      - bcrypt 自带 salt，无需手动管理
      - 每增加一轮迭代计算时间翻倍，12 轮是通用平衡值
      - 不可逆: 无法从哈希值反推明文

    参数:
        password: 用户输入的明文密码

    返回:
        bcrypt 哈希后的密码字符串 (长度约 60 字符)
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码是否与哈希值匹配

    【原理】passlib.verify() 内部步骤:
      1. 从 hashed_password 中提取盐值
      2. 用相同的盐值和轮数对 plain_password 重新哈希
      3. 比较两个哈希值是否一致 (常数时间比较防时序攻击)

    参数:
        plain_password: 用户输入的明文密码
        hashed_password: 数据库中存储的 bcrypt 哈希值

    返回:
        True 表示密码正确
    """
    return pwd_context.verify(plain_password, hashed_password)


# ==========================================================================
# JWT Token 工具函数
# ==========================================================================

def create_access_token(data: dict) -> str:
    """创建 JWT 访问令牌

    【原理】JWT 签发流程:
      1. 复制传入的数据 (避免修改原字典)
      2. 计算过期时间 (当前 UTC + 配置的过期分钟数)
      3. 插入 exp (过期时间) 字段 — JWT 标准字段
      4. 用 HS256 算法 + 密钥对 payload 签名
      5. 返回 Base64 编码的三段式 JWT 字符串

    【JWT 标准字段】
      - sub (subject): 令牌主体，这里存用户 ID
      - exp (expiration): 过期时间戳 (Unix timestamp)
      - role: 自定义字段，存用户角色

    参数:
        data: 载荷字典，通常包含 {"sub": user_id, "role": "user"}

    返回:
        签名的 JWT 字符串 (三段式，每段 Base64 编码)
    """
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict | None:
    """解析并验证 JWT 令牌

    【原理】JWT 验签流程:
      1. Split 三段 Base64 → 解码 Header 和 Payload
      2. 用密钥按 Header 指定的算法重新计算签名
      3. 比较计算结果与 Token 中的签名是否一致
      4. 检查 exp 是否已过期
      5. 任意步骤失败 → JWTError → 返回 None

    【安全性】不抛出异常，静默返回 None。调用方自行处理未认证状态。

    参数:
        token: JWT 字符串

    返回:
        解析后的 payload 字典；解析失败或过期则返回 None
    """
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


# ==========================================================================
# FastAPI 依赖注入 — 用户认证/授权
# ==========================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 JWT 解析当前用户，失败则 401

    【原理】FastAPI 依赖注入链:
      1. Depends(security_scheme): HTTPBearer 从请求头提取 Bearer token
      2. Depends(get_db): get_db() generator 提供数据库会话
      3. 本函数用 token 中的 sub (user_id) 查数据库获取用户对象
      4. 任一环节失败 → HTTPException (401 或 404)

    【执行时机】在每个需要用户认证的路由处理函数被调用之前

    【为什么从数据库重新查用户】
      虽然 JWT 本身含有用户信息，但从数据库重查可以：
      - 确保用户仍然存在 (未被删除)
      - 获取用户最新状态 (角色变更等)

    参数:
        credentials: HTTPBearer 自动解析的 Bearer token
        db: 数据库异步会话 (FastAPI 注入)

    返回:
        数据库中的 User ORM 对象

    异常:
        HTTP_401_UNAUTHORIZED: Token 无效或用户不存在
    """
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    user_id: str | None = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证令牌")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
    return user


async def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    """管理员权限校验，非 admin 返回 403

    【原理】依赖链: get_current_admin 依赖于 get_current_user
      - 先走完整的 JWT 认证流程拿到 User 对象
      - 再检查 role.value 是否为 "admin"
      - 不是 admin → 403 Forbidden

    【使用方式】在管理端路由中: current_user: User = Depends(get_current_admin)
      这样只有管理员才能访问管理接口。

    参数:
        current_user: 由 get_current_user 注入的已认证用户

    返回:
        已验证的管理员 User 对象

    异常:
        HTTP_403_FORBIDDEN: 当前用户不是管理员
    """
    if current_user.role.value != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return current_user
