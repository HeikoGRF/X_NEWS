"""Load configuration from environment and optional config.yaml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

# Path to optional YAML config (project root or X_NEWS_CONFIG env)
_CONFIG_PATH = os.getenv("X_NEWS_CONFIG") or str(Path(__file__).resolve().parent.parent / "config.yaml")


def _load_yaml_if_exists() -> dict[str, Any]:
    if not Path(_CONFIG_PATH).exists():
        return {}
    with open(_CONFIG_PATH) as f:
        return yaml.safe_load(f) or {}


def _get(key: str, default: Any = None, coerce=str) -> Any:
    raw = os.getenv(key)
    if raw is not None:
        if coerce is bool:
            return raw.strip().lower() in ("1", "true", "yes")
        return coerce(raw) if coerce is not str else raw
    yaml_data = _load_yaml_if_exists()
    for part in key.lower().replace("_", " ").split():
        key_camel = part if part in yaml_data else None
        if key_camel is None:
            for k in yaml_data:
                if k.lower().replace("-", " ") == part:
                    key_camel = k
                    break
        if key_camel is not None:
            yaml_data = yaml_data[key_camel]
            continue
        return default
    return yaml_data if yaml_data else default


class NewsConfig:
    """News API configuration."""

    def __init__(self) -> None:
        self.api_key: str = _get("NEWS_API_KEY", "")
        self.base_url: str = _get("NEWS_API_BASE_URL", "https://newsapi.org/v2")
        _topics = _get("NEWS_TOPICS", "technology")
        self.topics: list[str] = (
            [t.strip() for t in _topics.split(",")] if isinstance(_topics, str) else (_topics or ["technology"])
        )
        self.language: str = _get("NEWS_LANGUAGE", "en")
        self.max_articles_per_run: int = int(_get("NEWS_MAX_ARTICLES_PER_RUN", "20"))
        self.freshness_hours: int = int(_get("NEWS_FRESHNESS_HOURS", "24"))


class XConfig:
    """X (Twitter) API configuration."""

    def __init__(self) -> None:
        self.api_key: str = _get("X_API_KEY", "")
        self.api_secret: str = _get("X_API_SECRET", "")
        self.bearer_token: str = _get("X_BEARER_TOKEN", "")
        self.access_token: str = _get("X_ACCESS_TOKEN", "")
        self.access_token_secret: str = _get("X_ACCESS_TOKEN_SECRET", "")
        self.account_handle: str = _get("X_ACCOUNT_HANDLE", "")
        self.dry_run: bool = _get("X_DRY_RUN", "true", coerce=bool)
        _tags = _get("X_DEFAULT_HASHTAGS", "news")
        self.default_hashtags: list[str] = (
            [t.strip() for t in _tags.split(",")] if isinstance(_tags, str) else (_tags or ["news"])
        )


class AgentConfig:
    """Agent/LLM configuration."""

    def __init__(self) -> None:
        self.model_name: str = _get("AGENT_MODEL", "gemini-1.5-flash")
        self.api_key: str = _get("GEMINI_API_KEY", "") or _get("GOOGLE_API_KEY", "")
        self.max_tokens: int = int(_get("AGENT_MAX_TOKENS", "512"))
        self.temperature: float = float(_get("AGENT_TEMPERATURE", "0.7"))
        self.style_preset: str = _get("AGENT_STYLE_PRESET", "concise, intriguing, neutral")


class SchedulerConfig:
    """Scheduling configuration."""

    def __init__(self) -> None:
        self.cron_expression: str = _get("SCHEDULER_CRON", "0 * * * *")  # every hour
        self.interval_minutes: int = int(_get("SCHEDULER_INTERVAL_MINUTES", "60"))
        self.max_posts_per_run: int = int(_get("SCHEDULER_MAX_POSTS_PER_RUN", "5"))


class Config:
    """Top-level config aggregating all sections."""

    def __init__(self) -> None:
        self.news = NewsConfig()
        self.x = XConfig()
        self.agent = AgentConfig()
        self.scheduler = SchedulerConfig()
        self.database_url: str = _get("DATABASE_URL", "sqlite:///./x_news.db")


def get_config() -> Config:
    return Config()
