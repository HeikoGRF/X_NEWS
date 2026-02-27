"""Agent orchestration: generation phase (draft from articles) and publishing phase (post to X)."""

from __future__ import annotations

import logging
from typing import Optional

from app.agent_tools import (
    check_compliance,
    draft_x_post,
    enqueue_for_posting,
    get_recent_articles,
    publish_now,
)
from app.config import get_config
from app.storage import session_scope

logger = logging.getLogger(__name__)

# System instructions for content policy (referenced in tools and logs)
CONTENT_POLICY = (
    "No hate, harassment, or misinformation. Be careful with health, finance, and politics. "
    "One URL per post, max 280 characters, no line breaks."
)


def run_generation_phase(
    limit_articles: int = 10,
    max_drafts: Optional[int] = None,
    topic: Optional[str] = None,
) -> int:
    """
    Fetch recent articles from store, draft X posts, run compliance check, enqueue approved ones.
    Returns count of drafts enqueued.
    """
    config = get_config()
    max_drafts = max_drafts or config.scheduler.max_posts_per_run
    count = 0
    with session_scope() as session:
        articles = get_recent_articles(
            session,
            limit=limit_articles,
            topic=topic,
            exclude_already_drafted=True,
        )
        if not articles:
            logger.info("No articles to draft from")
            return 0
        for art in articles:
            if count >= max_drafts:
                break
            article_id = art["id"]
            if not article_id:
                continue
            try:
                text = draft_x_post(art, style_preset=config.agent.style_preset)
                ok, reason = check_compliance(text)
                if not ok:
                    logger.warning("Draft rejected: %s", reason)
                    continue
                enqueue_for_posting(session, article_id, text)
                count += 1
                logger.info("Enqueued draft for article %s", article_id)
            except Exception as e:
                logger.exception("Draft/enqueue failed for article %s: %s", article_id, e)
    return count


def run_publishing_phase(max_posts: Optional[int] = None) -> int:
    """
    Take up to max_posts queued drafts and post each to X. Returns count posted.
    """
    config = get_config()
    max_posts = max_posts or config.scheduler.max_posts_per_run
    posted = 0
    with session_scope() as session:
        from app.storage import DraftPostRepository
        repo = DraftPostRepository(session)
        queued = repo.get_queued(limit=max_posts)
        for draft_id, _article_id, _text in queued:
            success, result = publish_now(session, draft_id)
            if success:
                posted += 1
                logger.info("Posted draft %s as X id %s", draft_id, result)
            else:
                logger.warning("Post failed for draft %s: %s", draft_id, result)
    return posted
