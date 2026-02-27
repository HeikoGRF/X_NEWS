"""News API client: fetch headlines/everything and normalize to Article."""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from app.config import get_config
from app.models import Article

logger = logging.getLogger(__name__)

# NewsAPI response article shape
_RAW_ARTICLE = dict


def _parse_iso(s: Optional[str]) -> datetime:
    if not s:
        return datetime.now(timezone.utc)
    try:
        if s.endswith("Z"):
            s = s.replace("Z", "+00:00")
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return datetime.now(timezone.utc)


def _content_hash(source: str, title: str, url: str, published_at: str) -> str:
    raw = f"{source}|{title}|{url}|{published_at}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _normalize_article(raw: _RAW_ARTICLE, topic: str) -> Article:
    source = (raw.get("source") or {})
    source_id = source.get("id") or source.get("name") or "unknown"
    published_at = _parse_iso(raw.get("publishedAt"))
    title = (raw.get("title") or "").strip() or "No title"
    url = (raw.get("url") or "").strip()
    description = (raw.get("description") or "").strip() or None
    content = (raw.get("content") or "").strip() or None
    author = (raw.get("author") or "").strip() or None
    content_hash = _content_hash(
        source_id, title, url, raw.get("publishedAt") or ""
    )
    return Article(
        source=source_id,
        title=title,
        url=url,
        published_at=published_at,
        description=description,
        content=content,
        topics=[topic],
        content_hash=content_hash,
        author=author,
    )


class NewsClient:
    """NewsAPI.org v2 client with retries and normalization."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        language: Optional[str] = None,
        max_articles_per_run: int = 20,
        freshness_hours: int = 24,
    ) -> None:
        config = get_config()
        self.api_key = api_key or config.news.api_key
        self.base_url = (base_url or config.news.base_url).rstrip("/")
        self.language = language or config.news.language
        self.max_articles_per_run = max_articles_per_run or config.news.max_articles_per_run
        self.freshness_hours = freshness_hours or config.news.freshness_hours

    def _request(self, path: str, params: dict) -> dict:
        url = f"{self.base_url}{path}"
        params = {**params, "apiKey": self.api_key}
        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=30.0) as client:
                    r = client.get(url, params=params)
                    r.raise_for_status()
                    return r.json()
            except (httpx.HTTPError, httpx.RequestError) as e:
                last_err = e
                logger.warning("News API request attempt %s failed: %s", attempt + 1, e)
                if attempt < 2:
                    time.sleep(2 ** attempt)
        raise last_err or RuntimeError("News API request failed")

    def fetch_top_headlines(
        self,
        *,
        category: Optional[str] = None,
        country: Optional[str] = None,
        q: Optional[str] = None,
        page_size: int = 100,
    ) -> list[Article]:
        """Fetch top headlines. Use category or country or q (not mixed with sources)."""
        params: dict = {
            "pageSize": min(page_size, 100),
            "language": self.language,
        }
        if category:
            params["category"] = category
        if country:
            params["country"] = country
        if q:
            params["q"] = q
        data = self._request("/top-headlines", params)
        topic = category or q or "headlines"
        articles = data.get("articles") or []
        return [_normalize_article(a, topic) for a in articles if (a.get("title") and a.get("url"))]

    def fetch_everything(
        self,
        q: str,
        *,
        from_date: Optional[datetime] = None,
        sort_by: str = "publishedAt",
        page_size: int = 100,
    ) -> list[Article]:
        """Search everything. q is required."""
        params: dict = {
            "q": q,
            "language": self.language,
            "sortBy": sort_by,
            "pageSize": min(page_size, 100),
        }
        if from_date is None:
            from_date = datetime.now(timezone.utc) - timedelta(hours=self.freshness_hours)
        params["from"] = from_date.strftime("%Y-%m-%dT%H:%M:%SZ")
        data = self._request("/everything", params)
        articles = data.get("articles") or []
        return [_normalize_article(a, q) for a in articles if (a.get("title") and a.get("url"))]

    def fetch_for_topics(self, topics: Optional[list[str]] = None) -> list[Article]:
        """Fetch articles for configured topics (headlines per topic + everything for each)."""
        config = get_config()
        topics = topics or config.news.topics
        seen_hashes: set[str] = set()
        out: list[Article] = []
        from_date = datetime.now(timezone.utc) - timedelta(hours=self.freshness_hours)

        for topic in topics:
            if len(out) >= self.max_articles_per_run:
                break
            try:
                # Prefer everything so we can use same API for all topics
                articles = self.fetch_everything(
                    q=topic,
                    from_date=from_date,
                    page_size=min(50, self.max_articles_per_run - len(out)),
                )
            except Exception:
                try:
                    articles = self.fetch_top_headlines(category=topic, page_size=20)
                except Exception as e:
                    logger.warning("Fetch failed for topic %s: %s", topic, e)
                    continue
            for a in articles:
                if a.content_hash not in seen_hashes and len(out) < self.max_articles_per_run:
                    seen_hashes.add(a.content_hash)
                    out.append(a)
        return out
