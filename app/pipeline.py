"""Pipeline: one-run fetch → generate → post with logging and quotas."""

from __future__ import annotations

import logging

from app.agent_orchestrator import run_generation_phase, run_publishing_phase
from app.config import get_config
from app.news_client import NewsClient
from app.storage import init_db, session_scope, ArticleRepository, RunLogRepository

logger = logging.getLogger(__name__)


def run_once() -> None:
    """
    Single pipeline run:
    1. Load config, init DB
    2. Fetch new articles, dedupe and persist
    3. Generation phase: draft posts, compliance, enqueue
    4. Publishing phase: post queued drafts to X
    5. Persist run log with counts
    """
    config = get_config()
    init_db()

    run_id = None
    count_fetched = 0
    count_generated = 0
    count_posted = 0
    errors: list[str] = []

    with session_scope() as session:
        run_id = RunLogRepository(session).create_run()

    # 1. Fetch and store articles
    try:
        client = NewsClient()
        articles = client.fetch_for_topics(config.news.topics)
        if not articles:
            logger.info("No new articles fetched")
        else:
            with session_scope() as session:
                repo = ArticleRepository(session)
                count_fetched = repo.insert_articles(articles)
            logger.info("Fetched %s articles, inserted %s new", len(articles), count_fetched)
    except Exception as e:
        logger.exception("Fetch failed: %s", e)
        errors.append(f"fetch: {e}")

    # 2. Generation phase
    try:
        count_generated = run_generation_phase(
            limit_articles=config.news.max_articles_per_run,
            max_drafts=config.scheduler.max_posts_per_run,
        )
    except Exception as e:
        logger.exception("Generation phase failed: %s", e)
        errors.append(f"generate: {e}")

    # 3. Publishing phase
    try:
        count_posted = run_publishing_phase(max_posts=config.scheduler.max_posts_per_run)
    except Exception as e:
        logger.exception("Publishing phase failed: %s", e)
        errors.append(f"post: {e}")

    # 4. Finish run log
    if run_id is not None:
        with session_scope() as session:
            RunLogRepository(session).finish_run(
                run_id,
                count_fetched=count_fetched,
                count_generated=count_generated,
                count_posted=count_posted,
                error_summary="; ".join(errors) if errors else None,
                status="failed" if errors else "completed",
            )

    logger.info(
        "Run %s finished: fetched=%s generated=%s posted=%s errors=%s",
        run_id,
        count_fetched,
        count_generated,
        count_posted,
        len(errors),
    )
