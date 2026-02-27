"""Tests for pipeline: run_once with mocked fetch and no real API calls."""

from __future__ import annotations

from unittest.mock import patch, MagicMock

from app.pipeline import run_once


@patch("app.pipeline.NewsClient")
@patch("app.pipeline.run_generation_phase")
@patch("app.pipeline.run_publishing_phase")
@patch("app.storage.get_config")
def test_run_once_completes_without_error(mock_storage_config, mock_pub, mock_gen, mock_client_cls):
    config = MagicMock()
    config.database_url = "sqlite:///:memory:"
    mock_storage_config.return_value = config
    import app.storage as storage_mod
    storage_mod._engine = None
    storage_mod._SessionLocal = None
    mock_client = MagicMock()
    mock_client.fetch_for_topics.return_value = []
    mock_client_cls.return_value = mock_client
    mock_gen.return_value = 0
    mock_pub.return_value = 0
    run_once()
    mock_gen.assert_called_once()
    mock_pub.assert_called_once()
