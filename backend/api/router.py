# ============================================================================
# 模块: api/router.py — API 路由总装配
# ============================================================================
# 【功能】定义所有 API 路由的顶层结构。使用 FastAPI 的 APIRouter 将
#         公众端 (public) 和管理端 (admin) 的路由聚合到 /api 前缀下。
#
# 【原理】路由分层设计：
# 　顶层 (router.py) →　分组 (public/ + admin/) →　子路由 (auth, chat, knowledge...)
#
# 【最终 URL 结构】
#   /api/auth/login, /api/auth/register          → 认证
#   /api/chat, /api/chat/vision                  → 对话 (SSE 流式)
#   /api/knowledge/tree, /api/knowledge/search   → 知识库公共接口
#   /api/contribute/text, /api/contribute/upload → 用户贡献
#   /api/admin/knowledge/list, PUT, DELETE       → 管理端-知识管理
#   /api/admin/scrape (POST), scrape/tasks (GET) → 管理端-爬虫任务
#   /api/admin/audit/queue, approve, reject      → 管理端-审核
#   /api/admin/analytics/overview, queries, coverage → 管理端-统计
#
# 【APIRouter vs FastAPI】
#   APIRouter: 可复用的路由组，支持 prefix/tags/dependencies
#   FastAPI: 应用主体，只创建一次
#   include_router(): 将子路由挂载到主应用
#
# 【引用】被 main.py 的 app.include_router(api_router) 注册到应用
# ============================================================================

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
"""总路由实例 — 所有 API 都在 /api 前缀下

【为什么用 /api 前缀】
  1. 与静态资源路径分离 (如 /assets/, /favicon.ico)
  2. 方便反向代理规则 (Nginx: location /api { proxy_pass ... })
  3. API 版本化管理 (未来可改为 /api/v1, /api/v2)
"""

# ------------------------------------------------------------------------
# 用户端路由 — 所有注册用户可访问
# ------------------------------------------------------------------------
api_router.include_router(public_auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(public_chat.router, prefix="/chat", tags=["对话"])
api_router.include_router(public_knowledge.router, prefix="/knowledge", tags=["知识库"])
api_router.include_router(public_contribution.router, prefix="/contribute", tags=["知识贡献"])

# ------------------------------------------------------------------------
# 管理端路由 — 仅 admin 角色可访问
# ------------------------------------------------------------------------
api_router.include_router(admin_knowledge.router, prefix="/admin/knowledge", tags=["管理-知识库"])
api_router.include_router(admin_scrape.router, prefix="/admin/scrape", tags=["管理-抓取"])
api_router.include_router(admin_audit.router, prefix="/admin/audit", tags=["管理-审核"])
api_router.include_router(admin_analytics.router, prefix="/admin/analytics", tags=["管理-统计"])
