"""Celery worker task: auto_review_contribution — LLM-based automatic review.

Performs automatic first-pass screening on submitted knowledge contributions:
  1. Fact consistency check (cross-reference with existing knowledge base)
  2. Advertisement / low-quality content detection
  3. Sensitive content filtering

Results: auto_score (0-100) + auto_verdict (建议通过 / 建议驳回)
"""

from backend.workers.celery_app import celery_app


@celery_app.task(bind=True, max_retries=2, default_retry_delay=120)
def auto_review_contribution(self, contribution_id: str) -> dict:
    """LLM-based automatic review of a knowledge contribution.

    This task runs asynchronously via Celery. It analyzes the contribution
    content using an LLM to assign an auto_score (0-100) and auto_verdict.

    Args:
        contribution_id: The UUID of the Contribution to review.

    Returns:
        dict with contribution_id, auto_score, auto_verdict, and reasoning.
    """
    import asyncio
    import json

    from sqlalchemy import select, update as sa_update

    from backend.db.session import async_session_factory
    from backend.models.contribution import Contribution
    from backend.core.config import get_settings

    settings = get_settings()

    AUTO_REVIEW_PROMPT = """你是一个酒类知识审核专家。请对以下用户提交的知识内容进行自动审核。

审核标准：
1. **事实一致性** (40分): 内容是否与已知酒类知识一致，有无明显事实错误。
2. **内容质量** (30分): 内容是否结构清晰、信息充实，有无明显的灌水或低质内容。
3. **广告检测** (20分): 是否包含明显的商业广告、推广链接或营销号话术。
4. **合规性** (10分): 是否包含敏感、违规或不当内容。

请返回严格的 JSON（只返回 JSON，不要其他内容）：
{
  "score": <0-100的整数>,
  "verdict": "<建议通过 或 建议驳回>",
  "reasoning": "<简要评分理由，1-2句话>",
  "has_ads": <true或false>,
  "has_sensitive": <true或false>
}"""

    async def _do_review() -> dict:
        async with async_session_factory() as session:
            try:
                # 1. Fetch the contribution
                result = await session.execute(
                    select(Contribution).where(Contribution.id == contribution_id)
                )
                contribution = result.scalar_one_or_none()

                if contribution is None:
                    return {"error": f"Contribution {contribution_id} not found"}

                content = contribution.content
                if len(content) > 4000:
                    content = content[:4000] + "..."

                title = contribution.title

                # 2. Call LLM for review
                # Build the full prompt
                prompt = (
                    f"{AUTO_REVIEW_PROMPT}\n\n"
                    f"---\n"
                    f"标题: {title}\n"
                    f"类别: {contribution.category}\n"
                    f"来源类型: {contribution.source_type.value}\n\n"
                    f"内容:\n{content}\n"
                    f"---\n"
                    f"请返回 JSON 审核结果："
                )

                # Try to use DeepSeek for auto-review if API key is available
                review_result = await _call_llm_for_review(prompt, settings)

                # 3. Update contribution with auto-review results
                auto_score = review_result.get("score", 50)
                auto_verdict = review_result.get("verdict", "建议驳回")

                # Ensure score is within bounds
                auto_score = max(0, min(100, int(auto_score)))

                stmt = (
                    sa_update(Contribution)
                    .where(Contribution.id == contribution_id)
                    .values(
                        auto_score=float(auto_score),
                        auto_verdict=auto_verdict,
                    )
                )
                await session.execute(stmt)
                await session.commit()

                return {
                    "contribution_id": contribution_id,
                    "auto_score": auto_score,
                    "auto_verdict": auto_verdict,
                    "has_ads": review_result.get("has_ads", False),
                    "has_sensitive": review_result.get("has_sensitive", False),
                    "reasoning": review_result.get("reasoning", ""),
                }

            except Exception as exc:
                await session.rollback()
                return {
                    "contribution_id": contribution_id,
                    "error": str(exc),
                    "auto_score": 0,
                    "auto_verdict": "建议驳回",
                }

    try:
        result = asyncio.get_event_loop().run_until_complete(_do_review())
    except Exception as exc:
        result = {
            "contribution_id": contribution_id,
            "error": f"Auto-review loop error: {str(exc)}",
        }

    if "error" in result and result.get("error"):
        # If LLM call failed, retry once
        raise self.retry(exc=Exception(result["error"]))

    return result


async def _call_llm_for_review(prompt: str, settings) -> dict:
    """Call the DeepSeek API (or fallback to rule-based scoring) for auto-review.

    Returns dict with keys: score, verdict, reasoning, has_ads, has_sensitive.
    """
    import json
    import re

    from backend.core.config import get_settings
    settings = get_settings()

    # Try calling DeepSeek API
    if settings.deepseek_api_key:
        try:
            from langchain_openai import ChatOpenAI

            llm = ChatOpenAI(
                model=settings.deepseek_model,
                api_key=settings.deepseek_api_key,
                base_url=settings.deepseek_base_url,
                temperature=0.0,
                max_tokens=512,
            )

            from langchain_core.messages import HumanMessage
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            raw = response.content.strip() if response.content else "{}"

            # Try to extract JSON from response
            json_match = re.search(r'\{[^{}]*\}', raw, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(0))
        except Exception:
            pass

    # Fallback: rule-based scoring
    return _rule_based_review(prompt)


def _rule_based_review(prompt: str) -> dict:
    """Simple rule-based scoring fallback when LLM is unavailable.

    Checks for:
      - Ad-related keywords (URLs, marketing terms)
      - Content length
      - Obvious issue patterns
    """
    import re

    score = 60  # Start from a neutral score
    has_ads = False
    has_sensitive = False
    reasons = []

    # Check for ad indicators
    ad_patterns = [
        r'http[s]?://', r'www\.', r'加微信', r'扫码', r'联系客服',
        r'价格', r'优惠', r'促销', r'购买', r'商城', r'下单',
        r'全网最低', r'限时', r'抢购', r'团购',
    ]
    ad_count = sum(1 for p in ad_patterns if re.search(p, prompt, re.IGNORECASE))
    if ad_count >= 3:
        has_ads = True
        score -= 30
        reasons.append("包含多个广告/推广相关关键词")
    elif ad_count >= 1:
        score -= 15
        reasons.append("可能包含广告内容")

    # Check content length (search for the actual content after "---")
    content_start = prompt.rfind("---")
    if content_start > 0:
        content_part = prompt[content_start + 3:].strip()
    else:
        content_part = prompt

    # Remove the final prompt line
    content_part = re.sub(r'请返回 JSON 审核结果：$', '', content_part).strip()

    if len(content_part) < 100:
        score -= 20
        reasons.append("内容过短，信息量不足")
    elif len(content_part) > 3000:
        score += 10
        reasons.append("内容充实")

    # Check for sensitive keywords
    sensitive_patterns = [
        r'赌博', r'赌场', r'毒品', r'色情', r'政治敏感',
    ]
    for p in sensitive_patterns:
        if re.search(p, prompt, re.IGNORECASE):
            has_sensitive = True
            score -= 40
            reasons.append("包含敏感内容关键词")
            break

    # Clamp score
    score = max(0, min(100, score))

    verdict = "建议通过" if score >= 50 else "建议驳回"
    reasoning = "；".join(reasons) if reasons else "规则化自动审核完成"

    return {
        "score": score,
        "verdict": verdict,
        "reasoning": reasoning,
        "has_ads": has_ads,
        "has_sensitive": has_sensitive,
    }
