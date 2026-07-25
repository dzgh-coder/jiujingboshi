# ============================================================================
# 模块: alembic/env.py — 数据库迁移引擎配置
# ============================================================================
# 【功能】Alembic 的运行时环境配置文件。控制"离线" (无数据库连接)
#         和"在线" (有数据库连接) 两种迁移模式。
#
# 【原理】Alembic 是 SQLAlchemy 官方的数据库版本管理工具:
#   - 记录数据库 schema 的变更历史 (类似 Git 对代码的版本管理)
#   - 生成迁移脚本: alembic revision --autogenerate -m "add user table"
#   - 执行迁移: alembic upgrade head (升级到最新) / downgrade (回退)
#   - 用法: conda run -n dev alembic -c backend/alembic.ini upgrade head
#
# 【重要】from backend.models import * 必须存在 —
#         这确保所有 ORM 模型在 Base.metadata 中注册，autogenerate 才能发现变更。
#
# 【alembic.ini 中的关键配置】
#   sqlalchemy.url = postgresql+asyncpg://... (与 .env 中同步)
#   script_location = . (alembic/ 目录在 backend/ 下)
#
# 【引用】由 alembic.ini 通过 config_file_name 间接加载
# ============================================================================

import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from backend.db.base import Base
from backend.models import *  # noqa: 导入所有模型以注册到 Base.metadata — 没有此行 autogenerate 无法检测表

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)  # 读取 alembic.ini 中 [loggers] 配置

target_metadata = Base.metadata
"""迁移目标: 所有继承 Base 的 ORM 模型的数据库表结构"""


def run_migrations_offline():
    """离线模式 — 不连接数据库，仅生成 SQL 脚本 (dry-run)"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """在线迁移 — 在已有数据库连接上执行"""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():
    """异步迁移 — PostgreSQL 用 asyncpg 驱动，需要 asyncio"""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,  # 迁移不需要连接池
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online():
    """在线模式 — 连接数据库并执行迁移"""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
