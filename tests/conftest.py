"""Pytest fixtures: in-memory DB, mock config."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Generator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base
from app.storage import ArticleRepository, DraftPostRepository, RunLogRepository


@pytest.fixture(scope="function")
def db_engine():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def db_session(db_engine) -> Generator[Session, None, None]:
    factory = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@pytest.fixture
def article_repo(db_session):
    return ArticleRepository(db_session)


@pytest.fixture
def draft_repo(db_session):
    return DraftPostRepository(db_session)


@pytest.fixture
def run_repo(db_session):
    return RunLogRepository(db_session)
