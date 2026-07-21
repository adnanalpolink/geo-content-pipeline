"""Thin DataForSEO REST client: auth, retry/backoff, and disk caching.

IMPORTANT: DataForSEO has multiple product lines (Labs, SERP, On-Page, Content
Analysis, Business Data) and endpoint paths/params do shift over time. The
paths used in dataforseo/keywords.py, serp.py, and content.py are believed
correct as of recent DataForSEO v3 docs but should be verified against your
account's active subscriptions and https://docs.dataforseo.com before relying
on this in production — see the "verify" notes in each of those modules.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path

import requests

from utils.retry import RetryableError, with_retry

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.dataforseo.com/v3"
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class DataForSEOClient:
    def __init__(self, cache_dir: Path | None = None, cache_ttl_days: int = 7):
        login = os.environ.get("DATAFORSEO_LOGIN")
        password = os.environ.get("DATAFORSEO_PASSWORD")
        if not login or not password:
            raise RuntimeError(
                "DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD are not set. "
                "Copy .env.example to .env and fill them in."
            )
        self._auth = (login, password)
        self._cache_dir = cache_dir or Path("dataforseo_cache")
        self._cache_ttl_seconds = cache_ttl_days * 86400

    def post(self, endpoint: str, payload: list[dict], use_cache: bool = True) -> dict:
        cache_key = self._cache_key(endpoint, payload)
        if use_cache:
            cached = self._read_cache(cache_key)
            if cached is not None:
                logger.info("DataForSEO cache hit: %s", endpoint)
                return cached

        result = self._post_live(endpoint, payload)

        tasks = result.get("tasks") or []
        for task in tasks:
            if task.get("status_code") not in (20000, 20100):
                logger.warning(
                    "DataForSEO task warning [%s]: %s",
                    task.get("status_code"),
                    task.get("status_message"),
                )

        if use_cache:
            self._write_cache(cache_key, result)
        return result

    @with_retry(max_attempts=5)
    def _post_live(self, endpoint: str, payload: list[dict]) -> dict:
        url = f"{_BASE_URL}{endpoint}"
        try:
            response = requests.post(url, auth=self._auth, json=payload, timeout=60)
        except (requests.ConnectionError, requests.Timeout) as e:
            raise RetryableError(str(e)) from e

        if response.status_code in _RETRYABLE_STATUS:
            raise RetryableError(f"{response.status_code}: {response.text[:300]}")
        response.raise_for_status()
        return response.json()

    def _cache_key(self, endpoint: str, payload: list[dict]) -> str:
        raw = json.dumps({"endpoint": endpoint, "payload": payload}, sort_keys=True)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.json"

    def _read_cache(self, key: str) -> dict | None:
        path = self._cache_path(key)
        if not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self._cache_ttl_seconds:
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def _write_cache(self, key: str, data: dict) -> None:
        path = self._cache_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
