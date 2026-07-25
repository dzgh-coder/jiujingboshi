# ============================================================================
# 模块: query/post_processor.py — 回答后处理 (引用/健康/缓存)
# ============================================================================
# 【功能】在 LLM 完成回答生成后执行三个后处理步骤:
#   1. 从回答中提取 [N] 格式的引文
#   2. 检查是否需要触发健康饮酒提醒
#   3. 将本次问答对缓存到 Redis FAQ
#
# 【原理】
# 1. 引文提取 (Citation Extraction):
#    LLM 输出中可能包含 "🔖 参考来源: ..." 或 "[1] 茅台酿造工艺.md"
#    正则从回答中分离出正文和引文列表 → 前端用 CitationCard 组件渲染
#
# 2. 健康提醒 (Health Reminder):
#    两阶段触发:
#      a) 即时触发: 用户直接提到"喝醉/醉酒/拼酒/灌酒/酗酒"关键词
#      b) 累计触发: 连续 N 次查询高度酒 (≥40°) → 提醒适度饮酒
#    计数器存储: 在内存字典 (PostProcessor._high_abv_tracker) 中
#    提醒重置: 用户查询一个非高度酒问题 → 计数器归零
#    这是一个产品功能 (CSR), 体现了系统的社会责任感。
#
# 3. FAQ 缓存 (FAQ Caching):
#    每次成功的 RAG 回答 → 异步存入 Redis FAQ (fire-and-forget)
#    缓存的 key=jjb_faq:{uuid}, value={vector, answer, sources}
#    下次相似问题命中 → 跳过完整 RAG → 即时返回
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 7 调用
# ============================================================================

import re

from redis.asyncio import Redis

from backend.core.config import get_settings
from backend.pipelines.query.faq_interceptor import FAQInterceptor

settings = get_settings()


class PostProcessor:
    """后处理器: 引文提取 / 健康检查 / FAQ 缓存"""

    def __init__(self, redis: Redis):
        self.redis = redis
        self.faq = FAQInterceptor(redis)

    # ====================================================================
    # 1. 引文提取
    # ====================================================================

    @staticmethod
    def extract_citations(full_response: str) -> tuple[str, list[dict]]:
        """从 LLM 回答中提取 [N] 格式的引文

        【匹配逻辑】
          在回答末尾搜索 "参考来源" / "参考文献" / "来源" 段落:
          → 提取每个 "- [1] 标题 | 章节" 行
          → 分离: response_body (不含引文的回答正文) + sources (结构化引文列表)

        返回:
          (clean_response, [{"index": 1, "label": "茅台酿造工艺"}, ...])
        """
        # 匹配"参考来源"段落的多种中文表述
        sources_section_patterns = [
            r"\n*🔖\s*参考来源[：:][\s\S]*",
            r"\n*参考来源[：:][\s\S]*",
            r"\n*参考文献[：:][\s\S]*",
            r"\n*来源[：:][\s\S]*",
        ]

        response_body = full_response
        sources: list[dict] = []

        for pattern in sources_section_patterns:
            match = re.search(pattern, full_response)
            if match:
                response_body = full_response[:match.start()].strip()  # 答案正文
                sources_text = match.group(0)                           # 参考来源段落

                # 解析每行: "- [1] 文档标题 | 章节"
                source_lines = re.findall(
                    r"[-*]\s*\[(\d+)\]\s*(.+?)(?=\n[-*]\s*\[\d+\]|\Z)",
                    sources_text, re.DOTALL,
                )
                for idx, line in source_lines:
                    sources.append({"index": int(idx), "label": line.strip()})
                break

        return response_body, sources

    # ====================================================================
    # 2. 健康饮酒提醒
    # ====================================================================

    # 预编译正则 (性能优化: 编译一次,重复使用)
    _BINGE_PATTERN = re.compile(
        "|".join(re.escape(kw) for kw in settings.binge_keywords),
        re.IGNORECASE,
    )
    _HIGH_ABV_PATTERN = re.compile(
        r"(\d{1,3})\s*(?:度|°|%vol|%v/v|vol%?)",  # 匹配 "53度" "40°" "12%vol" 等
        re.IGNORECASE,
    )

    # 高度酒查询计数器 (进程内内存 — 重启后清零)
    # 【局限性】进程重启会丢失计数。生产环境应用 Redis 替代。
    _high_abv_tracker: dict[str, int] = {}

    def check_health_reminder(self, query: str, user_id: str) -> str | None:
        """检查是否触发健康饮酒提醒

        【触发规则】
          Rule 1: 用户问题包含 binge_keywords 中的任何词 → 立即提醒
            ("喝醉", "醉酒", "拼酒", "灌酒", "酗酒")
          Rule 2: 用户连续 3 次查询高度酒 (≥40° 或关键词) → 累积触发提醒 + 重置计数
          Rule 3: 用户查询非高度酒 → 重置计数

        【返回】提醒消息字符串或 None
        """
        if not user_id:
            return None

        # Rule 1: 高风险关键词 → 立即触发
        if self._BINGE_PATTERN.search(query):
            return self._build_reminder()

        # Rule 2: 高度酒连续查询检测
        abv_match = self._HIGH_ABV_PATTERN.search(query)
        is_high_abv_query = False
        if abv_match:
            try:
                abv = float(abv_match.group(1))
                if abv >= settings.high_abv_threshold:
                    is_high_abv_query = True
            except ValueError:
                pass

        # 检测常见高度酒关键词 (不含具体度数但上下文可知是高度酒)
        high_abv_keywords = ["高度酒", "烈酒", "白酒", "威士忌", "伏特加", "白兰地", "金酒", "朗姆酒", "龙舌兰"]
        if any(kw in query for kw in high_abv_keywords):
            is_high_abv_query = True

        if is_high_abv_query:
            self._high_abv_tracker[user_id] = self._high_abv_tracker.get(user_id, 0) + 1
            if self._high_abv_tracker[user_id] >= settings.high_abv_consecutive:
                self._high_abv_tracker[user_id] = 0  # 触发后重置
                return self._build_reminder()
        else:
            # 非高度酒查询 → 重置计数器
            self._high_abv_tracker[user_id] = 0

        return None

    @staticmethod
    def _build_reminder() -> str:
        """构建健康饮酒提醒消息 (基于中国居民膳食指南)"""
        return (
            "酒经博士温馨提示：小酌怡情，大饮伤身。"
            "根据《中国居民膳食指南》，成年男性每日酒精摄入不超过25g"
            "（约50度白酒50ml），女性不超过15g。"
            "未成年人、孕妇、驾驶员请勿饮酒。"
        )

    # ====================================================================
    # 3. FAQ 缓存
    # ====================================================================

    async def cache_to_faq(
        self, query_vector: list[float], answer: str, sources: list[dict],
    ) -> None:
        """将 QA 对异步缓存到 Redis FAQ (fire-and-forget)

        【注意】失败时静默忽略 — FAQ 缓存失败不影响核心问答功能。
        """
        try:
            await self.faq.store(query_vector, answer, sources)
        except Exception:
            pass  # 非关键 — 缓存失败只增加一次无缓存查询的开销
