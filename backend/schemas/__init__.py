# ============================================================================
# 模块: schemas/ — Pydantic 数据校验模型 (请求/响应 Schema)
# ============================================================================
# 【功能】定义所有 API 接口的请求体和响应体结构。
#         FastAPI 使用这些 Schema 自动进行数据校验、序列化和文档生成。
#
# 【原理】Pydantic 是 Python 的数据校验库 — FastAPI 的核心依赖之一:
#   1. 请求校验: 路由函数执行前，FastAPI 用 Pydantic 自动校验请求体
#      - 类型不对 → 422 Unprocessable Entity
#      - 必填字段缺失 → 422
#      - 约束违反 (如 min_length) → 422
#      这省去了大量手写 if/else 校验代码。
#
#   2. 响应序列化: 路由函数返回后，FastAPI 用 Pydantic 自动将 Python 对象转为 JSON
#      - response_model 参数指定返回格式
#      - 自动排除未在 response_model 中定义的字段 (安全性)
#
#   3. Swagger 文档: 从 Pydantic 模型自动生成 API 文档
#      - 字段类型、约束、描述 → OpenAPI schema → Swagger UI
#
# 【Schema vs ORM Model 的区别 (重要!)】
#   - ORM Model (models/): 定义数据库表结构 — SQLAlchemy 负责
#   - Pydantic Schema (schemas/): 定义 API 接口结构 — Pydantic 负责
#   两者分离的原因:
#     1. API 返回的结构 ≠ 数据库表结构 (API 可能隐藏/转换/合并字段)
#     2. 安全性: 不直接暴露数据库模型，防止敏感字段 (如 password_hash) 泄露
#     3. 版本控制: API 格式可以独立于数据库 schema 演变
#
# 【子模块一览】
#   - auth.py:        登录/注册的请求和响应
#   - chat.py:        RAG 对话、SSE 事件、引文来源、视觉识别
#   - contribution.py: 知识贡献的提交和状态
#   - knowledge.py:   知识库树形结构、文档列表、搜索结果
#   - audit.py:       审核操作、审核队列、审核日志
#   - scrape.py:      爬虫任务创建和列表
#   - analytics.py:   数据看板总览、查询热度、知识覆盖面
#
# 【from_attributes=True 说明】
#   当 Schema 需要从 ORM 对象直接序列化时配置此项。
#   例如: KnowledgeDocumentResponse.model_validate(knowledge_doc_orm)
#   等价于 v1 的 orm_mode=True。
#
# 【引用】所有 API 路由文件 (api/public/* 和 api/admin/*) 通过 schemas 定义接口格式
# ============================================================================
