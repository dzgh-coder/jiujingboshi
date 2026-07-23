from fastapi import APIRouter
from backend.api.public import auth as public_auth
from backend.api.public import chat as public_chat
from backend.api.public import knowledge as public_knowledge
from backend.api.public import contribution as public_contribution
from backend.api.admin import knowledge as admin_knowledge
from backend.api.admin import scrape as admin_scrape
from backend.api.admin import audit as admin_audit
from backend.api.admin import analytics as admin_analytics

api_router = APIRouter(prefix="/api")

# 用户端
api_router.include_router(public_auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(public_chat.router, prefix="/chat", tags=["对话"])
api_router.include_router(public_knowledge.router, prefix="/knowledge", tags=["知识库"])
api_router.include_router(public_contribution.router, prefix="/contribute", tags=["知识贡献"])

# 管理端
api_router.include_router(admin_knowledge.router, prefix="/admin/knowledge", tags=["管理-知识库"])
api_router.include_router(admin_scrape.router, prefix="/admin/scrape", tags=["管理-抓取"])
api_router.include_router(admin_audit.router, prefix="/admin/audit", tags=["管理-审核"])
api_router.include_router(admin_analytics.router, prefix="/admin/analytics", tags=["管理-统计"])
