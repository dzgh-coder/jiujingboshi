"""Post-processor: citation extraction, health reminder, and FAQ caching.

Handles three responsibilities after the LLM has generated a response:
1. Parse [N] style citations into structured source references
2. Check for binge-drinking keywords and trigger health reminders
3. Cache high-quality answers to Redis FAQ store
"""

import re

from redis.asyncio import Redis

from backend.core.config import get_settings
from backend.pipelines.query.faq_interceptor import FAQInterceptor

settings = get_settings()


class PostProcessor:
    """Post-process a generated response: citations, health checks, FAQ caching."""

    def __init__(self, redis: Redis):
        self.redis = redis
        self.faq = FAQInterceptor(redis)

    # ------------------------------------------------------------------
    # Citation extraction
    # ------------------------------------------------------------------

    @staticmethod
    def extract_citations(full_response: str) -> tuple[str, list[dict]]:
        """Extract [N] style citations from the response body.

        Returns a tuple of (clean_response, sources_list).
        sources_list contains dicts with {"index": int, "label": str}.
        """
        # Find the "参考来源" section if present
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
                response_body = full_response[:match.start()].strip()
                sources_text = match.group(0)
                # Parse individual source lines like "- [1] Title | Section"
                source_lines = re.findall(
                    r"[-*]\s*\[(\d+)\]\s*(.+?)(?=\n[-*]\s*\[\d+\]|\Z)",
                    sources_text,
                    re.DOTALL,
                )
                for idx, line in source_lines:
                    sources.append({
                        "index": int(idx),
                        "label": line.strip(),
                    })
                break

        return response_body, sources

    # ------------------------------------------------------------------
    # Health reminder check
    # ------------------------------------------------------------------

    _BINGE_PATTERN = re.compile(
        "|".join(re.escape(kw) for kw in settings.binge_keywords),
        re.IGNORECASE,
    )

    _HIGH_ABV_PATTERN = re.compile(
        r"(\d{1,3})\s*(?:度|°|%vol|%v/v|vol%?)",
        re.IGNORECASE,
    )

    # Track consecutive high-ABV queries per user (in-process dict — lightweight)
    _high_abv_tracker: dict[str, int] = {}

    def check_health_reminder(self, query: str, user_id: str) -> str | None:
        """Check if the query triggers a health reminder.

        Returns a reminder string or None.
        """
        if not user_id:
            return None

        # Rule 1: binge keywords
        if self._BINGE_PATTERN.search(query):
            return self._build_reminder()

        # Rule 2: track consecutive high-ABV queries
        abv_match = self._HIGH_ABV_PATTERN.search(query)
        is_high_abv_query = False
        if abv_match:
            try:
                abv = float(abv_match.group(1))
                if abv >= settings.high_abv_threshold:
                    is_high_abv_query = True
            except ValueError:
                pass

        # Also check for well-known high-ABV keywords without explicit numbers
        high_abv_keywords = ["高度酒", "烈酒", "白酒", "威士忌", "伏特加", "白兰地", "金酒", "朗姆酒", "龙舌兰"]
        if any(kw in query for kw in high_abv_keywords):
            is_high_abv_query = True

        if is_high_abv_query:
            self._high_abv_tracker[user_id] = self._high_abv_tracker.get(user_id, 0) + 1
            if self._high_abv_tracker[user_id] >= settings.high_abv_consecutive:
                self._high_abv_tracker[user_id] = 0  # reset
                return self._build_reminder()
        else:
            # Reset counter on non-ABV query
            self._high_abv_tracker[user_id] = 0

        return None

    @staticmethod
    def _build_reminder() -> str:
        return (
            "酒经博士温馨提示：小酌怡情，大饮伤身。"
            "根据《中国居民膳食指南》，成年男性每日酒精摄入不超过25g"
            "（约50度白酒50ml），女性不超过15g。"
            "未成年人、孕妇、驾驶员请勿饮酒。"
        )

    # ------------------------------------------------------------------
    # FAQ caching
    # ------------------------------------------------------------------

    async def cache_to_faq(
        self,
        query_vector: list[float],
        answer: str,
        sources: list[dict],
    ) -> None:
        """Cache the QA pair to Redis FAQ for future fast retrieval."""
        try:
            await self.faq.store(query_vector, answer, sources)
        except Exception:
            # Silently ignore cache write failures — non-critical
            pass
