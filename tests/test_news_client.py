"""Tests for news client normalization and fetch (with mocked HTTP)."""

from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

from app.news_client import NewsClient, _normalize_article, _content_hash


def test_content_hash_deterministic():
    h1 = _content_hash("a", "t", "u", "2024-01-01")
    h2 = _content_hash("a", "t", "u", "2024-01-01")
    assert h1 == h2
    assert _content_hash("b", "t", "u", "2024-01-01") != h1


def test_normalize_article():
    raw = {
        "source": {"id": "bbc", "name": "BBC"},
        "title": "  Headline  ",
        "url": "https://bbc.com/1",
        "publishedAt": "2024-06-01T12:00:00Z",
        "description": "Desc",
        "content": "Content",
        "author": "Author",
    }
    a = _normalize_article(raw, "tech")
    assert a.source == "bbc"
    assert a.title == "Headline"
    assert a.url == "https://bbc.com/1"
    assert a.topics == ["tech"]
    assert len(a.content_hash) == 64


@patch("app.news_client.httpx.Client")
def test_fetch_top_headlines_returns_articles(mock_client):
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "articles": [
            {"source": {"id": "x"}, "title": "T", "url": "https://u", "publishedAt": "2024-01-01T00:00:00Z"},
        ]
    }
    mock_resp.raise_for_status = MagicMock()
    mock_client.return_value.__enter__.return_value.get.return_value = mock_resp
    client = NewsClient(api_key="fake")
    articles = client.fetch_top_headlines(category="technology", page_size=10)
    assert len(articles) == 1
    assert articles[0].title == "T"
