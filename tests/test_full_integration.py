import tempfile
import unittest
from unittest.mock import patch

from backend.app import create_app
from backend.database.connection import DatabaseManager
from backend.database.ensure import ensure_database
from backend.services.history_service import HistoryService


class Phase11IntegrationTests(unittest.TestCase):
    def test_unified_verify_contract_preserves_fields(self):
        app = create_app({"TESTING": True})
        client = app.test_client()
        response = client.post(
            "/api/verify",
            json={
                "headline": "City council approves public transport plan",
                "article": "Officials said the plan was reviewed.",
                "model": "logistic_regression",
                "retrieve_news": False,
                "generate_explanation": True,
                "save_history": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertTrue(result["success"])
        self.assertIn("request_id", result)
        self.assertIn("prediction", result)
        self.assertEqual(
            result["prediction"]["actual_model"],
            "logistic_regression",
        )
        self.assertIn("news_verification", result)
        self.assertIn("explanation", result)
        self.assertIn("history", result)
        self.assertFalse(result["history"]["saved"])
        self.assertEqual(
            result["news_verification"]["status"],
            "retrieval_disabled",
        )

    def test_privacy_preference_disables_history(self):
        app = create_app({"TESTING": True})
        client = app.test_client()
        response = client.post(
            "/api/verify",
            json={
                "headline": "Council approves transport plan",
                "model": "logistic_regression",
                "retrieve_news": False,
                "generate_explanation": False,
                "save_history": False,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json["history"]["saved"])
        self.assertIn(
            "disabled",
            (response.json["history"]["warning"] or "").lower(),
        )

    def test_model_fallback_is_disclosed(self):
        app = create_app({"TESTING": True})
        client = app.test_client()
        with patch(
            "backend.services.prediction_service._predict_distilbert",
            return_value=(
                {
                    "prediction": "potentially_real",
                    "label": 1,
                    "probabilities": {
                        "potentially_fake": 0.2,
                        "potentially_real": 0.8,
                    },
                    "confidence": 0.8,
                    "model": "linear_svm_calibrated",
                    "model_display_name": "Calibrated Linear SVM",
                    "input_type": "headline_only",
                    "limitations": [],
                },
                True,
                "DistilBERT unavailable",
            ),
        ):
            response = client.post(
                "/api/verify",
                json={
                    "headline": "Council approves transport plan",
                    "model": "distilbert",
                    "retrieve_news": False,
                    "generate_explanation": False,
                    "save_history": False,
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["prediction"]["fallback_used"])
        self.assertEqual(
            response.json["prediction"]["actual_model"],
            "linear_svm_calibrated",
        )

    def test_health_reports_actual_service_sections(self):
        app = create_app()
        client = app.test_client()
        response = client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("services", response.json)
        self.assertIn("classical_ml", response.json["services"])
        self.assertIn("distilbert", response.json["services"])
        self.assertIn("mongodb", response.json["services"])
        self.assertIn("news_api", response.json["services"])
        self.assertIn("explainable_ai", response.json["services"])

    def test_actual_database_manager_integration(self):
        manager = DatabaseManager(
            "mongodb://127.0.0.1:27017/",
            "factora_test_db",
            2000,
            2000,
            True,
        )
        if not manager.ping():
            self.skipTest("Local MongoDB server is unavailable.")
        manager.get_client().drop_database("factora_test_db")
        ensure_database(manager.get_database())
        history = HistoryService(manager, store_article_content=False)
        result = {
            "verification_id": "phase11-test",
            "ai_prediction": "potentially_real",
            "ai_confidence": 0.75,
            "fake_news_probability": 0.25,
            "real_news_probability": 0.75,
            "actual_model": "logistic_regression",
            "requested_model": "logistic_regression",
            "fallback": False,
            "evidence_status": "insufficient_evidence",
            "retrieved_articles": [],
            "number_of_distinct_sources": 0,
            "system_limitations": [],
            "processing_duration_ms": 10,
            "verification_timestamp": "2026-12-15T00:00:00+00:00",
        }
        saved = history.save(
            "Council approves plan",
            "Officials reviewed it.",
            result,
            None,
            allow_duplicate=True,
        )
        self.assertTrue(saved["history_saved"])
        self.assertIsNotNone(history.get("phase11-test"))
        manager.get_client().drop_database("factora_test_db")
        manager.close()


if __name__ == "__main__":
    unittest.main()
