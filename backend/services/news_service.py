"""News provider retrieval, normalization, caching, and error handling."""

import calendar
import json
import re
from concurrent.futures import Future
from copy import deepcopy
from collections import OrderedDict
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from typing import Any, Callable
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from backend.errors import APIError


GDELT_DOC_API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
GDELT_MIN_REQUEST_INTERVAL_SECONDS = 6
GDELT_CACHE_TTL_SECONDS = 900
GDELT_CACHE_MAX_SIZE = 128
GDELT_DEFAULT_COOLDOWN_SECONDS = 30
GDELT_MAX_COOLDOWN_SECONDS = 900
GDELT_MAX_RETRIES = 2
GDELT_ATTRIBUTION = {
    "name": "GDELT Project",
    "url": "https://www.gdeltproject.org/",
}
GDELT_LANGUAGE_CODES = {
    "en": "english",
    "af": "afr",
    "sq": "sqi",
    "ar": "ara",
    "hy": "hye",
    "az": "axe",
    "bn": "ben",
    "bs": "bos",
    "bg": "bul",
    "ca": "cat",
    "zh": "zho",
    "hr": "hrv",
    "cs": "ces",
    "da": "dan",
    "nl": "nld",
    "et": "est",
    "fi": "fin",
    "fr": "fra",
    "gl": "glg",
    "ka": "kat",
    "de": "deu",
    "el": "ell",
    "gu": "guj",
    "he": "heb",
    "hi": "hin",
    "hu": "hun",
    "is": "isl",
    "id": "ind",
    "it": "ita",
    "ja": "jpn",
    "kn": "kan",
    "kk": "kaz",
    "ko": "kor",
    "lv": "lav",
    "lt": "lit",
    "mk": "mkd",
    "ms": "msa",
    "ml": "mal",
    "mr": "mar",
    "mn": "mon",
    "ne": "nep",
    "no": "nor",
    "fa": "fas",
    "pl": "pol",
    "pt": "por",
    "pa": "pan",
    "ro": "ron",
    "ru": "rus",
    "sr": "srp",
    "si": "sin",
    "sk": "slk",
    "sl": "slv",
    "so": "som",
    "es": "spa",
    "sw": "swa",
    "sv": "swe",
    "ta": "tam",
    "te": "tel",
    "th": "tha",
    "bo": "bod",
    "tr": "tur",
    "uk": "ukr",
    "ur": "urd",
    "vi": "vie",
}
GDELT_COUNTRY_CODES = {
    "AT": "AU",
    "AU": "AS",
    "BD": "BG",
    "BG": "BU",
    "BA": "BK",
    "BY": "BO",
    "CH": "SZ",
    "CN": "CH",
    "CL": "CI",
    "CI": "IV",
    "CZ": "EZ",
    "DE": "GM",
    "DK": "DA",
    "DZ": "AG",
    "ES": "SP",
    "GB": "UK",
    "IE": "EI",
    "IL": "IS",
    "JP": "JA",
    "KR": "KS",
    "KP": "KN",
    "MA": "MO",
    "MN": "MG",
    "NE": "NG",
    "NG": "NI",
    "NZ": "NZ",
    "PT": "PO",
    "RU": "RS",
    "SE": "SW",
    "SG": "SN",
    "SN": "SG",
    "TN": "TS",
    "TR": "TU",
    "UA": "UP",
    "ZA": "SF",
}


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


def _normalize_gdelt_timestamp(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.strptime(value.strip(), "%Y%m%dT%H%M%SZ")
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc).isoformat()


def _retry_after_seconds(value: Any) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return max(0.0, float(value.strip()))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(
            0.0,
            (retry_at - datetime.now(timezone.utc)).total_seconds(),
        )


