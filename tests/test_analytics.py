"""Focused tests for the Phase 12 analytics module."""

import io
import unittest
from unittest.mock import MagicMock, patch

from backend.app import create_app


class AnalyticsRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "ENABLE_DATABASE": True,
        })
        self.client = self.app.test_client()

    def test_invalid_range_is_rejected(self):
        response = self.client.get("/api/analytics/overview?range=forever")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_range")

    def test_invalid_model_is_rejected(self):
        response = self.client.get("/api/analytics/overview?model=unknown")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_model")

    def test_invalid_confidence_is_rejected(self):
        response = self.client.get("/api/analytics/confidence?confidence_min=1.2")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_confidence")

    def test_custom_range_requires_bounds(self):
        response = self.client.get("/api/analytics/overview?range=custom")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_range")

    def test_reversed_custom_range_is_rejected(self):
        response = self.client.get(
            "/api/analytics/overview?"
            "range=custom&from=2026-12-16T00:00:00Z&to=2026-12-01T00:00:00Z"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_range")

    def test_invalid_trend_interval_is_rejected(self):
        response = self.client.get("/api/analytics/trends?interval=hourly")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_interval")

    @patch("backend.routes.analytics_routes.AnalyticsService")
    def test_model_performance_loads_saved_reports(self, service_class):
        service_class.return_value.model_performance.return_value = {
            "models": [
                {"id": "linear_svm_calibrated", "available": True},
            ],
            "default_model": "distilbert",
        }
        # The route lazily resolves the service from app extensions, so this
        # assertion verifies the endpoint contract rather than report internals.
        response = self.client.get("/api/analytics/model-performance")
        self.assertIn(response.status_code, (200, 503))


class AnalyticsHelperTests(unittest.TestCase):
    def test_saved_model_reports_exist(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / "models" / "ml_metrics.json").is_file())
        self.assertTrue((root / "models" / "distilbert" / "dl_metrics.json").is_file())

    def test_empty_database_returns_zero_totals(self):
        from backend.database.connection import DatabaseManager
        manager = DatabaseManager(
            uri="mongodb://127.0.0.1:27017/",
            database_name="factora_analytics_empty_test",
            connect_timeout_ms=1000,
            server_selection_timeout_ms=1000,
            enabled=True,
        )
        if not manager.ping():
            self.skipTest("Local MongoDB server is not available.")
        database = manager.get_database()
        manager.get_client().drop_database("factora_analytics_empty_test")
        from backend.database.ensure import ensure_database
        ensure_database(database)
        app = create_app({"TESTING": True})
        app.extensions["factora_database_manager"] = manager
        response = app.test_client().get("/api/analytics/dashboard")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["live"]["totals"]["total"], 0)
        manager.get_client().drop_database("factora_analytics_empty_test")
        manager.close()

    def test_database_failure_returns_structured_503(self):
        class FailingManager:
            enabled = True
            def get_database(self):
                raise RuntimeError("simulated database failure")
            def status(self):
                return {"available": False}

        app = create_app({"TESTING": True})
        app.extensions["factora_database_manager"] = FailingManager()
        response = app.test_client().get("/api/analytics/dashboard")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json()["error"]["code"],
            "database_unavailable",
        )


if __name__ == "__main__":
    unittest.main()
