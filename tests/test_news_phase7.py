import json
import os
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import requests
from dotenv import dotenv_values

from backend.app import create_app
from backend.errors import APIError
from backend.services.article_similarity import calculate_similarity, rank_articles
from backend.services.evidence_service import assess_article, summarize_evidence
from backend.services.news_service import NewsService, deduplicate_articles
from backend.services.query_builder import build_search_queries, extract_keywords
from backend.services.verification_service import verify_news


def _response(status_code=200, payload=None):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload or {"status": "ok", "articles": []}
    return response


class NewsPhase7Tests(unittest.TestCase):
    def test_configuration_and_missing_key(self):
        service = NewsService(api_key="", enabled=True)
        status = service.status()
        self.assertFalse(status["configured"])
        self.assertFalse(status["service_available"])
        self.assertNotIn("api_key", json.dumps(status))
        with self.assertRaises(APIError) as context:
            service.search("city council")
        self.assertEqual(context.exception.code, "news_api_not_configured")

    def test_successful_retrieval_normalization_and_cache(self):
        session = Mock()
        session.get.return_value = _response(
            payload={
                "status": "ok",
                "totalResults": 2,
                "articles": [
                    {
                        "title": "Council approves transport plan",
                        "description": "Officials approved the plan.",
                        "author": "Reporter",
                        "source": {"id": "source-1", "name": "Example News"},
                        "publishedAt": "2026-12-15T10:00:00Z",
                        "url": "https://example.com/article",
                        "urlToImage": "https://example.com/image.jpg",
                        "content": "A truncated excerpt.",
                    },
                    {
                        "title": "Council approves transport plan",
                        "description": "Duplicate report.",
                        "source": {"name": "Other"},
                        "publishedAt": "2026-12-15T11:00:00Z",
                        "url": "https://example.com/duplicate",
                    },
                ],
            }
        )
        service = NewsService(
            api_key="test-key",
            session=session,
            cache_ttl=900,
        )
        first = service.search("city council transport")
        second = service.search("city council transport")
        self.assertEqual(first["count"], 1)
        self.assertEqual(first["cache_status"], "miss")
        self.assertEqual(second["cache_status"], "hit")
        self.assertEqual(session.get.call_count, 1)
        self.assertEqual(
            first["articles"][0]["published_at"],
            "2026-12-15T10:00:00+00:00",
        )
        request = session.get.call_args
        self.assertNotIn("apiKey", request.kwargs["params"])
        self.assertEqual(request.kwargs["headers"]["X-Api-Key"], "test-key")

    def test_gdelt_search_normalization_attribution_and_cache(self):
        session = Mock()
        session.get.return_value = _response(
            payload={
                "totalArticles": 3,
                "articles": [
                    {
                        "title": "Council approves transport plan",
                        "domain": "example.org",
                        "seendate": "20260609T123000Z",
                        "url": "https://example.org/article",
                        "socialimage": "https://example.org/image.jpg",
                        "language": "English",
                        "sourcecountry": "US",
                    },
                ],
            }
        )
        service = NewsService(provider="gdelt", session=session)
        from_date = (
            datetime.now(timezone.utc) - timedelta(days=7)
        ).date().isoformat()

        first = service.search(
            "council transport plan",
            max_results=5,
            from_date=from_date,
        )
        second = service.search(
            "council transport plan",
            max_results=5,
            from_date=from_date,
        )

        self.assertEqual(first["provider"], "gdelt")
        self.assertEqual(first["provider_attribution"]["name"], "GDELT Project")
        self.assertEqual(first["api_total_results"], 3)
        self.assertEqual(first["articles"][0]["source_name"], "example.org")
        self.assertEqual(
            first["articles"][0]["published_at"],
            "2026-06-09T12:30:00+00:00",
        )
        self.assertEqual(first["articles"][0]["date_source"], "GDELT seendate")
        self.assertEqual(first["articles"][0]["description"], "")
        self.assertEqual(first["articles"][0]["content"], "")
        self.assertEqual(second["cache_status"], "hit")
        self.assertEqual(session.get.call_count, 1)
        request = session.get.call_args
        self.assertEqual(request.args[0], "https://api.gdeltproject.org/api/v2/doc/doc")
        self.assertIn("sourcelang:english", request.kwargs["params"]["query"])
        self.assertEqual(request.kwargs["params"]["mode"], "ArtList")
        self.assertEqual(request.kwargs["params"]["format"], "json")

    def test_gdelt_latest_maps_topic_country_and_sort(self):
        session = Mock()
        session.get.return_value = _response(
            payload={
                "totalArticles": 0,
                "articles": [],
            }
        )
        service = NewsService(provider="gdelt", session=session)

        result = service.latest(
            category="technology",
            country="gb",
            max_results=3,
        )

        params = session.get.call_args.kwargs["params"]
        self.assertEqual(result["provider"], "gdelt")
        self.assertEqual(
            params["query"],
            "technology sourcecountry:UK",
        )
        self.assertEqual(params["sort"], "DateDesc")
        self.assertEqual(params["maxrecords"], 3)

    def test_gdelt_timeout_rate_limit_and_invalid_response(self):
        timeout = NewsService(
            provider="gdelt",
            session=Mock(),
            retries=0,
        )
        timeout._session.get.side_effect = requests.Timeout()
        with self.assertRaises(APIError) as context:
            timeout.search("query")
        self.assertEqual(context.exception.code, "gdelt_timeout")

        rate_limited = NewsService(provider="gdelt", session=Mock())
        rate_limited._session.get.return_value = _response(429)
        with self.assertRaises(APIError) as context:
            rate_limited.search("query")
        self.assertEqual(context.exception.code, "gdelt_rate_limited")

        invalid = NewsService(provider="gdelt", session=Mock())
        invalid._session.get.return_value = _response(
            payload={"unexpected": "shape"}
        )
        with self.assertRaises(APIError) as context:
            invalid.search("query")
        self.assertEqual(context.exception.code, "gdelt_invalid_response")

    def test_gdelt_retries_are_spaced_and_cache_is_bounded(self):
        over_limit = NewsService(
            provider="gdelt",
            session=Mock(),
            retries=100,
        )
        self.assertEqual(over_limit.retries, 2)

        now = [100.0]
        request_times = []
        session = Mock()
        responses = [
            _response(503),
            _response(payload={"articles": []}),
        ]

        def get(*_args, **_kwargs):
            request_times.append(now[0])
            return responses.pop(0)

        def advance(seconds):
            now[0] += seconds

        session.get.side_effect = get
        with (
            patch(
                "backend.services.news_service.monotonic",
                side_effect=lambda: now[0],
            ),
            patch(
                "backend.services.news_service.sleep",
                side_effect=advance,
            ),
        ):
            service = NewsService(
                provider="gdelt",
                session=session,
                retries=1,
                cache_ttl=1,
                cache_max_size=500,
            )
            result = service.search("rate-limited retry")

        self.assertEqual(len(request_times), 2)
        self.assertGreaterEqual(request_times[1] - request_times[0], 6)
        self.assertEqual(service.cache.ttl_seconds, 900)
        self.assertEqual(service.cache.max_size, 128)
        self.assertEqual(result["count"], 0)

    def test_gdelt_respects_retry_after_and_bounds_cooldown(self):
        now = [100.0]
        session = Mock()
        limited = _response(429)
        limited.headers = {"Retry-After": "8"}
        session.get.return_value = limited

        with patch(
            "backend.services.news_service.monotonic",
            side_effect=lambda: now[0],
        ):
            service = NewsService(provider="gdelt", session=session)
            with self.assertRaises(APIError) as context:
                service.search("cooldown query")
            self.assertEqual(context.exception.code, "gdelt_rate_limited")
            self.assertEqual(service._gdelt_cooldown_until - now[0], 8)

            with self.assertRaises(APIError) as context:
                service.search("another query")
            self.assertEqual(context.exception.code, "gdelt_cooldown")
            self.assertEqual(session.get.call_count, 1)

            now[0] += 8
            session.get.return_value = _response(
                payload={"articles": []}
            )
            service.search("after cooldown")
            self.assertEqual(session.get.call_count, 2)

            too_long = _response(429)
            too_long.headers = {"Retry-After": "99999"}
            cooldown_service = NewsService(provider="gdelt", session=Mock())
            cooldown_service._start_gdelt_cooldown(too_long)
            self.assertEqual(
                cooldown_service._gdelt_cooldown_until - now[0],
                900,
            )

    def test_concurrent_identical_gdelt_searches_share_one_request(self):
        request_started = Event()
        release_request = Event()
        waiter_started = Event()

        class ObservedFuture(Future):
            def result(self, timeout=None):
                waiter_started.set()
                return super().result(timeout)

        session = Mock()

        def get(*_args, **_kwargs):
            request_started.set()
            if not release_request.wait(timeout=3):
                raise TimeoutError("Test did not release the mock request.")
            return _response(payload={"articles": []})

        session.get.side_effect = get
        with patch("backend.services.news_service.Future", ObservedFuture):
            service = NewsService(provider="gdelt", session=session)
            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(service.search, "identical query")
                self.assertTrue(request_started.wait(timeout=1))
                second = executor.submit(service.search, "identical query")
                self.assertTrue(waiter_started.wait(timeout=1))
                release_request.set()
                first_result = first.result(timeout=3)
                second_result = second.result(timeout=3)

        self.assertEqual(session.get.call_count, 1)
        self.assertEqual(first_result["cache_status"], "miss")
        self.assertEqual(second_result["cache_status"], "hit")

    def test_gdelt_rejects_dates_outside_supported_window(self):
        service = NewsService(provider="gdelt", session=Mock())
        old_date = (datetime.now(timezone.utc) - timedelta(days=120)).date()

        with self.assertRaises(APIError) as context:
            service.search("query", from_date=old_date.isoformat())

        self.assertEqual(
            context.exception.code,
            "gdelt_date_range_not_supported",
        )
        service._session.get.assert_not_called()

    def test_invalid_key_quota_timeout_and_invalid_response(self):
        invalid = NewsService(api_key="test", session=Mock())
        invalid._session.get.return_value = _response(401)
        with self.assertRaises(APIError) as context:
            invalid.search("query")
        self.assertEqual(context.exception.code, "news_api_authentication_failed")

        quota = NewsService(api_key="test", session=Mock())
        quota._session.get.return_value = _response(429)
        with self.assertRaises(APIError) as context:
            quota.search("query")
        self.assertEqual(context.exception.code, "news_api_rate_limited")

        timeout = NewsService(api_key="test", session=Mock())
        timeout._session.get.side_effect = requests.Timeout()
        with self.assertRaises(APIError) as context:
            timeout.search("query")
        self.assertEqual(context.exception.code, "news_api_timeout")

        invalid_response = NewsService(api_key="test", session=Mock())
        invalid_response._session.get.return_value = _response(
            payload={"status": "error"}
        )
        with self.assertRaises(APIError) as context:
            invalid_response.search("query")
        self.assertEqual(context.exception.code, "news_api_invalid_response")

    def test_duplicate_and_missing_field_handling(self):
        articles = deduplicate_articles(
            [
                {
                    "title": "Council Approves Plan",
                    "url": "https://example.com/one",
                    "source": None,
                },
                {
                    "title": "Council Approves Plan",
                    "url": "https://example.com/two",
                },
                {
                    "title": "Missing URL",
                    "url": "not-a-url",
                },
            ]
        )
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["source_name"], "")
        self.assertIsNone(articles[0]["published_at"])

    def test_query_generation_preserves_names_dates_and_numbers(self):
        queries = build_search_queries(
            "Council 2026 approves transport plan",
            "The City Council approved a 12 billion plan on 2026-12-15.",
            max_queries=3,
        )
        self.assertGreaterEqual(len(queries), 1)
        self.assertTrue(any("2026" in query for query in queries))
        keywords = extract_keywords(
            "City Council approves transport plan",
            "Council approved the plan.",
        )
        self.assertTrue(keywords)

    def test_similarity_ranking_and_evidence_assessment(self):
        claim = "City Council approved a transport plan"
        articles = [
            {
                "title": "Council approved transport plan",
                "description": "City Council approved the plan.",
                "url": "https://example.com/support",
                "source_name": "A",
            },
            {
                "title": "Unrelated weather report",
                "description": "Rain forecast for tomorrow.",
                "url": "https://example.com/unrelated",
                "source_name": "B",
            },
        ]
        ranked = rank_articles(claim, "", articles)
        self.assertGreater(
            ranked[0]["relevance_score"],
            ranked[1]["relevance_score"],
        )
        similarity = calculate_similarity(claim, ranked[0])
        self.assertGreaterEqual(similarity["relevance_score"], 0)
        assessed = assess_article(
            claim,
            ranked[0],
            ranked[0]["relevance_score"],
        )
        self.assertIn(
            assessed["evidence_classification"],
            {
                "potentially_supporting_evidence",
                "related_coverage_only",
                "insufficient_information",
            },
        )
        conflict = assess_article(
            "Council approved the plan",
            {
                "title": "Council rejected the plan",
                "description": "The council rejected the proposal.",
                "url": "https://example.com/conflict",
            },
            0.8,
        )
        self.assertEqual(
            conflict["evidence_classification"],
            "potentially_conflicting_evidence",
        )
        summary = summarize_evidence([assessed, conflict])
        self.assertIn(
            summary["status"],
            {
                "potentially_supported",
                "potentially_contradicted",
                "conflicting_evidence",
                "related_coverage_only",
                "insufficient_evidence",
            },
        )

    def test_verification_unavailable_keeps_ai_prediction(self):
        class FakeNewsService:
            lookback_days = 30

            def search(self, **_kwargs):
                raise APIError(
                    503,
                    "news_api_not_configured",
                    "News API is not configured.",
                )

            def status(self):
                return {"configured": False, "enabled": True}

        fake_ai = {
            "prediction": "potentially_real",
            "actual_model": "logistic_regression",
            "confidence": 0.8,
            "fake_news_probability": 0.2,
            "real_news_probability": 0.8,
            "fallback": False,
            "fallback_reason": None,
        }
        with patch(
            "backend.services.verification_service.predict_one",
            return_value=fake_ai,
        ):
            result = verify_news(
                headline="Council approves transport plan",
                article="",
                model="auto",
                language="en",
                max_results=10,
                news_service=FakeNewsService(),
                ml_dir=Path("models"),
                dl_dir=Path("models/distilbert"),
            )
        self.assertEqual(result["evidence_status"], "verification_unavailable")
        self.assertEqual(result["actual_model"], "logistic_regression")
        self.assertEqual(result["ai_prediction"], "potentially_real")

    def test_gdelt_rate_limit_does_not_interrupt_ai_or_invent_evidence(self):
        class RateLimitedNewsService:
            lookback_days = 30
            provider = "gdelt"

            def search(self, **_kwargs):
                raise APIError(
                    503,
                    "gdelt_rate_limited",
                    "Live news is temporarily rate-limited. Retry later.",
                )

            def status(self):
                return {
                    "provider": "gdelt",
                    "configured": True,
                    "enabled": True,
                }

        fake_ai = {
            "prediction": "potentially_real",
            "actual_model": "logistic_regression",
            "confidence": 0.8,
            "fake_news_probability": 0.2,
            "real_news_probability": 0.8,
            "fallback": False,
            "fallback_reason": None,
        }
        with patch(
            "backend.services.verification_service.predict_one",
            return_value=fake_ai,
        ):
            result = verify_news(
                headline="Council approves transport plan",
                article="",
                model="auto",
                language="en",
                max_results=10,
                news_service=RateLimitedNewsService(),
                ml_dir=Path("models"),
                dl_dir=Path("models/distilbert"),
            )

        self.assertEqual(result["ai_prediction"], "potentially_real")
        self.assertEqual(result["evidence_status"], "verification_unavailable")
        self.assertEqual(result["retrieved_articles"], [])
        self.assertEqual(
            result["news_api_availability"]["availability_status"],
            "temporarily_unavailable",
        )
        self.assertIn(
            "live supporting news is temporarily unavailable",
            result["verification_summary"].lower(),
        )

    def test_related_coverage_is_never_reported_as_proof(self):
        class FakeNewsService:
            lookback_days = 30
            provider = "gdelt"

            def search(self, **_kwargs):
                return {
                    "articles": [
                        {
                            "title": "City council approved transport plan",
                            "description": "The council approved the plan.",
                            "source_name": "Example News",
                            "url": "https://example.com/council-plan",
                        },
                    ],
                }

            def status(self):
                return {
                    "provider": "gdelt",
                    "configured": True,
                    "enabled": True,
                }

        fake_ai = {
            "prediction": "potentially_real",
            "actual_model": "logistic_regression",
            "confidence": 0.8,
            "fake_news_probability": 0.2,
            "real_news_probability": 0.8,
            "fallback": False,
            "fallback_reason": None,
        }
        with patch(
            "backend.services.verification_service.predict_one",
            return_value=fake_ai,
        ):
            result = verify_news(
                headline="City council approved transport plan",
                article="",
                model="auto",
                language="en",
                max_results=10,
                news_service=FakeNewsService(),
                ml_dir=Path("models"),
                dl_dir=Path("models/distilbert"),
            )

        self.assertIn(
            "Related article coverage is context, not proof",
            result["verification_summary"],
        )
        self.assertTrue(
            any(
                "GDELT Project: https://www.gdeltproject.org/" in limitation
                for limitation in result["system_limitations"]
            )
        )

    def test_phase7_routes_with_missing_key(self):
        app = create_app({"TESTING": True})
        app.extensions["factora_news_service"] = NewsService(
            api_key="",
            enabled=True,
        )
        client = app.test_client()
        status = client.get("/api/news/status")
        search = client.post(
            "/api/news/search",
            json={"query": "city council transport"},
        )
        verify_response = client.post(
            "/api/verify",
            json={
                "headline": "City council approves transport plan",
                "model": "logistic_regression",
            },
        )
        latest = client.get("/api/news/latest")
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json["configured"])
        self.assertEqual(search.status_code, 503)
        self.assertEqual(search.json["error"]["code"], "news_api_not_configured")
        self.assertEqual(verify_response.status_code, 200)
        self.assertEqual(
            verify_response.json["evidence_status"],
            "verification_unavailable",
        )
        self.assertEqual(latest.status_code, 503)

    @unittest.skipUnless(
        os.getenv("FACTORA_ENABLE_LIVE_NEWS_TESTS", "").lower() == "true"
        and bool(
            dotenv_values(
                Path(__file__).resolve().parents[1] / ".env"
            ).get("NEWS_API_KEY")
        ),
        "Set FACTORA_ENABLE_LIVE_NEWS_TESTS=true to opt into the credentialed live test.",
    )
    def test_live_news_api_integration(self):
        key = dotenv_values(
            Path(__file__).resolve().parents[1] / ".env"
        ).get("NEWS_API_KEY") or ""
        service = NewsService(api_key=key)
        result = service.search(
            "City Council transport plan",
            max_results=5,
        )
        self.assertGreater(result["count"], 0)
        self.assertTrue(result["articles"][0]["url"])


if __name__ == "__main__":
    unittest.main()
