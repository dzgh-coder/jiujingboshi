# ============================================================================
# 模块: models/user.py — 用户 ORM 模型
# ============================================================================
# 【功能】定义 users 数据库表和 UserRole 枚举。
#
# 【原理】
# 1. SQLAlchemy 2.0 Mapped + mapped_column：
#    - Mapped[str]: Python 类型注解，告诉类型检查器这是 str 类型
#    - mapped_column(...): SQLAlchemy 类型声明，定义数据库列
#    - 这是 SQLAlchemy 2.0 的"声明式类型"风格，替代了旧的 `= Column()` 写法
#
# 2. UUID 作为主键：
#    - 分布式友好: 多个服务可以独立生成不冲突的 ID
#    - 安全: 不暴露用户数量 (vs 自增 ID)
#    - 长度: 36 字符 (如 "550e8400-e29b-41d4-a716-446655440000")
#
# 3. Enum 字段：
#    - Python enum: 类型安全，有限取值
#    - SQL Enum: 数据库层面的约束 (CHECK 或原生 ENUM 类型)
#
# 4. server_default=func.now():
#    - server_default: 数据库端的默认值 (由 PostgreSQL 执行)
#    - func.now(): SQLAlchemy 函数调用 → SQL: CURRENT_TIMESTAMP
#
# 【对应 PostgreSQL 表结构】
#   CREATE TABLE users (
#       id VARCHAR(36) PRIMARY KEY,
#       username VARCHAR(50) UNIQUE NOT NULL,
#       password_hash VARCHAR(128) NOT NULL,
#       role VARCHAR(5) DEFAULT 'user',
#       created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
#   );
#   CREATE INDEX ix_users_username ON users(username);
#
# 【引用】被 core/security.py (认证依赖)、api/public/auth.py (注册/登录)、
#         services/analytics_service.py (统计) 等文件引用
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class UserRole(str, enum.Enum):
    """用户角色枚举

    【原理】继承 str + enum.Enum 可以实现：
      - 枚举值比较: UserRole.admin == "admin" 为 True
      - 类型安全: 不能赋值为 "super_admin" 等未定义值
      - 数据库兼容: SQLAlchemy 自动将枚举值转为字符串存入数据库
    """
    user = "user"      # 普通用户 — 可以提问、贡献知识
    admin = "admin"    # 管理员 — 可以审核贡献、管理知识库、查看统计


class User(Base):
    """用户 ORM 模型 — 映射到 PostgreSQL users 表

    【原理】继承 Base (DeclarativeBase) 后，SQLAlchemy 自动:
      1. 读取 __tablename__ → 知道映射到哪个表
      2. 读取每个 Mapped 属性 → 知道有哪些列
      3. 读取 mapped_column 参数 → 知道列的约束和索引
      4. Base.metadata.create_all() 时生成 CREATE TABLE 语句
    """
    __tablename__ = "users"
    """数据库表名 — 约定使用复数形式 (users)"""

    id: Mapped[str] = mapped_column(
        String(36),           # UUID 格式: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" (36 字符)
        primary_key=True,     # 主键
        default=lambda: str(uuid.uuid4())
        # 主键默认值生成器:
        # 【原理】lambda 在每次 INSERT 时被调用生成新的 UUID v4 (随机UUID)。
        # 不用 default=str(uuid.uuid4()) 是因为后者在模块加载时执行一次，
        # 导致所有新记录的默认 ID 都是同一个值。
    )

    username: Mapped[str] = mapped_column(
        String(50),           # 最长 50 字符
        unique=True,          # 唯一约束 — 不允许重名
        nullable=False,       # 非空
        index=True            # 创建索引 (WHERE username = 'xxx' 的查询加速)
    )

    password_hash: Mapped[str] = mapped_column(
        String(128),          # bcrypt 哈希值约 60 字符，128 留有冗余空间
        nullable=False        # 非空
    )

    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole),     # SQLAlchemy 枚举类型 — 存入数据库的是字符串 'user' 或 'admin'
        default=UserRole.user,# 新用户默认普通角色
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),  # TIMESTAMPTZ — 带时区的时间戳
        server_default=func.now() # 数据库端默认值 — PostgreSQL CURRENT_TIMESTAMP
        # server_default vs default:
        #   - server_default: 由数据库在 INSERT 时填充
        #   - default: 由 Python 在 INSERT 前填充
        # 这里用 server_default 确保即使用原始 SQL 插入也会有时戳
    )
