# ============================================================================
# 模块: main.py — FastAPI 应用入口
# ============================================================================
# 【功能】创建并配置 FastAPI 应用实例，注册路由、中间件和生命周期事件。
#         这是整个后端服务的启动文件。
#
# 【原理】
# 1. FastAPI 应用 = ASGI 应用实例：
#    - FastAPI 内部基于 Starlette 框架 (ASGI: Asynchronous Server Gateway Interface)
#    - ASGI 是 Python Web 框架的异步标准，类比 WSGI 的继任者
#    - uvicorn 是 ASGI 服务器，负责接受 HTTP 连接并转发给 FastAPI
#    - 启动命令: uvicorn backend.main:app --port 8000
#
# 2. Lifespan (应用生命周期)：
#    - @asynccontextmanager 装饰器定义了一个异步上下文管理器
#    - yield 之前的代码在"应用启动时"执行 (数据库建表、ES 索引初始化)
#    - yield 之后的代码在"应用关闭时"执行 (清理连接)
#    - FastAPI 的 lifespan 替代了旧版的 on_event("startup"/"shutdown")
#
# 3. CORS 中间件 (跨域资源共享)：
#    - 浏览器同源策略: 默认不允许跨域请求
#    - 前端 (localhost:5173) 调后端 (localhost:8000) 是跨域
#    - CORS 中间件在响应中添加允许跨域的头 (Access-Control-Allow-Origin)
#    - allow_origins 中列出允许的前端地址
#    - allow_methods=["*"]: 允许所有 HTTP 方法 (GET, POST, PUT, DELETE...)
#    - allow_headers=["*"]: 允许所有请求头 (包括 Authorization)
#
# 4. 路由注册 (include_router)：
#    - api_router 是所有子路由的聚合体，前缀 /api
#    - 最终 URL 结构:
#        /api/auth/login, /api/auth/register     (认证)
#        /api/chat, /api/chat/vision               (对话)
#        /api/knowledge/tree, /api/knowledge/search (知识库)
#        /api/contribute/text, /api/contribute/upload (贡献)
#        /api/admin/*                               (管理端)
#        /health                                    (健康检查)
#
# 【引用】启动命令: uvicorn backend.main:app
#         Docker: CMD ["uvicorn", "backend.main:app", ...]
#
# 【技术栈】FastAPI + uvicorn (ASGI server) + CORSMiddleware + asynccontextmanager
# ============================================================================

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.router import api_router
from backend.db.session import engine
from backend.db.base import Base
from backend.core.config import get_settings

settings = get_settings()

# 预导入以确保 ES 单例在 lifespan 中可用
from backend.core.dependencies import get_es


# ============================================================================
# Lifespan — 应用启动/关闭时的资源管理
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI 应用生命周期管理器

    【原理】Python 的上下文管理器协议:
      - __enter__ / yield 之前的代码 = 启动时执行
      - yield = 应用正常运行
      - __exit__ / yield 之后的代码 = 关闭时执行

    【启动阶段做的事】
      1. 创建数据库表: Base.metadata.create_all()
         - 检查 PostgreSQL 中是否已存在 models/ 中定义的所有表
         - 不存在的自动创建 (DDL)
         - 已存在的表不会被修改 (不会删除字段)
         - 注意: 生产环境应该用 Alembic 管理迁移，这里简化处理

      2. 创建 ES 索引: create_es_indices()
         - 检查 jjb_chunks 和 jjb_documents 索引是否存在
         - 不存在则按定义的 Mapping 创建

    【关闭阶段做的事】
      1. await engine.dispose(): 关闭 SQLAlchemy 引擎 (释放连接池)
      2. await es.close(): 关闭 ES 客户端 (释放 TCP 连接)

    【为什么在 lifespan 中而不用 on_event】
      Starlette 已弃用 on_event("startup")/("shutdown")，
      lifespan 是官方推荐的替代方案，支持 async/await 且更清晰。
    """
    # --- 启动阶段 ---
    # 自动建表 (生产环境应使用 alembic 数据库迁移工具代替)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # ES 索引初始化 (检查并创建不存在的索引)
    from backend.core.es_setup import create_es_indices

    es = await get_es()
    await create_es_indices(es)

    # --- 应用运行 ---
    yield

    # --- 关闭阶段: 释放资源 ---
    await engine.dispose()
    await es.close()


# ============================================================================
# 应用实例创建
# ============================================================================

app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
"""FastAPI 应用实例:
   - title: Swagger 文档的标题 (酒经博士)
   - version: 1.0.0
   - lifespan: 生命周期管理器
   访问 http://localhost:8000/docs 查看自动生成的 API 文档
"""

# ============================================================================
# CORS 中间件 — 跨域请求支持
# ============================================================================
# 【原理】FastAPI 使用中间件 (Middleware) 架构:
#   请求 → CORS 中间件 → 路由匹配 → 处理函数 → 响应 → CORS 中间件 → 客户端
#   中间件可以对每个请求/响应做前置/后置处理。

app.add_middleware(
    CORSMiddleware,
    # allow_origins: 允许的源 (Origin) 列表
    #   - 5173: Vite 前端开发服务器 (npm run dev 默认端口)
    #   - 3000: 备用开发端口
    #   生产环境应替换为实际域名
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    # allow_credentials: 允许携带认证凭据 (Cookie / Authorization header)
    allow_methods=["*"],
    # allow_methods: 允许所有 HTTP 方法
    allow_headers=["*"],
    # allow_headers: 允许所有请求头
)

# ============================================================================
# 路由注册
# ============================================================================
# 【原理】api_router 是 api/router.py 中定义的总路由 (prefix=/api)。
#         所有业务路由都挂在它下面，统一在 /api 前缀下。

app.include_router(api_router)
"""注册所有 API 路由:
   - /api/auth/*       认证接口 (登录/注册)
   - /api/chat         对话接口 (SSE 流式)
   - /api/chat/vision  图像识别接口
   - /api/knowledge/*  知识库公共接口
   - /api/contribute/* 用户贡献接口
   - /api/admin/*      管理端接口
"""

# ============================================================================
# 健康检查端点
# ============================================================================

@app.get("/health")
async def health_check():
    """健康检查端点 — 返回服务状态

    【功能】简单的 HTTP 200 响应，用于:
      - Docker 健康检查 (HEALTHCHECK 指令)
      - 负载均衡器的存活探测 (liveness probe)
      - 运维监控 (如 /health 不可达则触发告警)

    【为什么不用 api_router 注册】
      健康检查不属于业务 API，独立在根路径 /health 更直观，
      且不依赖 API 前缀和中间件链路。
    """
    return {"status": "ok", "app": settings.app_name}
