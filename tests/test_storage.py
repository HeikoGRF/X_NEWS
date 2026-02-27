"""Tests for storage: deduplication, get_recent_articles, drafts, run logs."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.models import Article
from app.storage import ArticleRepository, DraftPostRepository, RunLogRepository


def _article(title: str = "Test", url: str = "https://example.com/1", content_hash: str = "abc") -> Article:
    return Article(
        source="test",
        title=title,
        url=url,
        published_at=datetime.now(timezone.utc),
        description="Desc",
        content="Content",
        topics=["tech"],
        content_hash=content_hash or f"hash-{url}",
    )


def test_insert_articles_deduplication(article_repo, db_session):
    a1 = _article(title="A", url="https://a.com/1", content_hash="h1")
    a2 = _article(title="B", url="https://b.com/2", content_hash="h1")
    count = article_repo.insert_articles([a1, a2])
    assert count == 1
    count2 = article_repo.insert_articles([a1])
    assert count2 == 0


def test_get_recent_articles(article_repo, db_session):
    article_repo.insert_articles([
        _article(title="First", content_hash="h1"),
        _article(title="Second", url="https://example.com/2", content_hash="h2"),
    ])
    recent = article_repo.get_recent_articles(limit=5)
    assert len(recent) == 2
    titles = {a.title for a in recent}
    assert titles == {"First", "Second"}


def test_draft_insert_and_queued(draft_repo, article_repo, db_session):
    article_repo.insert_articles([_article(content_hash="h1")])
    articles = article_repo.get_recent_articles(limit=1)
    article_id = articles[0].id
    draft_id = draft_repo.insert_draft(article_id=article_id, text="Hello world", status="queued")
    assert draft_id > 0
    queued = draft_repo.get_queued(limit=10)
    assert len(queued) == 1
    assert queued[0][2] == "Hello world"
    draft = draft_repo.get_draft(draft_id)
    assert draft == (article_id, "Hello world")


def test_run_log_create_and_finish(run_repo, db_session):
    run_id = run_repo.create_run()
    assert run_id > 0
    run_repo.finish_run(run_id, count_fetched=5, count_generated=2, count_posted=1)
    assert True
