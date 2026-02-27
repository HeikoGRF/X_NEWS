"""Scheduler: run pipeline on an interval or cron using APScheduler."""

from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from app.config import get_config
from app.pipeline import run_once

logger = logging.getLogger(__name__)


def _job() -> None:
    try:
        run_once()
    except Exception as e:
        logger.exception("Scheduled run failed: %s", e)


def run_scheduler() -> None:
    """Run the pipeline on schedule (interval or cron) until interrupted."""
    config = get_config()
    scheduler = BlockingScheduler()
    interval_minutes = config.scheduler.interval_minutes
    cron_expr = (config.scheduler.cron_expression or "").strip()

    if cron_expr and cron_expr.count(" ") >= 4:
        # e.g. "0 * * * *" (every hour)
        parts = cron_expr.split()
        scheduler.add_job(
            _job,
            "cron",
            minute=parts[0] if len(parts) > 0 else "0",
            hour=parts[1] if len(parts) > 1 else "*",
            day=parts[2] if len(parts) > 2 else "*",
            month=parts[3] if len(parts) > 3 else "*",
            day_of_week=parts[4] if len(parts) > 4 else "*",
        )
        logger.info("Scheduler started with cron: %s", cron_expr)
    else:
        scheduler.add_job(_job, "interval", minutes=max(1, interval_minutes))
        logger.info("Scheduler started with interval %s minutes", interval_minutes)

    scheduler.start()
