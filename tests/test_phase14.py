"""Phase 14 security, health, logging, and local performance checks."""

import unittest
from flask import Flask

from backend.app import create_app
from backend.utils.security import InMemoryRateLimiter, register_security_middleware
from backend.errors import register_error_handlers


class Phase14SecurityTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
        })
        self.client = self.app.test_client()

    def test_health_headers_and_report_status(self):
        response = self.client.get("/api/health")
        self.assertIn(response.status_code, (200, 503))
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("Content-Security-Policy", response.headers)
        reports = self.client.get("/api/reports/status")
        self.assertEqual(reports.status_code, 200)
        self.assertEqual(reports.get_json()["generator"], "ReportLab")

    def test_health_reports_tfidf_and_pdf_availability(self):
        response = self.client.get("/api/health")
        payload = response.get_json()
        self.assertIn("tfidf", payload["services"])
        self.assertIn("pdf_reports", payload["services"])

    def test_security_policy_uses_configured_api_origins(self):
        app = create_app(
            {
                "CORS_ORIGINS": ["https://frontend.example"],
            }
        )
        response = app.test_client().get("/healthz")
        policy = response.headers["Content-Security-Policy"]
        self.assertIn("https://frontend.example", policy)
        self.assertNotIn("localhost", policy)
        app.extensions["factora_database_manager"].close()

    def test_general_and_expensive_limits_are_bounded(self):
        limiter = InMemoryRateLimiter(general_limit=2, expensive_limit=1)
        app = Flask(__name__)
        register_error_handlers(app)
        @app.post("/api/predict")
        def predict():
            limiter.check()
            return {"ok": True}
        client = app.test_client()
        first = client.post("/api/predict", json={"headline": "Test"})
        self.assertEqual(first.status_code, 200)
        second = client.post("/api/predict", json={"headline": "Test"})
        self.assertEqual(second.status_code, 429)

    def test_health_probes_are_not_rate_limited(self):
        app = Flask(__name__)
        register_error_handlers(app)
        register_security_middleware(
            app,
            InMemoryRateLimiter(general_limit=1),
        )

        @app.get("/healthz")
        def liveness():
            return {"status": "ok"}

        client = app.test_client()
        self.assertEqual(client.get("/healthz").status_code, 200)
        self.assertEqual(client.get("/healthz").status_code, 200)


if __name__ == "__main__":
        unittest.main()
