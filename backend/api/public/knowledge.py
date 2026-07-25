# ============================================================================
# 路由: api/public/knowledge.py — 知识库公共接口
# ============================================================================
# 【功能】提供面向所有用户的知识库浏览和搜索接口 (不需要管理员权限)。
#         包括: 知识分类树、全文搜索、热门 FAQ 查询。
#
# 【接口】
#   GET /api/knowledge/tree?with_counts=true          — 知识库分类树 (含文档计数)
#   GET /api/knowledge/search?q=xxx&alcohol_type=xxx  — 知识全文搜索 (ES)
#   GET /api/knowledge/faq/hot?limit=20               — 热门查询 Top N
# ============================================================================

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from sqlalchemy import select, func

from backend.db.session import get_db
from backend.core.dependencies import get_es
from backend.services.knowledge_service import KnowledgeService
from backend.models.query_log import QueryLog

router = APIRouter()


@router.get("/tree")
async def get_knowledge_tree(
    with_counts: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """获取完整知识分类树 (树形结构，前端用于侧边栏导航)

    【原理】KnowledgeService.get_tree() 返回预定义的多级树结构:
      白酒 > 香型 > 酱香/浓香/清香/...
      葡萄酒 > 品种 > 赤霞珠/梅洛/...
      ...

      每个节点的 count 字段从数据库实时查询 (统计已发布文档数)。
      叶子节点 count = 该分类的文档数
      父节点 count = 所有子节点的 count 之和

    【性能】分类树结构在代码中硬编码 (KnowledgeService.KNOWLEDGE_TREE)，
           每次请求只做一次 SQL COUNT 查询来填充各节点的文档数。
    """
    service = KnowledgeService(db, es)
    tree = await service.get_tree(with_counts=with_counts)
    return {"tree": tree}


@router.get("/search")
async def search_knowledge(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    alcohol_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """知识库全文搜索 — ES multi_match 搜索 chunk 内容

    【原理】独立的搜索接口 (与 RAG 对话不同):
      - 不经过完整的 RAG pipeline (不调用 LLM 生成)
      - 直接对 ES chunks 索引做 multi_match 全文搜索
      - 支持按酒类类型和分类过滤
      - 返回匹配的 chunk 高亮片段

    【与 /api/chat 的区别】
      此接口是"轻度搜索"，返回 ES 原始匹配结果。
      /api/chat 是"重度问答"，经过 RAG 流水线 (检索+重排+LLM 生成)。

    【参数】
      q: 搜索关键词 (必填, 1-500 字符)
      alcohol_type: 按酒类过滤 (可选)
      category: 按分类过滤 (可选)
      page: 分页号 (从 1 开始)
      page_size: 每页条数 (1-100)
    """
    filters = {}
    if alcohol_type:
        filters["alcohol_type"] = alcohol_type
    if category:
        filters["category"] = category

    service = KnowledgeService(db, es)
    result = await service.search(query=q, filters=filters, page=page, page_size=page_size)
    return result


@router.get("/faq/hot")
async def get_hot_faq(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """获取热门查询 Top N (基于 query_logs 统计)

    【原理】SQL:
      SELECT query, COUNT(*) AS cnt FROM query_logs
      GROUP BY query ORDER BY cnt DESC LIMIT 20

    【用途】前端展示"大家常问"模块，引导用户发现内容。
    """
    stmt = (
        select(QueryLog.query, func.count(QueryLog.id).label("cnt"))
        .group_by(QueryLog.query)
        .order_by(func.count(QueryLog.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

    items = [{"query": row[0], "count": row[1]} for row in rows]
    return {"items": items}
