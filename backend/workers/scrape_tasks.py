# ============================================================================
# 模块: workers/scrape_tasks.py — 网页抓取 Celery 任务
# ============================================================================
# 【功能】异步抓取网页内容，提取文本，创建知识贡献，触发自动审核。
#
# 【流程】
#   1. HTTTP GET → 获取网页 HTML
#   2. 正则去除 script/style/noscript/注释 → 提取文本
#   3. 提取 <title> → 作为贡献标题
#   4. 创建 Contribution (source_type=scraped, status=pending)
#   5. 更新 ScrapeTask 状态为 completed
#   6. 触发 auto_review_contribution 任务
#
# 【容错】
#   - 失败自动重试 3 次 (互例 60s)
#   - 内容太短 (<50 字符) → 标记失败
#   - 网络错误 → 重试
#
# 【引用】由 celery_app 注册，被 api/admin/scrape.py 的 scrape_url.delay() 调用
# ============================================================================

import time

from backend.workers.celery_app import celery_app


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def scrape_url(self, url: str, created_by: str) -> dict:
    """异步抓取网页内容 → 创建 Contribution → 触发自动审核

    【Celery task 参数】
      bind=True: 绑定 self → 可访问 self.request (任务 ID, 重试次数等)
      max_retries=3: 最多重试 3 次
      default_retry_delay=60: 重试间隔 60 秒
    """
    import asyncio
    import re
    import uuid
    from datetime import datetime, timezone

    from sqlalchemy import select

    try:
        import httpx
    except ImportError:
        httpx = None

    from backend.db.session import async_session_factory
    from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType
    from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus

    task_id = self.request.id or "unknown"

    # 1. 获取网页内容
    try:
        if httpx:
            with httpx.Client(timeout=30, follow_redirects=True) as client:
                response = client.get(url)
                response.raise_for_status()
                html_content = response.text
        else:
            import requests as req
            response = req.get(url, timeout=30)
            response.raise_for_status()
            html_content = response.text
    except Exception as exc:
        _update_scrape_task_status(task_id, url, ScrapeTaskStatus.failed, str(exc))
        raise self.retry(exc=exc)

    # 2. 提取文本 (去除 HTML)
    text_content = _extract_text_from_html(html_content)

    if not text_content or len(text_content.strip()) < 50:
        summary = "页面内容过短或无法提取有效文本"
        _update_scrape_task_status(task_id, url, ScrapeTaskStatus.failed, summary)
        return {"status": "failed", "url": url, "summary": summary}

    # 3. 创建 Contribution
    title = _extract_title(html_content) or url
    if len(title) > 500:
        title = title[:497] + "..."

    contribution_id = str(uuid.uuid4())

    async def _create_contribution() -> str:
        async with async_session_factory() as session:
            try:
                contribution = Contribution(
                    id=contribution_id, contributor_id=created_by,
                    title=title, content=text_content[:10000],
                    category="scraped",
                    source_type=ContributionSourceType.scraped,
                    source_url=url, status=ContributionStatus.pending,
                )
                session.add(contribution)
                await session.flush()

                # 更新爬虫任务状态
                task_result = await session.execute(
                    select(ScrapeTask).where(ScrapeTask.id == task_id)
                )
                scrape_task = task_result.scalar_one_or_none()
                if scrape_task:
                    scrape_task.status = ScrapeTaskStatus.completed
                    scrape_task.result_summary = f"成功抓取，标题: {title}，内容长度: {len(text_content)} 字符"
                    scrape_task.completed_at = datetime.now(timezone.utc)

                await session.commit()
            except Exception:
                await session.rollback()
                raise
        return contribution_id

    try:
        asyncio.get_event_loop().run_until_complete(_create_contribution())
    except Exception as exc:
        summary = f"创建贡献记录失败: {str(exc)}"
        _update_scrape_task_status(task_id, url, ScrapeTaskStatus.failed, summary)
        raise self.retry(exc=exc)

    # 4. 触发自动审核
    from backend.workers.audit_tasks import auto_review_contribution
    auto_review_contribution.delay(contribution_id)

    return {
        "status": "completed", "url": url,
        "contribution_id": contribution_id, "title": title,
        "content_length": len(text_content),
    }


def _extract_text_from_html(html: str) -> str:
    """从 HTML 中提取可读文本 (正则清理脚本/样式/标签)"""
    import re

    # 移除不可见元素
    text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<noscript[^>]*>.*?</noscript>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)

    # 块级元素 → 换行
    text = re.sub(r'</?(?:div|p|br|h[1-6]|li|tr|article|section|header|footer|nav|main|aside)[^>]*>',
                  '\n', text, flags=re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)  # 去除剩余标签

    import html as html_module
    text = html_module.unescape(text)  # 解码 HTML 实体 (&amp; → &)

    # 空白规范化
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _extract_title(html: str) -> str | None:
    """从 <title> 标签提取网页标题"""
    import re
    match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
    if match:
        import html as html_module
        return html_module.unescape(match.group(1).strip())
    return None


def _update_scrape_task_status(task_id: str, url: str, status, summary: str | None = None):
    """辅助函数: 更新 DB 中的爬虫任务状态 (同步)"""
    import asyncio
    from datetime import datetime, timezone
    from backend.db.session import async_session_factory
    from backend.models.scrape_task import ScrapeTask
    from sqlalchemy import select

    async def _update():
        async with async_session_factory() as session:
            try:
                result = await session.execute(select(ScrapeTask).where(ScrapeTask.id == task_id))
                task = result.scalar_one_or_none()
                if task:
                    task.status = status
                    if summary: task.result_summary = summary
                    if status in ("completed", "failed"):
                        task.completed_at = datetime.now(timezone.utc)
                    await session.commit()
            except Exception:
                await session.rollback()

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import asyncio as aio
            aio.ensure_future(_update())
        else:
            loop.run_until_complete(_update())
    except Exception:
        pass
