# ============================================================================
# 数据模型层 (models) — 包初始化 & 统一导出
# ============================================================================
# 【功能】集中导入所有 ORM 模型，保证 Base.metadata 注册完整。
#         所有模型类在 __all__ 中公开，简化外部导入。
#
# 【原理】为什么必须在这里集中导入？
#   SQLAlchemy 的 DeclarativeBase 通过类的继承关系发现模型 (反射)。
#   但如果子类所在的模块从未被 import，Base 就不知道它们的存在。
#
#   例如: main.py 执行 Base.metadata.create_all()
#        → Base 只能找到已经 import 过的子类
#        → 如果 User 所在的 models/user.py 从未被导入，User 表不会创建
#
#   解决方案:
#      from backend.models import *  ← 这个 import 触发 __init__.py
#      → __init__.py 把 9 个模型全部导入
#      → Base.metadata 里有了所有表的信息
#      → create_all() 能正确生成所有表
#
#   Alembic 的 env.py 中也有 `from backend.models import *` 出于同样原因。
#
# 【引用】此为统一入口 — 外部代码应使用 `from backend.models import User` 而非
#         `from backend.models.user import User` (后者跳过了包级别的初始化虽然也有效)。
# ============================================================================

from backend.models.user import User, UserRole
from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType
from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.knowledge_item import KnowledgeItem
from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus
from backend.models.audit_log import AuditLog
from backend.models.query_log import QueryLog
from backend.models.conversation import Conversation
from backend.models.message import Message

__all__ = [
    "User", "UserRole",
    "Contribution", "ContributionStatus", "ContributionSourceType",
    "KnowledgeDocument", "DocumentStatus",
    "KnowledgeItem",
    "ScrapeTask", "ScrapeTaskStatus",
    "AuditLog",
    "QueryLog",
    "Conversation",
    "Message",
]
