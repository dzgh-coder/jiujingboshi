from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from sqlalchemy import select, func, update as sa_update, delete as sa_delete

from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.knowledge_item import KnowledgeItem
from backend.core.config import get_settings

settings = get_settings()


class KnowledgeService:
    """Knowledge base CRUD + category tree + ES search."""

    # ------------------------------------------------------------------
    # Category Tree (hard-coded from §4 of the design spec)
    # ------------------------------------------------------------------

    KNOWLEDGE_TREE: list[dict] = [
        {
            "name": "baijiu",
            "label": "白酒",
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
            "name": "wine",
            "label": "葡萄酒",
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
            "name": "beer",
            "label": "啤酒",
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
            "name": "whisky",
            "label": "威士忌",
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
            "name": "sake",
            "label": "清酒",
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
            "name": "spirits",
            "label": "其他烈酒",
            "children": [
                {"name": "brandy", "label": "白兰地"}, {"name": "vodka", "label": "伏特加"},
                {"name": "gin", "label": "金酒"}, {"name": "rum", "label": "朗姆酒"},
                {"name": "tequila", "label": "龙舌兰"}, {"name": "cocktail", "label": "鸡尾酒"},
            ],
        },
        {
            "name": "general",
            "label": "通用知识",
            "children": [
                {"name": "health", "label": "健康饮酒"},
                {"name": "glassware", "label": "酒器鉴赏"},
                {"name": "laws", "label": "法律法规"},
            ],
        },
    ]

    def __init__(self, db: AsyncSession, es: AsyncElasticsearch):
        self.db = db
        self.es = es

    # ------------------------------------------------------------------
    # Tree
    # ------------------------------------------------------------------

    async def get_tree(self, with_counts: bool = True) -> list[dict]:
        """Return the full knowledge category tree, optionally annotated with doc counts."""
        tree = self.KNOWLEDGE_TREE

        if with_counts:
            # Count published documents per category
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
                node = dict(node)
                count = cat_counts.get(node["name"], 0)
                children = node.get("children", [])
                if children:
                    child_nodes = [annotate(c) for c in children]
                    child_count = sum(c["count"] for c in child_nodes)
                    node["children"] = child_nodes
                    node["count"] = child_count + count
                else:
                    node["count"] = count
                    node["children"] = []
                return node

            return [annotate(n) for n in tree]

        return tree

    # ------------------------------------------------------------------
    # ES Search
    # ------------------------------------------------------------------

    async def search(
        self,
        query: str,
        filters: dict | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Search chunks via ES multi-match + optional filters.

        Returns: {"total": int, "page": int, "page_size": int, "items": list[dict]}
        """
        from_offset = (page - 1) * page_size

        must_clauses = [
            {
                "multi_match": {
                    "query": query,
                    "fields": ["chunk_text", "chunk_text.standard"],
                    "type": "best_fields",
                }
            }
        ]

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
                    "must": must_clauses,
                    "filter": es_filter,
                }
            },
            "highlight": {
                "fields": {"chunk_text": {"fragment_size": 150, "number_of_fragments": 2}}
            },
        }

        try:
            resp = await self.es.search(
                index=settings.es_index_chunks, body=body, source=True
            )
        except Exception:
            return {"total": 0, "page": page, "page_size": page_size, "items": []}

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

        return {
            "total": total_count,
            "page": page,
            "page_size": page_size,
            "items": items,
        }

    # ------------------------------------------------------------------
    # Admin: list / update / remove
    # ------------------------------------------------------------------

    async def list_items(
        self,
        page: int = 1,
        page_size: int = 20,
        filters: dict | None = None,
    ) -> dict:
        """Admin list of KnowledgeDocument entries with pagination and filters."""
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

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # Paginate
        offset = (page - 1) * page_size
        stmt = stmt.order_by(KnowledgeDocument.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        documents = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(documents),
        }

    async def update_item(self, item_id: str, data: dict) -> KnowledgeDocument | None:
        """Update a KnowledgeDocument by id. Returns updated document or None."""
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
            .returning(KnowledgeDocument)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.scalar_one_or_none()

    async def remove_item(self, item_id: str) -> bool:
        """Soft-remove a KnowledgeDocument (set status to removed)."""
        stmt = (
            sa_update(KnowledgeDocument)
            .where(KnowledgeDocument.id == item_id)
            .values(status=DocumentStatus.removed)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.rowcount > 0
