# ============================================================================
# 模块: es_setup.py — Elasticsearch 索引初始化
# ============================================================================
# 【功能】在应用启动时自动创建 ES 索引 (如果不存在)。
#         定义了两个索引的映射 (Mapping) 结构。
#
# 【原理】
# 1. 为什么需要索引映射 (Mapping)？
#    ES 的 Mapping 类似于数据库的 DDL (CREATE TABLE)：
#    它定义了"文档中有什么字段、每个字段是什么类型、如何索引"。
#    特别是 `dense_vector` 类型的字段，必须明确定义维度 (dims) 和相似度函数。
#
# 2. dense_vector — ES 的向量字段：
#    dims=1024: 向量长度 1024 维 (对应 Qwen text-embedding-v3 的输出维度)
#    index=True: 启用向量索引 (HNSW 图结构)
#    similarity=cosine: 用余弦相似度衡量向量间的距离
#    ES 8.x 原生支持 kNN 搜索，不需要额外插件
#
# 3. keyword vs text：
#    - keyword: 精确匹配字段 (如 document_id, alcohol_type, status)
#      用于过滤 (filter)、排序 (sort)、聚合 (aggregation)
#    - text: 全文搜索字段 (如 chunk_text, title, summary)
#      会被分词器切分后建立倒排索引
#
# 4. number_of_shards / number_of_replicas：
#    - shards=1: 索引只分 1 个主分片 (开发/小规模环境够用)
#    - replicas=0: 无副本 (开发环境不需要高可用)
#    生产环境应根据数据量和可用性需求调整
#
# 【逻辑】启动时 (main.py lifespan) 调用 create_es_indices()，
#         检查两个索引是否存在 → 不存在则创建。
#         idempotent (幂等)，重复调用不会报错。
#
# 【引用】
#   - 被 main.py lifespan 事件处理器调用
#   - 被 embedder.py 的 ESIndexWriter._ensure_indices() 冗余保底
#
# 【索引命名】jjb_chunks (分块) + jjb_documents (文档摘要)，
#          可在 .env 中通过 ES_INDEX_CHUNKS / ES_INDEX_DOCUMENTS 覆盖。
#
# 【技术栈】Elasticsearch 8.x — dense_vector (kNN 原生支持), keyword, text, date
# ============================================================================

from elasticsearch import AsyncElasticsearch
from backend.core.config import get_settings

settings = get_settings()

# ============================================================================
# 索引 1: jjb_chunks — 文本块索引 (检索的主数据源)
# ============================================================================
# 【原理】每个文档被切分为多个 chunk (文本块)，每个 chunk 独立索引。
#         用户的查询 → 向量化 → 在这个索引中做 kNN + BM25 混合检索。
#         块之间通过 prev_chunk_id/next_chunk_id 形成逻辑链表。

CHUNKS_INDEX_MAPPING = {
    # --- 分片设置 ---
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},

    # --- 字段映射 ---
    "mappings": {
        "properties": {
            # ---- 核心字段 ----
            "chunk_text": {"type": "text", "analyzer": "standard"},
            """块的文本内容 — text 类型，用 standard 分词器做 BM25 全文搜索"""

            "chunk_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            """1024 维向量 — Qwen embedding 输出，用余弦相似度做 kNN 向量检索"""

            # ---- 关联字段 ----
            "document_id": {"type": "keyword"},
            """所属文档的 ID — keyword 类型用于精确匹配过滤"""

            "chunk_index": {"type": "integer"},
            """块在文档中的序号 — 从 0 开始"""

            "section_path": {"type": "keyword"},
            """块所在章节路径 — 如 "第一章 > 酿造工艺 > 制曲" """

            # ---- 分类标签 ----
            "alcohol_type": {"type": "keyword"},
            """酒类类型: baijiu / wine / beer / whisky / sake / spirits"""

            "category": {"type": "keyword"},
            """知识分类: brewing / tasting / history / brand 等"""

            "keywords": {"type": "keyword"},
            """从文档中提取的关键词列表"""

            # ---- 来源信息 ----
            "source_type": {"type": "keyword"},
            """来源类型: prebuilt (预置) / scraped (抓取) / user_upload (用户上传)"""

            "status": {"type": "keyword"},
            """状态: published / pending_review / removed"""

            # ---- 块间链 — 支持上下文扩展 ---
            # 【原理】相邻块通过 ID 链表连接。检索命中一个块后，
            #         可通过 prev/next 拉取上下文块，提供更完整的背景信息。
            "prev_chunk_id": {"type": "keyword"},
            # prev_chunk_id: 前一个块的 ES _id — 为 None 表示是文档的第一块

            "next_chunk_id": {"type": "keyword"},
            # next_chunk_id: 后一个块的 ES _id — 为 None 表示是文档的最后一块
        }
    },
}

# ============================================================================
# 索引 2: jjb_documents — 文档摘要索引
# ============================================================================
# 【原理】每个入库存的文档在这里有一条摘要记录。
#         包含文档级别的元数据 (标题、作者、分类) 和摘要向量。
#         可用于文档级别的语义匹配和去重。

DOCUMENTS_INDEX_MAPPING = {
    # --- 分片设置 ---
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},

    # --- 字段映射 ---
    "mappings": {
        "properties": {
            # ---- 核心字段 ----
            "title": {"type": "text", "analyzer": "standard"},
            """文档标题 — text 类型支持全文搜索"""

            "author": {"type": "keyword"},
            """作者 — keyword 类型精确匹配"""

            "summary": {"type": "text"},
            """文档摘要 (前 3 段截取) — text 全文索引"""

            "summary_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            """摘要的 1024 维向量 — 用于文档级语义搜索"""

            # ---- 分类标签 (与 chunks 索引保持一致) ----
            "alcohol_type": {"type": "keyword"},
            "category": {"type": "keyword"},
            "source_type": {"type": "keyword"},

            # ---- 统计字段 ----
            "chunk_count": {"type": "integer"},
            """该文档包含的 chunk 数量"""

            # ---- 状态与时间 ----
            "status": {"type": "keyword"},
            # status 字段: published / pending_review / removed

            "created_at": {"type": "date"},
            # created_at 字段: 入库时间
        }
    },
}


async def create_es_indices(es: AsyncElasticsearch) -> None:
    """创建 ES 索引 (如果不存在)

    【原理】应用启动时执行，通过 ES indices.exists() 检查两个索引是否存在:
      - jjb_chunks: 分块索引
      - jjb_documents: 文档摘要索引
      对每个不存在的索引，调用 indices.create() 按映射定义创建。

    【幂等性】多次调用安全 — 已存在的索引不会被修改或覆盖。
             这意味着修改 Mapping 后需要手动删除旧索引重建。

    【注意】此处不创建索引别名 (alias)。
            生产环境建议使用别名进行零停机索引切换。

    参数:
        es: AsyncElasticsearch 客户端实例
    """
    for index_name, mapping in [
        (settings.es_index_chunks, CHUNKS_INDEX_MAPPING),
        (settings.es_index_documents, DOCUMENTS_INDEX_MAPPING),
    ]:
        exists = await es.indices.exists(index=index_name)
        if not exists:
            await es.indices.create(index=index_name, body=mapping)
