from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.router import api_router
from backend.db.session import engine
from backend.db.base import Base
from backend.core.config import get_settings

settings = get_settings()


from backend.core.dependencies import get_es


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时自动建表 (生产环境应使用 alembic)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # --- 新增: ES 索引初始化 ---
    from backend.core.es_setup import create_es_indices

    es = await get_es()
    await create_es_indices(es)
    # --- 结束 ---
    yield
    await engine.dispose()
    await es.close()  # 新增


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health")
async def health_check():
    return {"status": "ok", "app": settings.app_name}