def _valid_url(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return value.strip()


def _normalize_article(
    raw: dict[str, Any],
    provider: str = "newsapi",
) -> dict[str, Any] | None:
    url = _valid_url(raw.get("url"))
    if not url:
        return None
    if provider == "gdelt":
        domain = raw.get("domain")
        if not isinstance(domain, str) or not domain.strip():
            domain = urlparse(url).hostname or ""
        title = raw.get("title")
        description = raw.get("description")
        return {
            "title": title if isinstance(title, str) else "",
            "description": description if isinstance(description, str) else "",
            "author": "",
            "source_name": domain,
            "source_id": domain.lower(),
            "published_at": _normalize_gdelt_timestamp(raw.get("seendate")),
            "date_source": "GDELT seendate",
            "url": url,
            "image_url": _valid_url(raw.get("socialimage")),
            "content": "",
            "language": (
                raw.get("language")
                if isinstance(raw.get("language"), str)
                else ""
            ),
            "source_country": (
                raw.get("sourcecountry")
                if isinstance(raw.get("sourcecountry"), str)
                else ""
            ),
            "provider": "gdelt",
        }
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


def deduplicate_articles(
    articles: list[dict[str, Any]],
    provider: str = "newsapi",
) -> list[dict[str, Any]]:
    result = []
    seen_urls = set()
    seen_titles = set()
    for article in articles:
        if not isinstance(article, dict):
            continue
        normalized = _normalize_article(article, provider)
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
        self._lock = Lock()

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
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
        with self._lock:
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
        provider: str = "newsapi",
    ) -> None:
        provider = provider.strip().lower()
        if provider not in {"newsapi", "gdelt"}:
            raise ValueError("provider must be 'newsapi' or 'gdelt'.")
        self.provider = provider
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = max(1.0, float(timeout))
        self.max_results = max(1, min(100, int(max_results)))
        self.lookback_days = max(1, int(lookback_days))
        self.language = language or "en"
        self.enabled = enabled
        configured_retries = max(0, int(retries))
        self.retries = (
            min(GDELT_MAX_RETRIES, configured_retries)
            if provider == "gdelt"
            else configured_retries
        )
        self.cache = NewsCache(
            GDELT_CACHE_TTL_SECONDS if provider == "gdelt" else cache_ttl,
            min(GDELT_CACHE_MAX_SIZE, cache_max_size)
            if provider == "gdelt"
            else cache_max_size,
        )
        self.last_successful_connection: str | None = None
        self._inflight_lock = Lock()
        self._inflight: dict[str, Future[dict[str, Any]]] = {}
        self._gdelt_request_lock = Lock()
        self._gdelt_last_request_at: float | None = None
        self._gdelt_cooldown_until = 0.0
        self._session = session or requests.Session()
        if provider == "gdelt":
            self._session.mount(
                "https://",
                HTTPAdapter(max_retries=0),
            )
        elif session is None:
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

    def _cached_response(
        self,
        cache_key: str,
        load: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        cached = self.cache.get(cache_key)
        if cached is not None:
            result = deepcopy(cached)
            result["cache_status"] = "hit"
            return result

        with self._inflight_lock:
            cached = self.cache.get(cache_key)
            if cached is not None:
                result = deepcopy(cached)
                result["cache_status"] = "hit"
                return result
            future = self._inflight.get(cache_key)
            if future is None:
                future = Future()
                self._inflight[cache_key] = future
                is_owner = True
            else:
                is_owner = False

        if not is_owner:
            result = deepcopy(future.result())
            result["cache_status"] = "hit"
            return result

        try:
            result = load()
            self.cache.set(cache_key, deepcopy(result))
            future.set_result(deepcopy(result))
            return result
        except BaseException as error:
            future.set_exception(error)
            raise
        finally:
            with self._inflight_lock:
                if self._inflight.get(cache_key) is future:
                    self._inflight.pop(cache_key, None)

    def _wait_for_gdelt_request_slot(self) -> None:
        while True:
            with self._gdelt_request_lock:
                now = monotonic()
                cooldown_remaining = self._gdelt_cooldown_until - now
                if cooldown_remaining > 0:
                    retry_after = max(1, int(cooldown_remaining + 0.999))
                    raise APIError(
                        503,
                        "gdelt_cooldown",
                        "Live news is temporarily rate-limited. "
                        f"Retry in about {retry_after} seconds.",
                    )
                wait_seconds = (
                    self._gdelt_last_request_at
                    + GDELT_MIN_REQUEST_INTERVAL_SECONDS
                    - now
                    if self._gdelt_last_request_at is not None
                    else 0
                )
                if wait_seconds <= 0:
                    self._gdelt_last_request_at = now
                    return
            sleep(wait_seconds)

    def _start_gdelt_cooldown(self, response: requests.Response) -> float:
        retry_after = _retry_after_seconds(
            response.headers.get("Retry-After")
        )
        cooldown = (
            retry_after
            if retry_after is not None
            else GDELT_DEFAULT_COOLDOWN_SECONDS
        )
        cooldown = min(
            GDELT_MAX_COOLDOWN_SECONDS,
            max(GDELT_MIN_REQUEST_INTERVAL_SECONDS, cooldown),
        )
        with self._gdelt_request_lock:
            self._gdelt_cooldown_until = max(
                self._gdelt_cooldown_until,
                monotonic() + cooldown,
            )
            return self._gdelt_cooldown_until - monotonic()

    def status(self) -> dict[str, Any]:
        configured = self.provider == "gdelt" or bool(self.api_key)
        limitations = (
            [
                "GDELT DOC searches only the most recent three months.",
                "GDELT returns article metadata and publisher links, not full article text.",
                "GDELT topic filters are keyword searches, not editorial categories.",
                "Country filters use GDELT source-country codes.",
                "Search queries are sent to a third-party service.",
            ]
            if self.provider == "gdelt"
            else [
                "News API plan restrictions and delayed content may apply.",
                "Descriptions and excerpts may be truncated.",
                "Search queries are sent to a third-party service.",
            ]
        )
        return {
            "provider": self.provider,
            "provider_attribution": (
                GDELT_ATTRIBUTION if self.provider == "gdelt" else None
            ),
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
            "limitations": limitations,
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
        if self.provider == "gdelt":
            return self._request_gdelt(endpoint, params)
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
        try:
            response = self._session.get(
                f"{self.base_url}/{endpoint}",
                params=request_params,
                headers={"X-Api-Key": self.api_key},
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

    def _request_gdelt(
        self,
        endpoint: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        if not self.enabled:
            raise APIError(
                503,
                "gdelt_disabled",
                "News retrieval is disabled.",
            )

        if endpoint == "top-headlines":
            country = str(params.get("country") or "us").upper()
            country_code = GDELT_COUNTRY_CODES.get(country, country)
            query_parts = []
            category = params.get("category")
            if category and category != "general":
                query_parts.append(str(category))
            query_parts.append(f"sourcecountry:{country_code}")
            query = " ".join(query_parts)
            sort = "DateDesc"
        else:
            query = str(params.get("q") or "").strip()
            language = str(params.get("language") or self.language).lower()
            source_language = GDELT_LANGUAGE_CODES.get(language)
            if source_language is None:
                raise APIError(
                    400,
                    "gdelt_unsupported_language",
                    "GDELT does not support filtering this language.",
                )
            query = f"{query} sourcelang:{source_language}"
            sort = {
                "publishedAt": "DateDesc",
                "relevancy": "HybridRel",
                "popularity": "HybridRel",
            }.get(str(params.get("sortBy")), "DateDesc")

        gdelt_params: dict[str, Any] = {
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "maxrecords": min(250, max(1, int(params.get("pageSize", 20)))),
            "sort": sort,
        }
        from_date = params.get("from")
        to_date = params.get("to")
        if from_date or to_date:
            today = datetime.now(timezone.utc).date()
            month = today.month - 3
            year = today.year + (month - 1) // 12
            month = (month - 1) % 12 + 1
            cutoff = today.replace(
                year=year,
                month=month,
                day=min(today.day, calendar.monthrange(year, month)[1]),
            )
            parsed_dates: dict[str, date] = {}
            for field, value in (("from", from_date), ("to", to_date)):
                if value:
                    try:
                        parsed_dates[field] = date.fromisoformat(str(value))
                    except ValueError as error:
                        raise APIError(
                            400,
                            "gdelt_invalid_date",
                            f"{field} must be a valid YYYY-MM-DD date.",
                        ) from error
                    if parsed_dates[field] < cutoff:
                        raise APIError(
                            400,
                            "gdelt_date_range_not_supported",
                            "GDELT searches only within the most recent three months.",
                        )
            if (
                "from" in parsed_dates
                and "to" in parsed_dates
                and parsed_dates["from"] > parsed_dates["to"]
            ):
                raise APIError(
                    400,
                    "gdelt_invalid_date_range",
                    "from must be on or before to.",
                )
            if from_date:
                gdelt_params["startdatetime"] = (
                    parsed_dates["from"].strftime("%Y%m%d") + "000000"
                )
            if to_date:
                gdelt_params["enddatetime"] = (
                    parsed_dates["to"].strftime("%Y%m%d") + "235959"
                )

        response = None
        for attempt in range(self.retries + 1):
            self._wait_for_gdelt_request_slot()
            try:
                response = self._session.get(
                    GDELT_DOC_API_URL,
                    params=gdelt_params,
                    timeout=self.timeout,
                    allow_redirects=False,
                )
            except requests.Timeout as error:
                if attempt < self.retries:
                    sleep(min(0.5 * (2**attempt), 2))
                    continue
                raise APIError(
                    503,
                    "gdelt_timeout",
                    "GDELT did not respond before the timeout.",
                ) from error
            except requests.ConnectionError as error:
                if attempt < self.retries:
                    sleep(min(0.5 * (2**attempt), 2))
                    continue
                raise APIError(
                    503,
                    "gdelt_connection_error",
                    "GDELT could not be reached.",
                ) from error
            except requests.RequestException as error:
                if attempt < self.retries:
                    sleep(min(0.5 * (2**attempt), 2))
                    continue
                raise APIError(
                    503,
                    "gdelt_upstream_error",
                    "GDELT could not complete the request.",
                ) from error

            if response.status_code == 429:
                cooldown = self._start_gdelt_cooldown(response)
                retry_after = max(1, int(cooldown + 0.999))
                raise APIError(
                    503,
                    "gdelt_rate_limited",
                    "Live news is temporarily rate-limited. "
                    f"Retry in about {retry_after} seconds.",
                )
            if response.status_code >= 500:
                if attempt < self.retries:
                    sleep(min(0.5 * (2**attempt), 2))
                    continue
                raise APIError(
                    503,
                    "gdelt_service_unavailable",
                    "GDELT is temporarily unavailable.",
                )
            if response.status_code != 200:
                raise APIError(
                    502,
                    "gdelt_upstream_error",
                    "GDELT rejected the request.",
                )
            break

        if response is None:
            raise APIError(
                503,
                "gdelt_upstream_error",
                "GDELT could not complete the request.",
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise APIError(
                502,
                "gdelt_invalid_response",
                "GDELT returned invalid JSON.",
            ) from error
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("articles"), list)
        ):
            raise APIError(
                502,
                "gdelt_invalid_response",
                "GDELT returned an invalid article response.",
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
        cache_key = json.dumps(
            {"provider": self.provider, "params": params},
            sort_keys=True,
            separators=(",", ":"),
        )

        def load() -> dict[str, Any]:
            payload = self._request("everything", params)
            articles = deduplicate_articles(
                payload.get("articles") or [],
                self.provider,
            )
            return {
                "provider": self.provider,
                "provider_attribution": (
                    GDELT_ATTRIBUTION if self.provider == "gdelt" else None
                ),
                "query": query,
                "articles": articles,
                "count": len(articles),
                "retrieved_at": _utc_now(),
                "cache_status": "miss",
                "api_total_results": payload.get(
                    "totalArticles"
                    if self.provider == "gdelt"
                    else "totalResults"
                ),
                "limitations": (
                    [
                        "GDELT results contain article metadata, not full article text.",
                        "Related coverage is not definitive proof of a claim.",
                    ]
                    if self.provider == "gdelt"
                    else [
                        "Article content may be truncated or unavailable.",
                        "News API plan restrictions may apply.",
                    ]
                ),
            }

        return self._cached_response(cache_key, load)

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
        cache_key = json.dumps(
            {"provider": self.provider, "params": params},
            sort_keys=True,
            separators=(",", ":"),
        )

        def load() -> dict[str, Any]:
            payload = self._request("top-headlines", params)
            articles = deduplicate_articles(
                payload.get("articles") or [],
                self.provider,
            )
            return {
                "provider": self.provider,
                "provider_attribution": (
                    GDELT_ATTRIBUTION if self.provider == "gdelt" else None
                ),
                "articles": articles,
                "count": len(articles),
                "retrieved_at": _utc_now(),
                "cache_status": "miss",
                "limitations": (
                    [
                        "GDELT topic filters are keyword searches, not editorial categories.",
                        "GDELT source-country filters use GDELT codes.",
                        "Results contain article metadata, not full article text.",
                    ]
                    if self.provider == "gdelt"
                    else [
                        "Top-headlines availability depends on the News API plan.",
                        "Article content may be truncated or unavailable.",
                    ]
                ),
            }

        return self._cached_response(cache_key, load)
