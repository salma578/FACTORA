import unittest
from datetime import datetime, timezone

from backend.app import create_app
from backend.database.connection import DatabaseManager
from backend.database.ensure import ensure_database
from backend.services.history_service import HistoryService


def _verification_result(verification_id="test-verification-id"):
    return {
        "verification_id": verification_id,
        "ai_prediction": "potentially_real",
        "ai_confidence": 0.8,
        "fake_news_probability": 0.2,
        "real_news_probability": 0.8,
        "actual_model": "logistic_regression",
        "requested_model": "logistic_regression",
        "fallback": False,
        "fallback_reason": None,
        "evidence_status": "related_coverage_only",
        "generated_search_queries": ["city council transport"],
        "number_of_distinct_sources": 1,
        "retrieved_articles": [
            {
                "title": "Council approves transport plan",
                "source_name": "Example News",
                "source_id": "example",
                "url": "https://example.com/article",
                "published_at": "2026-12-15T10:00:00+00:00",
                "description": "Officials approved the plan.",
                "relevance_score": 0.7,
                "evidence_classification": "related_coverage_only",
            }
        ],
        "processing_duration_ms": 12.5,
        "verification_timestamp": datetime.now(timezone.utc).isoformat(),
        "system_limitations": ["Heuristic evidence assessment."],
    }


class MongoDatabaseIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager = DatabaseManager(
            uri="mongodb://127.0.0.1:27017/",
            database_name="factora_test_db",
            connect_timeout_ms=2000,
            server_selection_timeout_ms=2000,
            enabled=True,
        )
        if not cls.manager.ping():
            raise unittest.SkipTest("Local MongoDB server is not available.")
        cls.manager.get_client().drop_database("factora_test_db")
        ensure_database(cls.manager.get_database())

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "manager"):
            cls.manager.get_client().drop_database("factora_test_db")
            cls.manager.close()

    def setUp(self):
        self.history = HistoryService(
            self.manager,
            store_article_content=False,
        )
        self.manager.get_database()["verifications"].delete_many({})
        self.manager.get_database()["feedback"].delete_many({})

    def test_connection_collections_and_indexes(self):
        status = self.manager.status()
        self.assertTrue(status["connected"])
        database = self.manager.get_database()
        self.assertIn("verifications", database.list_collection_names())
        self.assertIn("feedback", database.list_collection_names())
        index_names = {
            index["name"]
            for index in database["verifications"].list_indexes()
        }
        self.assertIn("verification_id_unique", index_names)
        self.assertIn("created_at_desc", index_names)
        self.assertIn("headline_article_text", index_names)

    def test_save_get_duplicate_bookmark_delete_and_privacy(self):
        saved = self.history.save(
            headline="Council approved transport plan",
            article="Officials said the plan was reviewed.",
            result=_verification_result(),
            explanation={
                "explanation_method": "direct",
                "explanation_target_class": "potentially_real",
                "important_features": [{"feature": "approved"}],
                "explanation_summary": "Test explanation.",
                "limitations": [],
            },
            allow_duplicate=False,
        )
        self.assertTrue(saved["history_saved"])
        record = self.history.get("test-verification-id")
        self.assertIsNotNone(record)
        self.assertEqual(record["article_preview"], "")
        self.assertEqual(record["prediction"]["actual_model"], "logistic_regression")
        self.assertEqual(record["explanation"]["method"], "direct")

        duplicate = self.history.save(
            headline="Council approved transport plan",
            article="Officials said the plan was reviewed.",
            result=_verification_result("retry-id"),
            explanation=None,
            allow_duplicate=False,
        )
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(
            duplicate["record"]["verification_id"],
            "test-verification-id",
        )

        updated = self.history.bookmark("test-verification-id", True)
        self.assertTrue(updated["is_bookmarked"])
        self.assertTrue(self.history.delete("test-verification-id"))
        self.assertIsNone(self.history.get("test-verification-id"))

    def test_history_pagination_search_statistics_and_feedback(self):
        for index in range(3):
            self.history.save(
                headline=f"Council approved plan {index}",
                article="Officials reviewed the proposal.",
                result=_verification_result(f"history-{index}"),
                explanation=None,
                allow_duplicate=True,
            )
        records, total = self.history.list(
            page=1,
            page_size=2,
            query="Council",
            prediction="",
            model="",
            date_from=None,
            date_to=None,
            bookmarked=None,
            sort="newest",
        )
        self.assertEqual(total, 3)
        self.assertEqual(len(records), 2)
        statistics = self.history.statistics()
        self.assertEqual(statistics["total_verifications"], 3)
        self.assertEqual(statistics["potentially_real_predictions"], 3)
        self.assertEqual(statistics["verifications_by_model"]["logistic_regression"], 3)

        self.assertTrue(
            self.history.feedback(
                "feedback-1",
                "history-0",
                "helpful",
                "Useful result.",
            )
        )
        self.assertEqual(
            self.history.feedback_summary()["helpful"],
            1,
        )

    def test_statistics_returns_empty_account_totals(self):
        statistics = self.history.statistics(user_id="new-account")

        self.assertEqual(statistics["total_verifications"], 0)
        self.assertEqual(statistics["potentially_fake_predictions"], 0)
        self.assertEqual(statistics["potentially_real_predictions"], 0)
        self.assertIsNone(statistics["average_model_confidence"])
        self.assertEqual(statistics["bookmarked_records"], 0)
        self.assertEqual(statistics["verifications_by_date"], {})

    def test_database_routes_and_history_api_with_real_database(self):
        app = create_app({"TESTING": True})
        app.extensions["factora_database_manager"] = self.manager
        app.extensions["factora_history_service"] = self.history
        client = app.test_client()
        status = client.get("/api/database/status")
        self.assertEqual(status.status_code, 200)
        self.assertTrue(status.json["connected"])

        saved = self.history.save(
            headline="Council approved transport plan",
            article="Officials reviewed the proposal.",
            result=_verification_result("route-record"),
            explanation=None,
            allow_duplicate=True,
        )
        self.assertTrue(saved["history_saved"])
        history = client.get("/api/history?page=1&page_size=10")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json["total_records"], 1)
        detail = client.get("/api/history/route-record")
        self.assertEqual(detail.status_code, 200)
        bookmark = client.patch(
            "/api/history/route-record/bookmark",
            json={"is_bookmarked": True},
        )
        self.assertEqual(bookmark.status_code, 200)
        self.assertTrue(bookmark.json["is_bookmarked"])
        feedback = client.post(
            "/api/feedback",
            json={
                "verification_id": "route-record",
                "category": "helpful",
                "comment": "Useful.",
            },
        )
        self.assertEqual(feedback.status_code, 200)
        statistics = client.get("/api/history/statistics")
        self.assertEqual(statistics.status_code, 200)
        self.assertEqual(statistics.json["total_verifications"], 1)

    def test_verify_endpoint_saves_actual_record(self):
        app = create_app({"TESTING": True})
        app.extensions["factora_database_manager"] = self.manager
        app.extensions["factora_history_service"] = self.history
        client = app.test_client()
        response = client.post(
            "/api/verify",
            json={
                "headline": "City council approves public transport plan",
                "model": "logistic_regression",
                "save_history": True,
                "allow_duplicate": True,
                "max_results": 5,
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertTrue(result["history_saved"])
        self.assertIsNotNone(
            self.history.get(result["verification_id"])
        )


if __name__ == "__main__":
    unittest.main()
