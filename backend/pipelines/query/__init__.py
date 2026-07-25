# ============================================================================
# 模块: pipelines/query/ — RAG 查询流水线
# ============================================================================
# 【功能】实现 RAG 问答核心流程的 8 个子组件:
#   - query_rewriter.py: 多轮对话查询改写 (指代消解)
#   - faq_interceptor.py: FAQ 语义缓存 (余弦相似度匹配)
#   - hybrid_retriever.py: ES kNN + BM25 + RRF 混合检索
#   - reranker.py: BGE-Reranker 交叉编码器精排
#   - context_assembler.py: 上下文去重/截断/标注
#   - generator.py: DeepSeek Chat 流式生成
#   - post_processor.py: 引用提取/健康提醒/FAQ 缓存
#   - pipeline.py: 上述 8 步的编排器 (入口)
#
# 【架构】每个组件都是独立可测试的类/函数。
#         pipeline.py 编排它们，SSE 事件在每一步 yield。
# ============================================================================
"""Query pipeline package."""
