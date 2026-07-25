# ============================================================================
# 服务: knowledge_service.py — 知识库 CRUD + 分类树 + ES 搜索
# ============================================================================
# 【功能】管理知识文档的全生命周期: 浏览、搜索、更新、删除。
#         封装了知识分类树的构建逻辑和 ES 全文搜索逻辑。
#
# 【知识分类树】是前端侧边栏的导航数据源。
#   结构: 白酒 > 香型 > 酱香/浓香/清香...
#   每个节点有 name (英文标识) / label (中文显示) / count (文章数)
#   在代码中硬编码意味着修改分类树需要改代码 (未来可考虑存数据库)。
#
# 【引用】被 api/public/knowledge.py 和 api/admin/knowledge.py 调用
# ============================================================================

from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from sqlalchemy import select, func, update as sa_update, delete as sa_delete

from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.knowledge_item import KnowledgeItem
from backend.core.config import get_settings

settings = get_settings()


class KnowledgeService:
    """知识库业务服务 — CRUD + 分类树 + ES 搜索"""

    # ====================================================================
    # 知识分类树 (硬编码 — 来自设计规格 §4)
    # 【原理】分类树是预定义的多级菜单结构，不是动态的。
    #         树形结构固定，但每个节点的 count 从数据库实时查询。
    #         这样设计的好处: 分类体系稳定可控，不会因用户输入而混乱。
    # ====================================================================

    KNOWLEDGE_TREE: list[dict] = [
        {
            "name": "baijiu", "label": "白酒",
            "children": [
                {"name": "baijiu-aroma", "label": "香型", "children": [
                    {"name": "sauce", "label": "酱香"}, {"name": "strong", "label": "浓香"},
                    {"name": "light", "label": "清香"}, {"name": "rice", "label": "米香"},
                    {"name": "jian", "label": "兼香"}, {"name": "feng", "label": "凤香"},
                    {"name": "te", "label": "特香"}, {"name": "chi", "label": "豉香"},
                    {"name": "zhima", "label": "芝麻香"}, {"name": "laobaigan", "label": "老白干"},
                    {"name": "fuyu", "label": "馥郁香"}, {"name": "dong", "label": "董香"},
                ]},
                {"name": "baijiu-brand", "label": "品牌", "children": [
                    {"name": "maotai", "label": "茅台"}, {"name": "wuliangye", "label": "五粮液"},
                    {"name": "luzhoulaojiao", "label": "泸州老窖"}, {"name": "fenjiu", "label": "汾酒"},
                    {"name": "yanghe", "label": "洋河"}, {"name": "jiannanchun", "label": "剑南春"},
                    {"name": "gujinggong", "label": "古井贡酒"}, {"name": "langjiu", "label": "郎酒"},
                    {"name": "xijiu", "label": "习酒"}, {"name": "shuijingfang", "label": "水井坊"},
                ]},
                {"name": "baijiu-craft", "label": "酿造工艺", "children": [
                    {"name": "qu-making", "label": "制曲"}, {"name": "fermentation", "label": "发酵"},
                    {"name": "distillation", "label": "蒸馏"}, {"name": "aging", "label": "陈酿"},
                    {"name": "blending", "label": "勾调"},
                ]},
                {"name": "baijiu-tasting", "label": "品鉴指南", "children": [
                    {"name": "color", "label": "观色"}, {"name": "smell", "label": "闻香"},
                    {"name": "taste", "label": "品味"}, {"name": "empty-cup", "label": "空杯留香"},
                ]},
                {"name": "baijiu-history", "label": "历史文化", "children": [
                    {"name": "origin", "label": "起源"}, {"name": "anecdotes", "label": "典故"},
                    {"name": "poetry", "label": "诗词酒文化"},
                ]},
            ],
        },
        {
            "name": "wine", "label": "葡萄酒",
            "children": [
                {"name": "wine-variety", "label": "品种", "children": [
                    {"name": "cabernet-sauvignon", "label": "赤霞珠"}, {"name": "merlot", "label": "梅洛"},
                    {"name": "pinot-noir", "label": "黑皮诺"}, {"name": "chardonnay", "label": "霞多丽"},
                    {"name": "riesling", "label": "雷司令"}, {"name": "sauvignon-blanc", "label": "长相思"},
                ]},
                {"name": "wine-region", "label": "产区", "children": [
                    {"name": "bordeaux", "label": "波尔多"}, {"name": "burgundy", "label": "勃艮第"},
                    {"name": "napa", "label": "纳帕"}, {"name": "ningxia", "label": "宁夏"},
                    {"name": "yantai", "label": "烟台"},
                ]},
                {"name": "wine-craft", "label": "酿造工艺"},
                {"name": "wine-tasting", "label": "品鉴指南"},
                {"name": "wine-pairing", "label": "餐酒搭配"},
            ],
        },
        {
            "name": "beer", "label": "啤酒",
            "children": [
                {"name": "beer-type", "label": "类型", "children": [
                    {"name": "lager", "label": "拉格"}, {"name": "ale", "label": "艾尔"},
                    {"name": "ipa", "label": "IPA"}, {"name": "stout", "label": "世涛"},
                    {"name": "wheat", "label": "小麦"}, {"name": "sour", "label": "酸啤"},
                    {"name": "porter", "label": "波特"},
                ]},
                {"name": "beer-brand", "label": "品牌"},
                {"name": "beer-craft", "label": "酿造工艺"},
                {"name": "beer-tasting", "label": "品鉴指南"},
            ],
        },
        {
            "name": "whisky", "label": "威士忌",
            "children": [
                {"name": "whisky-region", "label": "产区", "children": [
                    {"name": "scotch", "label": "苏格兰"}, {"name": "irish", "label": "爱尔兰"},
                    {"name": "american", "label": "美国"}, {"name": "japanese", "label": "日本"},
                    {"name": "taiwan", "label": "中国台湾"},
                ]},
                {"name": "whisky-type", "label": "类型", "children": [
                    {"name": "single-malt", "label": "单一麦芽"}, {"name": "blended", "label": "调和"},
                    {"name": "bourbon", "label": "波本"}, {"name": "rye", "label": "黑麦"},
                ]},
                {"name": "whisky-craft", "label": "酿造工艺"},
                {"name": "whisky-tasting", "label": "品鉴指南"},
            ],
        },
        {
            "name": "sake", "label": "清酒",
            "children": [
                {"name": "sake-grade", "label": "等级", "children": [
                    {"name": "daiginjo", "label": "大吟酿"}, {"name": "ginjo", "label": "吟酿"},
                    {"name": "junmai", "label": "纯米"}, {"name": "honjozo", "label": "本酿造"},
                ]},
                {"name": "sake-craft", "label": "酿造工艺"},
                {"name": "sake-tasting", "label": "品鉴指南"},
            ],
        },
        {
            "name": "spirits", "label": "其他烈酒",
            "children": [
                {"name": "brandy", "label": "白兰地"}, {"name": "vodka", "label": "伏特加"},
                {"name": "gin", "label": "金酒"}, {"name": "rum", "label": "朗姆酒"},
                {"name": "tequila", "label": "龙舌兰"}, {"name": "cocktail", "label": "鸡尾酒"},
            ],
        },
        {
            "name": "general", "label": "通用知识",
            "children": [
                {"name": "health", "label": "健康饮酒"},
                {"name": "glassware", "label": "酒器鉴赏"},
                {"name": "laws", "label": "法律法规"},
            ],
        },
    ]

    def __init__(self, db: AsyncSession, es: AsyncElasticsearch):
        self.db = db      # 数据库会话 (用于知识文档 CRUD)
        self.es = es      # ES 客户端 (用于全文搜索)

    # ====================================================================
    # 分类树
    # ====================================================================

    async def get_tree(self, with_counts: bool = True) -> list[dict]:
        """返回完整的知识分类树，可选择是否附带文档计数

        【原理】分类树 + 实时计数:
          1. 从 KNOWLEDGE_TREE 获得树形结构
          2. 一次 SQL GROUP BY 查询获得各分类的文档数
          3. 递归遍历树节点，填充 count 字段
          4. 父节点的 count = 自身文档数 + 所有子节点 count 之和

        【性能】一次 SQL 查询完成，O(n) 的树遍历在内存中完成。
        """
        tree = self.KNOWLEDGE_TREE

        if with_counts:
            # 一次 GROUP BY 查询所有分类的文档数
            count_stmt = (
                select(
                    KnowledgeDocument.category,
                    func.count(KnowledgeDocument.id).label("cnt"),
                )
                .where(KnowledgeDocument.status == DocumentStatus.published)
                .group_by(KnowledgeDocument.category)
            )
            result = await self.db.execute(count_stmt)
            cat_counts: dict[str, int] = {row[0]: row[1] for row in result.all()}

            def annotate(node: dict) -> dict:
                """递归填充每个节点的 count"""
                node = dict(node)
                count = cat_counts.get(node["name"], 0)
                children = node.get("children", [])
                if children:
                    child_nodes = [annotate(c) for c in children]
                    child_count = sum(c["count"] for c in child_nodes)
                    node["children"] = child_nodes
                    node["count"] = child_count + count  # 父节点 count = 自身 + 子节点之和
                else:
                    node["count"] = count
                    node["children"] = []
                return node

            return [annotate(n) for n in tree]

        return tree

    # ====================================================================
    # ES 全文搜索
    # ====================================================================

    async def search(
        self, query: str, filters: dict | None = None,
        page: int = 1, page_size: int = 20,
    ) -> dict:
        """通过 ES multi_match 搜索 chunk 内容 (独立于 RAG pipeline)

        【原理】ES multi_match 查询:
          - fields: ["chunk_text", "chunk_text.standard"]
          - type: "best_fields" → 从多个字段中找最佳匹配
          - filter: status=published (排除已下架内容)
          - highlight: 返回高亮片段 (匹配词用 <em> 标记)

        【与 RAG 对话中 hybrid_retriever 的区别】
          - 此方法只用 BM25 全文搜索 (没有向量 kNN)
          - 此方法面向用户手动搜索 (返回高亮片段便于浏览)
          - hybrid_retriever 面向 RAG 对话流程 (向量+BM25+RRF)
        """
        from_offset = (page - 1) * page_size

        # 构建 ES 查询体
        must_clauses = [{
            "multi_match": {
                "query": query,
                "fields": ["chunk_text", "chunk_text.standard"],
                "type": "best_fields",
            }
        }]

        es_filter: list[dict] = [{"term": {"status": "published"}}]
        if filters:
            if "alcohol_type" in filters:
                es_filter.append({"term": {"alcohol_type": filters["alcohol_type"]}})
            if "category" in filters:
                es_filter.append({"term": {"category": filters["category"]}})

        body: dict = {
            "from": from_offset,
            "size": page_size,
            "query": {
                "bool": {
                    "must": must_clauses,      # 必须匹配搜索条件
                    "filter": es_filter,        # 必须满足过滤条件 (不影响评分)
                }
            },
            "highlight": {
                "fields": {"chunk_text": {"fragment_size": 150, "number_of_fragments": 2}}
            },
        }

        try:
            resp = await self.es.search(index=settings.es_index_chunks, body=body, source=True)
        except Exception:
            return {"total": 0, "page": page, "page_size": page_size, "items": []}

        # 解析 ES 响应
        hits = resp.get("hits", {})
        total = hits.get("total", {})
        total_count = total.get("value", 0) if isinstance(total, dict) else total

        items = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            highlight_text = ""
            hl = hit.get("highlight", {}).get("chunk_text", [])
            if hl:
                highlight_text = " ... ".join(hl)

            items.append({
                "chunk_text": src.get("chunk_text", ""),
                "highlight": highlight_text,
                "document_id": src.get("document_id", ""),
                "document_title": src.get("section_path", src.get("category", "")),
                "alcohol_type": src.get("alcohol_type", ""),
                "category": src.get("category", ""),
                "score": hit.get("_score", 0.0) or 0.0,
            })

        return {"total": total_count, "page": page, "page_size": page_size, "items": items}

    # ====================================================================
    # 管理端: 列表 / 更新 / 删除
    # ====================================================================

    async def list_items(self, page: int = 1, page_size: int = 20, filters: dict | None = None) -> dict:
        """管理员列表 — KnowledgeDocument 分页 + 多维度筛选

        【原理】动态 SQL 构建: 根据传入的 filters 动态添加 WHERE 条件。
          这种"条件链式调用"模式避免了大量 if-else 分支。
        """
        stmt = select(KnowledgeDocument)

        if filters:
            if "alcohol_type" in filters:
                stmt = stmt.where(KnowledgeDocument.alcohol_type == filters["alcohol_type"])
            if "category" in filters:
                stmt = stmt.where(KnowledgeDocument.category == filters["category"])
            if "status" in filters:
                stmt = stmt.where(KnowledgeDocument.status == filters["status"])
            if "source_type" in filters:
                stmt = stmt.where(KnowledgeDocument.source_type == filters["source_type"])

        # 计数: 将查询包装为子查询 → SELECT COUNT(*) FROM (subquery)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # 分页 + 排序
        offset = (page - 1) * page_size
        stmt = stmt.order_by(KnowledgeDocument.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        documents = result.scalars().all()

        return {"total": total, "page": page, "page_size": page_size, "items": list(documents)}

    async def update_item(self, item_id: str, data: dict) -> KnowledgeDocument | None:
        """部分更新文档 — 只更新传入的非 None 字段

        【安全性】allowed_fields 白名单 — 防止客户端更新不允许的字段 (如 id, created_at)。
        """
        allowed_fields = {"title", "alcohol_type", "category", "status", "summary"}
        update_data = {k: v for k, v in data.items() if k in allowed_fields and v is not None}

        if not update_data:
            result = await self.db.execute(
                select(KnowledgeDocument).where(KnowledgeDocument.id == item_id)
            )
            return result.scalar_one_or_none()

        stmt = (
            sa_update(KnowledgeDocument)
            .where(KnowledgeDocument.id == item_id)
            .values(**update_data)
            .returning(KnowledgeDocument)  # PostgreSQL RETURNING 子句 — 更新后返回完整行
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.scalar_one_or_none()

    async def remove_item(self, item_id: str) -> bool:
        """软删除 — 将 status 设为 removed (而非物理删除)

        【原理】rowcount: SQLAlchemy 执行 UPDATE 后返回受影响的行数。
          0 表示没找到该 ID 的记录 → 返回 False → 路由返回 404。
        """
        stmt = (
            sa_update(KnowledgeDocument)
            .where(KnowledgeDocument.id == item_id)
            .values(status=DocumentStatus.removed)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.rowcount > 0
