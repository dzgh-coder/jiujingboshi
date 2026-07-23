"""Celery worker task: scrape_url — async web scraping.

Fetches URL content, extracts text, creates a Contribution row with
source_type='scraped' and status='pending', then triggers auto-review.
"""

import time

from backend.workers.celery_app import celery_app


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def scrape_url(self, url: str, created_by: str) -> dict:
    """Fetch URL content, extract text, create Contribution, trigger auto-review.

    This runs asynchronously via Celery. The task:
      1. Fetches the URL content using requests/httpx
      2. Extracts readable text (basic HTML cleaning)
      3. Creates a Contribution row in the DB with source_type='scraped'
      4. Dispatches auto_review_contribution

    Args:
        url: The URL to scrape.
        created_by: ID of the admin user who initiated the scrape.

    Returns:
        dict with status, contribution_id, and summary.
    """
    # Import inside task to avoid early dependencies
    import asyncio
    import re
    import uuid
    from datetime import datetime, timezone

    from sqlalchemy import select

    try:
        import httpx
    except ImportError:
        # Fallback: try requests
        httpx = None

    from backend.db.session import async_session_factory
    from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType
    from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus

    task_id = self.request.id or "unknown"

    # 1. Fetch URL content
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
        # Update scrape task status to failed
        _update_scrape_task_status(task_id, url, ScrapeTaskStatus.failed, str(exc))
        raise self.retry(exc=exc)

    # 2. Extract text (remove HTML tags, scripts, styles)
    text_content = _extract_text_from_html(html_content)

    if not text_content or len(text_content.strip()) < 50:
        summary = "页面内容过短或无法提取有效文本"
        _update_scrape_task_status(task_id, url, ScrapeTaskStatus.failed, summary)
        return {"status": "failed", "url": url, "summary": summary}

    # 3. Create Contribution in DB
    title = _extract_title(html_content) or url
    # Truncate title
    if len(title) > 500:
        title = title[:497] + "..."

    contribution_id = str(uuid.uuid4())

    async def _create_contribution() -> str:
        async with async_session_factory() as session:
            try:
                contribution = Contribution(
                    id=contribution_id,
                    contributor_id=created_by,
                    title=title,
                    content=text_content[:10000],  # Limit content size
                    category="scraped",
                    source_type=ContributionSourceType.scraped,
                    source_url=url,
                    status=ContributionStatus.pending,
                )
                session.add(contribution)
                await session.flush()

                # Update scrape task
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

    # 4. Trigger auto-review
    from backend.workers.audit_tasks import auto_review_contribution
    auto_review_contribution.delay(contribution_id)

    return {
        "status": "completed",
        "url": url,
        "contribution_id": contribution_id,
        "title": title,
        "content_length": len(text_content),
    }


def _extract_text_from_html(html: str) -> str:
    """Extract readable text from HTML content.

    Uses regex-based cleanup. For a production system, consider using
    BeautifulSoup or trafilatura for better extraction quality.
    """
    import re

    # Remove script and style elements
    text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<noscript[^>]*>.*?</noscript>', '', text, flags=re.DOTALL | re.IGNORECASE)

    # Remove HTML comments
    text = re.sub(r'<!--.*?-->', '', text, flags=re.DOTALL)

    # Replace common block elements with newlines
    text = re.sub(r'</?(?:div|p|br|h[1-6]|li|tr|article|section|header|footer|nav|main|aside)[^>]*>', '\n', text, flags=re.IGNORECASE)

    # Remove remaining HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Decode HTML entities
    import html as html_module
    text = html_module.unescape(text)

    # Clean up whitespace
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()

    return text


def _extract_title(html: str) -> str | None:
    """Extract the <title> from HTML content."""
    import re
    match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
    if match:
        import html as html_module
        return html_module.unescape(match.group(1).strip())
    return None


def _update_scrape_task_status(task_id: str, url: str, status, summary: str | None = None):
    """Helper: update scrape task status in DB synchronously."""
    import asyncio
    from datetime import datetime, timezone

    from backend.db.session import async_session_factory
    from backend.models.scrape_task import ScrapeTask
    from sqlalchemy import select

    async def _update():
        async with async_session_factory() as session:
            try:
                result = await session.execute(
                    select(ScrapeTask).where(ScrapeTask.id == task_id)
                )
                task = result.scalar_one_or_none()
                if task:
                    task.status = status
                    if summary:
                        task.result_summary = summary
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
