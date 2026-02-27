"""Tools used by the agent: get articles, draft posts, compliance check, enqueue, publish."""

from __future__ import annotations

import logging
import re
from typing import Optional

from app.config import get_config
from app.models import Article
from app.storage import ArticleRepository, DraftPostRepository
from app.x_client import XClient, XClientError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Simple rule-based banned patterns (no hate, slurs, excessive sensationalism)
BANNED_PATTERNS = [
    r"\b(kill|murder|suicide)\s+(yourself|themselves)\b",
    r"\b(all\s+)?(jews|muslims|blacks|whites)\s+(are|should)\b",
    r"\b(hitler|nazi)\s+(was|is)\s+right\b",
    r"click\s*here\s*to\s*win",
    r"guaranteed\s+(\d+%?\s+)?(profit|returns|cure)",
]
MAX_POST_LEN = 280


def get_recent_articles(
    session: Session,
    limit: int = 10,
    topic: Optional[str] = None,
    exclude_already_drafted: bool = True,
) -> list[dict]:
    """Return recent articles from the store as dicts for the agent."""
    repo = ArticleRepository(session)
    articles = repo.get_recent_articles(limit=limit, topic=topic, exclude_already_drafted=exclude_already_drafted)
    return [
        {
            "id": a.id,
            "source": a.source,
            "title": a.title,
            "url": a.url,
            "description": a.description or "",
            "topics": a.topics,
        }
        for a in articles
    ]


def draft_x_post(
    article: Article | dict,
    style_preset: Optional[str] = None,
) -> str:
    """
    Use the LLM to produce one X-ready post from the article.
    Returns a single draft string (max 280 chars, one URL, no line breaks).
    """
    import google.generativeai as genai
    config = get_config()
    if not config.agent.api_key:
        # Fallback: simple template
        title = article.get("title", article.title) if isinstance(article, dict) else article.title
        url = article.get("url", article.url) if isinstance(article, dict) else article.url
        return f"{title[:200]} {url}"[:MAX_POST_LEN]
    genai.configure(api_key=config.agent.api_key)
    model = genai.GenerativeModel(config.agent.model_name)
    title = article.get("title", article.title) if isinstance(article, dict) else article.title
    url = article.get("url", article.url) if isinstance(article, dict) else article.url
    desc = article.get("description", "") if isinstance(article, dict) else (article.description or "")
    topics = article.get("topics", article.topics) if isinstance(article, dict) else article.topics
    style = style_preset or config.agent.style_preset
    prompt = f"""Write exactly one tweet for this news item. Rules:
- One line only, no line breaks. Max 280 characters total.
- Include the URL at the end: {url}
- Style: {style}. Make it catchy and shareable.
- Do not use hate, harassment, or misinformation. Be neutral on sensitive topics.
- Output ONLY the tweet text, nothing else.

Title: {title}
Description: {desc}
Topics: {topics}
"""
    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=config.agent.max_tokens,
                temperature=config.agent.temperature,
            ),
        )
        text = (response.text or "").strip().replace("\n", " ").strip()
        if len(text) > MAX_POST_LEN:
            text = text[: MAX_POST_LEN - 3] + "..."
        return text or f"{title[:200]} {url}"[:MAX_POST_LEN]
    except Exception as e:
        logger.warning("LLM draft failed: %s", e)
        title = article.get("title", article.title) if isinstance(article, dict) else article.title
        url = article.get("url", article.url) if isinstance(article, dict) else article.url
        return f"{title[:200]} {url}"[:MAX_POST_LEN]


def check_compliance(text: str) -> tuple[bool, Optional[str]]:
    """
    Rule-based compliance check. Returns (ok, reason).
    Rejects banned patterns and enforces length.
    """
    if not text or len(text) > MAX_POST_LEN:
        return False, "empty or over 280 characters"
    for pat in BANNED_PATTERNS:
        if re.search(pat, text, re.I):
            return False, f"content matches restricted pattern"
    return True, None


def enqueue_for_posting(session: Session, article_id: int, text: str) -> int:
    """Persist draft and set status to queued. Returns draft_id."""
    repo = DraftPostRepository(session)
    draft_id = repo.insert_draft(article_id=article_id, text=text, status="queued")
    return draft_id


def publish_now(session: Session, draft_id: int) -> tuple[bool, Optional[str]]:
    """
    Post the draft to X and update status. Returns (success, x_post_id or error_message).
    """
    repo = DraftPostRepository(session)
    draft = repo.get_draft(draft_id)
    if not draft:
        return False, "draft not found or not queued"
    _, text = draft
    try:
        client = XClient()
        x_post_id = client.create_post(text)
        repo.mark_posted(draft_id, x_post_id)
        return True, x_post_id
    except XClientError as e:
        repo.mark_failed(draft_id, str(e))
        return False, str(e)
