"""Tests for X client: dry-run and validation."""

from __future__ import annotations

import pytest

from app.x_client import XClient, XClientError, MAX_TEXT_LEN


def test_dry_run_returns_placeholder(monkeypatch):
    monkeypatch.setenv("X_DRY_RUN", "true")
    monkeypatch.setenv("X_API_KEY", "k")
    monkeypatch.setenv("X_API_SECRET", "s")
    monkeypatch.setenv("X_ACCESS_TOKEN", "t")
    monkeypatch.setenv("X_ACCESS_TOKEN_SECRET", "ts")
    client = XClient(dry_run=True)
    out = client.create_post("Hello world")
    assert out == "dry-run-id"


def test_create_post_rejects_empty():
    client = XClient(dry_run=True)
    with pytest.raises(XClientError, match="empty"):
        client.create_post("")


def test_create_post_rejects_over_length():
    client = XClient(dry_run=True)
    with pytest.raises(XClientError, match="280"):
        client.create_post("x" * (MAX_TEXT_LEN + 1))
