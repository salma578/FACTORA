import json
import os
import unittest
from pathlib import Path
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
        bool(dotenv_values(Path(__file__).resolve().parents[1] / ".env").get("NEWS_API_KEY")),
        "Requires a real NEWS_API_KEY in the local .env file.",
    )
    def test_live_news_api_integration(self):
        key = dotenv_values(
            Path(__file__).resolve().parents[1] / ".env"
        ).get("NEWS_API_KEY", "")
        service = NewsService(api_key=key)
        result = service.search(
            "City Council transport plan",
            max_results=5,
        )
        self.assertGreater(result["count"], 0)
        self.assertTrue(result["articles"][0]["url"])


if __name__ == "__main__":
    unittest.main()
