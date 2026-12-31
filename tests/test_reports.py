"""Automated tests for FACTORA Phase 13 PDF reports."""

import unittest

from backend.app import create_app
from backend.utils.report_helpers import make_filename


class PdfReportTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True})
        self.client = self.app.test_client()

    def test_report_status(self):
        response = self.client.get("/api/reports/status")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["generator"], "ReportLab")

    def test_snapshot_individual_pdf_signature_and_headers(self):
        result = {
            "verification_id": "report-test",
            "headline": "Council approves public transport plan",
            "ai_prediction": "potentially_real",
            "label": 1,
            "ai_confidence": 0.878,
            "fake_news_probability": 0.122,
            "real_news_probability": 0.878,
            "actual_model": "linear_svm_calibrated",
            "requested_model": "linear_svm_calibrated",
            "fallback": False,
            "evidence_status": "related_coverage_only",
            "retrieved_articles": [],
            "timestamp": "2026-12-16T09:00:00+00:00",
            "processing_duration_ms": 42.5,
            "history_saved": False,
            "limitations": ["Historical data may not generalize."],
            "explanation": {
                "status": "available",
                "method": "direct",
                "target_class": "potentially_real",
                "important_features": [
                    {"feature": "approved", "contribution": 0.42},
                ],
                "summary": "Test stored explanation.",
                "processing_time_ms": 12,
            },
        }
        report_service = self.app.extensions["factora_report_service"]
        snapshot_id = report_service.create_snapshot(result)
        response = self.client.post(
            "/api/reports/generate",
            json={
                "snapshot_id": snapshot_id,
                "report_type": "detailed",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/pdf", response.content_type)
        self.assertIn("attachment", response.headers["Content-Disposition"])
        self.assertTrue(response.data.startswith(b"%PDF-"))
        self.assertGreater(len(response.data), 1000)

    def test_gdelt_pdf_includes_clickable_project_attribution(self):
        result = {
            "verification_id": "gdelt-attribution-test",
            "headline": "Council approves public transport plan",
            "ai_prediction": "potentially_real",
            "ai_confidence": 0.8,
            "fake_news_probability": 0.2,
            "real_news_probability": 0.8,
            "actual_model": "linear_svm_calibrated",
            "evidence_status": "related_coverage_only",
            "retrieved_articles": [],
            "news_api_availability": {
                "provider": "gdelt",
                "provider_attribution": {
                    "name": "GDELT Project",
                    "url": "https://www.gdeltproject.org/",
                },
            },
        }
        report_service = self.app.extensions["factora_report_service"]
        snapshot_id = report_service.create_snapshot(result)

        response = self.client.post(
            "/api/reports/generate",
            json={
                "snapshot_id": snapshot_id,
                "report_type": "verification",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"https://www.gdeltproject.org/", response.data)

    def test_expired_or_unknown_snapshot_returns_410(self):
        response = self.client.post(
            "/api/reports/generate",
            json={"snapshot_id": "unknown-snapshot"},
        )
        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.get_json()["error"]["code"], "snapshot_expired")

    def test_missing_report_source_is_rejected(self):
        response = self.client.post("/api/reports/generate", json={})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "missing_report_source")

    def test_invalid_saved_verification_id_returns_404(self):
        response = self.client.get(
            "/api/reports/verification/does-not-exist"
        )
        self.assertIn(response.status_code, (404, 503))

    def test_analytics_pdf_signature(self):
        response = self.client.post(
            "/api/reports/analytics",
            json={"range": "all"},
        )
        self.assertIn(response.status_code, (200, 503))
        if response.status_code == 200:
            self.assertTrue(response.data.startswith(b"%PDF-"))
            self.assertIn("application/pdf", response.content_type)

    def test_filename_sanitization(self):
        filename = make_filename("verification", "a/b:c*d")
        self.assertTrue(filename.endswith(".pdf"))
        self.assertNotIn("/", filename)
        self.assertNotIn("\\", filename)
        self.assertNotIn(":", filename)
        analytics = make_filename("analytics", "x")
        self.assertIn("FACTORA_Analytics_", analytics)

    def test_report_options_and_long_text(self):
        result = {
            "verification_id": "long-report-test",
            "headline": "A" * 300,
            "article": "B" * 12000,
            "ai_prediction": "potentially_fake",
            "label": 0,
            "ai_confidence": 0.61,
            "fake_news_probability": 0.61,
            "real_news_probability": 0.39,
            "actual_model": "logistic_regression",
            "requested_model": "logistic_regression",
            "retrieved_articles": [],
            "timestamp": "2026-12-16T09:00:00+00:00",
            "history_saved": False,
        }
        report_service = self.app.extensions["factora_report_service"]
        snapshot_id = report_service.create_snapshot(result)
        response = self.client.post(
            "/api/reports/generate",
            json={
                "snapshot_id": snapshot_id,
                "report_type": "detailed",
                "options": {
                    "include_article": False,
                    "include_confidence_chart": False,
                    "include_news_evidence": False,
                    "include_explanation": False,
                },
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"%PDF-"))

    def test_missing_optional_evidence_still_generates_pdf(self):
        result = {
            "verification_id": "missing-evidence-test",
            "headline": "Missing evidence",
            "ai_prediction": "potentially_real",
            "ai_confidence": 0.55,
            "fake_news_probability": 0.45,
            "real_news_probability": 0.55,
            "actual_model": "multinomial_naive_bayes",
            "requested_model": "multinomial_naive_bayes",
            "news_verification": {"status": "no_related_articles", "related_articles": []},
        }
        report_service = self.app.extensions["factora_report_service"]
        snapshot_id = report_service.create_snapshot(result)
        response = self.client.post(
            "/api/reports/generate",
            json={"snapshot_id": snapshot_id, "report_type": "verification"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
