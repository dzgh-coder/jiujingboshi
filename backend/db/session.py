# ============================================================================
# 模块: session.py — 数据库会话管理
# ============================================================================
# 【功能】创建 SQLAlchemy 异步引擎和会话工厂，提供 FastAPI 依赖注入函数。
#
# 【原理】
# 1. 异步数据库访问 vs 同步：
#    同步: engine.execute() → 阻塞当前线程 → 等待数据库返回
#    异步: await engine.execute() → 释放事件循环 → 数据库返回后恢复执行
#    在 async 框架中，同步数据库访问会阻塞整个事件循环，
#    导致所有正在处理的请求都卡住。
#
# 2. SQLAlchemy 的架构层次 (从外到内)：
#    AsyncSession  ← 我们操作的对象 (增删改查)
#        ↓
#    async_sessionmaker  ← 工厂函数 (创建会话)
#        ↓
#    create_async_engine  ← 引擎 (管理连接池 + 数据库通信)
#        ↓
#    asyncpg  ← 数据库驱动 (底层 TCP 协议实现)
#
# 3. 连接池 (Connection Pool)：
#    引擎内部维护一个连接池，避免每次请求都新建 TCP 连接。
#    async_sessionmaker 创建的每个 AsyncSession 从池中借一个连接，
#    请求结束时归还。
#
# 4. expire_on_commit=False：
#    commit 后默认 expire 所有属性，下次访问会重新从 DB 查。
#    设为 False 在返回 ORM 对象给 Pydantic 序列化时避免额外的查询。
#
# 5. get_db() 生成器模式：
#    yield session: 在请求上下文中提供会话
#    commit: 请求正常结束 → 提交事务
#    rollback: 发生异常 → 回滚事务 → 重新抛出异常
#    FastAPI 会自动管理这个生命周期，不用手动 close。
#
# 【引用】
#   - 被所有 API 路由通过 Depends(get_db) 引用
#   - 被 workers 通过 async_session_factory 直接引用 (Celery 不走 FastAPI DI)
#
# 【技术栈】SQLAlchemy 2.0 Async + asyncpg (PostgreSQL 异步驱动)
# ============================================================================

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from backend.core.config import get_settings

settings = get_settings()

# ------------------------------------------------------------------------
# 异步引擎 — 整个应用共享一个
# ------------------------------------------------------------------------
engine = create_async_engine(settings.database_url, echo=settings.debug)
"""SQLAlchemy 异步引擎
   【参数】
     database_url: postgresql+asyncpg://user:pass@host:port/dbname
     echo=True: 将每条 SQL 语句打印到控制台 (开发用，生产应关闭)
   【内部机制】
     - 底层驱动: asyncpg (纯 Python 异步 PostgreSQL 驱动)
     - 连接池: 默认 QueuePool，最多同时 5 个连接 (可配置)
     - 自动重连: 连接断开时自动重建
"""

# ------------------------------------------------------------------------
# 会话工厂 — 每次请求创建一个新会话
# ------------------------------------------------------------------------
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
"""异步会话工厂
   【参数】
     engine: 从哪个引擎获取连接
     class_=AsyncSession: 会话类型 (必须用异步版本)
     expire_on_commit=False: commit 后不使属性失效
       - 原因: API 返回 ORM 对象时 Pydantic 会访问属性
       - True→过期→懒加载→需要 session → session 已关闭 → 报错
       - False→数据保留在内存中 → 安全序列化
   【用法】
     async with async_session_factory() as session:
         result = await session.execute(select(...))
"""


async def get_db():
    """FastAPI 依赖注入: 提供数据库会话，请求结束后自动关闭

    【原理】异步生成器 + FastAPI Depends:
      1. 路由函数声明 `db: AsyncSession = Depends(get_db)`
      2. FastAPI 调用 get_db() 获得 async generator
      3. 执行到 yield → 把 session 传给路由函数
      4. 路由函数执行中 → session 可用于增删改查
      5. 路由函数返回 → 回到 yield (提交/回滚)
      6. generator 耗尽 → session 自动关闭

    【事务管理】
      正常: yield session → 请求成功 → commit → session 关闭
      异常: yield session → 请求失败 → rollback → raise 异常
      这保证了"一个请求 = 一个事务"的模式。

    【注意】此处 commit/rollback 是手动控制。
      SQLAlchemy 默认是"自动提交"模式，但显式 commit 更安全。

    用法示例:
        @router.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Item))
            return result.scalars().all()
    """
    async with async_session_factory() as session:
        try:
            yield session          # 把 session 交给路由函数使用
            await session.commit() # 请求正常结束 → 提交事务
        except Exception:
            await session.rollback()  # 发生异常 → 回滚
            raise                     # 重新抛出异常 (让 FastAPI 返回 500)
        # 离开 async with 时自动关闭 session
