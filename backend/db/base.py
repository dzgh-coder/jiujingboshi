# ============================================================================
# 数据库层 (db)
# ============================================================================
# 【功能】提供 SQLAlchemy ORM 的基础设施：声明基类和异步会话工厂。
#
# 【原理】SQLAlchemy 2.0 的"两件套"：
#   1. Base (DeclarativeBase): ORM 模型继承的基类，管理表与 Python 类的映射
#   2. Session (AsyncSession): 工作单元，管理数据库事务边界
#
# 【架构位置】db → models (ORM 模型继承 Base)
#            db → api 路由 (通过 Depends(get_db) 注入会话)
# ============================================================================

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 声明式基类

    【原理】SQLAlchemy ORM 的核心是"声明式映射" (Declarative Mapping)：
      1. 定义 Python 类 = 定义数据库表
      2. 类的属性 (Mapped 类型) = 表的列
      3. 通过继承 Base 告诉 SQLAlchemy "这是一个 ORM 映射类"
      4. Base.metadata 包含所有继承它的表信息

    【声明式 vs 经典式】
      声明式 (我们用的): 用 Python 类声明表结构，SQLAlchemy 自动生成 DDL
      经典式 (旧): 先定义 Table 对象，再映射到类

    【metadata 的作用】
      Base.metadata.create_all() 会根据所有子类的定义生成 CREATE TABLE 语句。
      这就是 main.py 中 lifespan 自动建表的原理。

    【为什么是空类】
      DeclarativeBase 内部已经包含了所有需要的元数据管理逻辑。
      子类只需定义 __tablename__ 和列属性即可。
    """
    pass
