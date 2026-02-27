"""X (Twitter) API v2 client: create tweet with OAuth 1.0a user context and dry-run support."""

from __future__ import annotations

import logging
import time
from typing import Optional

import requests
from requests_oauthlib import OAuth1Session

from app.config import get_config

logger = logging.getLogger(__name__)

TWEETS_URL = "https://api.twitter.com/2/tweets"
MAX_TEXT_LEN = 280


class XClientError(Exception):
    """X API request or config error."""
    pass


class XClient:
    """X API v2 client for posting tweets. Supports dry-run to skip actual POST."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_secret: Optional[str] = None,
        access_token: Optional[str] = None,
        access_token_secret: Optional[str] = None,
        dry_run: Optional[bool] = None,
    ) -> None:
        config = get_config()
        self.api_key = api_key or config.x.api_key
        self.api_secret = api_secret or config.x.api_secret
        self.access_token = access_token or config.x.access_token
        self.access_token_secret = access_token_secret or config.x.access_token_secret
        self.dry_run = dry_run if dry_run is not None else config.x.dry_run

    def _session(self) -> OAuth1Session:
        return OAuth1Session(
            client_key=self.api_key,
            client_secret=self.api_secret,
            resource_owner_key=self.access_token,
            resource_owner_secret=self.access_token_secret,
        )

    def create_post(self, text: str) -> str:
        """
        Post a tweet. Returns the tweet id (or a placeholder in dry-run).
        Raises XClientError on API or validation errors.
        """
        text = (text or "").strip()
        if not text:
            raise XClientError("Post text is empty")
        if len(text) > MAX_TEXT_LEN:
            raise XClientError(f"Post text exceeds {MAX_TEXT_LEN} characters")

        if self.dry_run:
            logger.info("X dry-run: would post (%d chars) %s", len(text), text[:80] + "..." if len(text) > 80 else text)
            return "dry-run-id"

        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                session = self._session()
                resp = session.post(
                    TWEETS_URL,
                    json={"text": text},
                    timeout=30,
                )
                if resp.status_code == 429:
                    # Rate limit
                    reset = int(resp.headers.get("x-rate-limit-reset", 0)) or (int(time.time()) + 60)
                    wait = max(60, reset - int(time.time()))
                    logger.warning("X API rate limit; waiting %s s", wait)
                    time.sleep(min(wait, 120))
                    continue
                if resp.status_code >= 500:
                    last_err = XClientError(f"X API server error: {resp.status_code} {resp.text}")
                    time.sleep(2 ** attempt)
                    continue
                resp.raise_for_status()
                data = resp.json()
                tweet_id = (data.get("data") or {}).get("id")
                if not tweet_id:
                    raise XClientError(f"X API response missing tweet id: {data}")
                return tweet_id
            except requests.RequestException as e:
                last_err = XClientError(str(e))
                logger.warning("X API request attempt %s failed: %s", attempt + 1, e)
                if attempt < 2:
                    time.sleep(2 ** attempt)
        raise last_err or XClientError("X API request failed")
