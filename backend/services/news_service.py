"""News API retrieval, normalization, caching, and error handling."""

import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from typing import Any
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from backend.errors import APIError


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_timestamp(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def _valid_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return value.strip()


def _normalize_article(raw: dict[str, Any]) -> dict[str, Any] | None:
    url = _valid_url(raw.get("url"))
    if not url:
        return None
    source = raw.get("source") or {}
    if not isinstance(source, dict):
        source = {}
    return {
        "title": raw.get("title") or "",
        "description": raw.get("description") or "",
        "author": raw.get("author") or "",
        "source_name": source.get("name") or "",
        "source_id": source.get("id") or "",
        "published_at": _normalize_timestamp(raw.get("publishedAt")),
        "url": url,
        "image_url": _valid_url(raw.get("urlToImage")),
        "content": raw.get("content") or "",
    }


def deduplicate_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    seen_urls = set()
    seen_titles = set()
    for article in articles:
        normalized = _normalize_article(article)
        if normalized is None:
            continue
        url_key = normalized["url"].lower()
        title_key = re.sub(
            r"[^a-z0-9]+",
            "",
            normalized["title"].lower(),
        )
        if url_key in seen_urls or (title_key and title_key in seen_titles):
            continue
        seen_urls.add(url_key)
        if title_key:
            seen_titles.add(title_key)
        result.append(normalized)
    return result


class NewsCache:
    def __init__(self, ttl_seconds: int, max_size: int) -> None:
        self.ttl_seconds = max(1, ttl_seconds)
        self.max_size = max(1, max_size)
        self._entries: OrderedDict[str, tuple[float, dict[str, Any]]] = (
            OrderedDict()
        )

    def get(self, key: str) -> dict[str, Any] | None:
        item = self._entries.get(key)
        if item is None:
            return None
        created, value = item
        if monotonic() - created > self.ttl_seconds:
            self._entries.pop(key, None)
            return None
        self._entries.move_to_end(key)
        return value

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._entries[key] = (monotonic(), value)
        self._entries.move_to_end(key)
        while len(self._entries) > self.max_size:
            self._entries.popitem(last=False)


class NewsService:
    def __init__(
        self,
        api_key: str = "",
        base_url: str = "https://newsapi.org/v2",
        timeout: float = 15,
        max_results: int = 20,
        lookback_days: int = 30,
        language: str = "en",
        cache_ttl: int = 900,
        enabled: bool = True,
        retries: int = 2,
        cache_max_size: int = 128,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = max(1.0, float(timeout))
        self.max_results = max(1, min(100, int(max_results)))
        self.lookback_days = max(1, int(lookback_days))
        self.language = language or "en"
        self.enabled = enabled
        self.retries = max(0, int(retries))
        self.cache = NewsCache(cache_ttl, cache_max_size)
        self.last_successful_connection: str | None = None
        self._session = session or requests.Session()
        if session is None:
            retry = Retry(
                total=self.retries,
                connect=self.retries,
                read=self.retries,
                status=self.retries,
                backoff_factor=0.5,
                status_forcelist=(429, 500, 502, 503, 504),
                allowed_methods=frozenset({"GET"}),
                raise_on_status=False,
            )
            self._session.mount("https://", HTTPAdapter(max_retries=retry))

    def status(self) -> dict[str, Any]:
        configured = bool(self.api_key)
        return {
            "configured": configured,
            "enabled": self.enabled,
            "service_available": configured and self.enabled,
            "availability_status": (
                "available"
                if configured and self.enabled
                else "disabled"
                if not self.enabled
                else "not_configured"
            ),
            "last_known_successful_connection": self.last_successful_connection,
            "limitations": [
                "News API plan restrictions and delayed content may apply.",
                "Descriptions and excerpts may be truncated.",
                "Search queries are sent to a third-party service.",
            ],
        }

    def _validate_base_url(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme != "https" or parsed.hostname != "newsapi.org":
            raise APIError(
                503,
                "news_api_configuration_error",
                "The configured News API base URL is not trusted.",
            )

    def _request(
        self,
        endpoint: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        if not self.enabled:
            raise APIError(
                503,
                "news_api_disabled",
                "News API retrieval is disabled.",
            )
        if not self.api_key:
            raise APIError(
                503,
                "news_api_not_configured",
                "News API is not configured.",
            )
        self._validate_base_url()
        request_params = dict(params)
        request_params["apiKey"] = self.api_key
        try:
            response = self._session.get(
                f"{self.base_url}/{endpoint}",
                params=request_params,
                timeout=self.timeout,
            )
        except requests.Timeout as error:
            raise APIError(
                503,
                "news_api_timeout",
                "News API did not respond before the timeout.",
            ) from error
        except requests.ConnectionError as error:
            raise APIError(
                503,
                "news_api_connection_error",
                "News API could not be reached.",
            ) from error

        if response.status_code == 401:
            raise APIError(
                503,
                "news_api_authentication_failed",
                "News API authentication failed.",
            )
        if response.status_code == 429:
            raise APIError(
                503,
                "news_api_rate_limited",
                "News API quota or rate limit was reached.",
            )
        if response.status_code == 426:
            raise APIError(
                503,
                "news_api_plan_restriction",
                "News API plan restrictions prevented this request.",
            )
        if response.status_code == 400:
            raise APIError(
                400,
                "news_api_invalid_parameters",
                "News API rejected the requested parameters.",
            )
        if response.status_code >= 500:
            raise APIError(
                503,
                "news_api_service_unavailable",
                "News API is temporarily unavailable.",
            )
        if response.status_code != 200:
            raise APIError(
                503,
                "news_api_upstream_error",
                "News API returned an unexpected response.",
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise APIError(
                502,
                "news_api_invalid_response",
                "News API returned invalid JSON.",
            ) from error
        if payload.get("status") != "ok":
            raise APIError(
                502,
                "news_api_invalid_response",
                "News API returned an invalid response.",
            )
        self.last_successful_connection = _utc_now()
        return payload

    def search(
        self,
        query: str,
        language: str | None = None,
        max_results: int | None = None,
        from_date: str | None = None,
        to_date: str | None = None,
        sort_by: str = "publishedAt",
    ) -> dict[str, Any]:
        language = language or self.language
        limit = max(1, min(self.max_results, int(max_results or self.max_results)))
        params = {
            "q": query,
            "language": language,
            "pageSize": limit,
            "sortBy": sort_by,
        }
        if from_date:
            params["from"] = from_date
        if to_date:
            params["to"] = to_date
        cache_key = "|".join(
            f"{key}={params[key]}"
            for key in sorted(params)
        )
        cached = self.cache.get(cache_key)
        if cached is not None:
            result = dict(cached)
            result["cache_status"] = "hit"
            return result

        payload = self._request("everything", params)
        articles = deduplicate_articles(payload.get("articles") or [])
        result = {
            "query": query,
            "articles": articles,
            "count": len(articles),
            "retrieved_at": _utc_now(),
            "cache_status": "miss",
            "api_total_results": payload.get("totalResults"),
            "limitations": [
                "Article content may be truncated or unavailable.",
                "News API plan restrictions may apply.",
            ],
        }
        self.cache.set(cache_key, result)
        return result

    def latest(
        self,
        category: str | None = None,
        country: str | None = None,
        max_results: int | None = None,
    ) -> dict[str, Any]:
        limit = max(1, min(self.max_results, int(max_results or self.max_results)))
        params = {
            "pageSize": limit,
            "country": country or "us",
        }
        if category:
            params["category"] = category
        cache_key = "|".join(
            f"{key}={params[key]}"
            for key in sorted(params)
        )
        cached = self.cache.get(cache_key)
        if cached is not None:
            result = dict(cached)
            result["cache_status"] = "hit"
            return result
        payload = self._request("top-headlines", params)
        articles = deduplicate_articles(payload.get("articles") or [])
        result = {
            "articles": articles,
            "count": len(articles),
            "retrieved_at": _utc_now(),
            "cache_status": "miss",
            "limitations": [
                "Top-headlines availability depends on the News API plan.",
                "Article content may be truncated or unavailable.",
            ],
        }
        self.cache.set(cache_key, result)
        return result
