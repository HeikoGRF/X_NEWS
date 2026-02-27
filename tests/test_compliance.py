"""Tests for compliance check and length enforcement."""

from __future__ import annotations

import pytest

from app.agent_tools import check_compliance, MAX_POST_LEN


def test_compliance_accepts_clean_short():
    ok, reason = check_compliance("Breaking: New study shows progress in renewable energy. https://example.com")
    assert ok is True
    assert reason is None


def test_compliance_rejects_empty():
    ok, reason = check_compliance("")
    assert ok is False
    assert "empty" in (reason or "").lower() or "280" in (reason or "")


def test_compliance_rejects_over_length():
    ok, reason = check_compliance("x" * (MAX_POST_LEN + 1))
    assert ok is False


def test_compliance_rejects_banned_pattern():
    ok, reason = check_compliance("Some text with click here to win something")
    assert ok is False
