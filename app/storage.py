"""Database session and repositories for articles, drafts, run logs."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator, Optional

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_config
from app.models import (
    Article,
    ArticleModel,
    Base,
    DraftPostModel,
    RunLogModel,
)

_engine = None
_SessionLocal = None


def get_engine():
    global _engine
    if _engine is None:
        config = get_config()
        _engine = create_engine(
            config.database_url,
            connect_args={"check_same_thread": False} if "sqlite" in config.database_url else {},
        )
    return _engine


def get_session_factory():
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=get_engine())
    return _SessionLocal


def init_db() -> None:
    """Create tables if they do not exist."""
    Base.metadata.create_all(bind=get_engine())


@contextmanager
def session_scope() -> Iterator[Session]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _article_from_model(m: ArticleModel) -> Article:
    return Article(
        id=m.id,
        source=m.source,
        title=m.title,
        url=m.url,
        published_at=m.published_at,
        description=m.description,
        content=m.content,
        topics=m.topics or [],
        content_hash=m.content_hash,
        author=m.author,
    )


class ArticleRepository:
    """Persistence for articles with deduplication by content_hash."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def insert_articles(self, articles: list[Article]) -> int:
        """Insert articles, skipping duplicates by content_hash. Returns count inserted."""
        inserted = 0
        for a in articles:
            exists = self._session.execute(
                select(ArticleModel.id).where(ArticleModel.content_hash == a.content_hash)
            ).scalar_one_or_none()
            if exists is not None:
                continue
            now = datetime.now(timezone.utc)
            row = ArticleModel(
                source=a.source,
                title=a.title,
                url=a.url,
                published_at=a.published_at,
                description=a.description,
                content=a.content,
                topics=a.topics,
                content_hash=a.content_hash,
                author=a.author,
                created_at=now,
            )
            self._session.add(row)
            self._session.flush()
            a.id = row.id
            inserted += 1
        return inserted

    def get_recent_articles(
        self,
        limit: int = 20,
        topic: Optional[str] = None,
        exclude_already_drafted: bool = True,
    ) -> list[Article]:
        """Return recent articles, optionally filtered by topic and excluding those with drafts."""
        q = select(ArticleModel).order_by(ArticleModel.published_at.desc()).limit(limit * 3)
        rows = list(self._session.execute(q).scalars().all())
        if topic:
            rows = [r for r in rows if topic in (r.topics or [])]
        if exclude_already_drafted:
            out = []
            for r in rows:
                if not r.drafts:
                    out.append(_article_from_model(r))
                    if len(out) >= limit:
                        break
            return out
        return [_article_from_model(r) for r in rows[:limit]]


class DraftPostRepository:
    """Persistence for draft posts and their status."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def insert_draft(self, article_id: int, text: str, status: str = "draft") -> int:
        now = datetime.now(timezone.utc)
        row = DraftPostModel(
            article_id=article_id,
            text=text,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self._session.add(row)
        self._session.flush()
        return row.id

    def enqueue(self, draft_id: int) -> None:
        self._update_status(draft_id, "queued")

    def mark_posted(self, draft_id: int, x_post_id: str) -> None:
        row = self._session.get(DraftPostModel, draft_id)
        if row:
            row.status = "posted"
            row.x_post_id = x_post_id
            row.updated_at = datetime.now(timezone.utc)

    def mark_failed(self, draft_id: int, error_message: str) -> None:
        self._update_status(draft_id, "failed", error_message=error_message)

    def _update_status(self, draft_id: int, status: str, error_message: Optional[str] = None) -> None:
        row = self._session.get(DraftPostModel, draft_id)
        if row:
            row.status = status
            row.updated_at = datetime.now(timezone.utc)
            if error_message is not None:
                row.error_message = error_message

    def get_queued(self, limit: int = 10) -> list[tuple[int, int, str]]:
        """Return (draft_id, article_id, text) for queued drafts."""
        q = (
            select(DraftPostModel.id, DraftPostModel.article_id, DraftPostModel.text)
            .where(DraftPostModel.status == "queued")
            .order_by(DraftPostModel.created_at.asc())
            .limit(limit)
        )
        return list(self._session.execute(q).all())

    def get_draft(self, draft_id: int) -> Optional[tuple[int, str]]:
        """Return (article_id, text) for a queued draft by id, or None."""
        row = self._session.get(DraftPostModel, draft_id)
        if not row or row.status != "queued":
            return None
        return (row.article_id, row.text)


class RunLogRepository:
    """Persistence for pipeline run logs."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_run(self) -> int:
        now = datetime.now(timezone.utc)
        row = RunLogModel(started_at=now, status="running")
        self._session.add(row)
        self._session.flush()
        return row.id

    def finish_run(
        self,
        run_id: int,
        count_fetched: int = 0,
        count_generated: int = 0,
        count_posted: int = 0,
        error_summary: Optional[str] = None,
        status: str = "completed",
    ) -> None:
        row = self._session.get(RunLogModel, run_id)
        if row:
            row.finished_at = datetime.now(timezone.utc)
            row.status = status
            row.count_fetched = count_fetched
            row.count_generated = count_generated
            row.count_posted = count_posted
            row.error_summary = error_summary
