import unittest
from unittest.mock import patch

from backend.app import create_app


class FactoraApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.extensions["factora_database_manager"].close()

    def test_root_and_health(self):
        root = self.client.get("/")
        liveness = self.client.get("/healthz")
        health = self.client.get("/api/health")
        self.assertEqual(root.status_code, 200)
        self.assertEqual(root.json["application"], "FACTORA")
        self.assertEqual(liveness.status_code, 200)
        self.assertEqual(liveness.json["status"], "ok")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json["status"], "ok")
        self.assertIn("distilbert", health.json["model_availability"]["available_models"])

    def test_models_and_actual_model_comparison(self):
        models = self.client.get("/api/models")
        comparison = self.client.get("/api/model-comparison")
        self.assertEqual(models.status_code, 200)
        self.assertEqual(models.json["default_model"], "distilbert")
        self.assertEqual(comparison.status_code, 200)
        model_ids = [item["id"] for item in comparison.json["models"]]
        self.assertEqual(
            model_ids,
            [
                "logistic_regression",
                "multinomial_naive_bayes",
                "linear_svm_calibrated",
                "distilbert",
            ],
        )
        distilbert = next(
            item for item in comparison.json["models"] if item["id"] == "distilbert"
        )
        self.assertGreater(distilbert["metrics"]["held_out_test"]["accuracy"], 0)

    def test_manual_ml_prediction_and_probability_sum(self):
        response = self.client.post(
            "/api/predict",
            json={
                "headline": "City council approves a public transport plan",
                "model": "logistic_regression",
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertEqual(result["actual_model"], "logistic_regression")
        self.assertEqual(result["input_type"], "headline_only")
        self.assertAlmostEqual(
            result["fake_news_probability"] + result["real_news_probability"],
            1.0,
            places=6,
        )

    def test_actual_distilbert_prediction(self):
        response = self.client.post(
            "/api/predict",
            json={
                "headline": "City council approves a public transport plan",
                "article": "Officials said the plan will be reviewed next year.",
                "model": "distilbert",
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertEqual(result["actual_model"], "distilbert")
        self.assertEqual(result["model_type"], "DL")
        self.assertFalse(result["fallback"])
        self.assertAlmostEqual(
            result["fake_news_probability"] + result["real_news_probability"],
            1.0,
            places=6,
        )

    def test_auto_and_multiple_model_prediction(self):
        auto = self.client.post(
            "/api/predict",
            json={
                "headline": "City council approves a public transport plan",
                "model": "auto",
            },
        )
        compare = self.client.post(
            "/api/predict/compare",
            json={
                "headline": "City council approves a public transport plan",
                "models": ["logistic_regression", "linear_svm_calibrated"],
            },
        )
        self.assertEqual(auto.status_code, 200)
        self.assertEqual(auto.json["actual_model"], "distilbert")
        self.assertEqual(compare.status_code, 200)
        self.assertEqual(len(compare.json["predictions"]), 2)
        self.assertIn(compare.json["model_agreement"], {"agree", "disagree"})

    def test_validation_and_error_response_structure(self):
        empty = self.client.post("/api/predict", json={"headline": "  "})
        unsupported = self.client.post(
            "/api/predict",
            json={"headline": "A headline", "model": "unknown"},
        )
        invalid_json = self.client.post(
            "/api/predict",
            data="{",
            content_type="application/json",
        )
        unsupported_media = self.client.post(
            "/api/predict",
            data="headline=A headline",
            content_type="application/x-www-form-urlencoded",
        )
        missing = self.client.get("/api/not-a-route")
        for response in (empty, unsupported, invalid_json, unsupported_media, missing):
            self.assertIn(response.status_code, {400, 404, 415})
            self.assertIn("error", response.json)
            self.assertIn("code", response.json["error"])
            self.assertIn("request_id", response.json["error"])

    def test_request_too_large(self):
        app = create_app({"MAX_CONTENT_LENGTH": 10})
        response = app.test_client().post(
            "/api/predict",
            json={"headline": "A headline"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json["error"]["code"], "request_too_large")
        app.extensions["factora_database_manager"].close()

    def test_cors_configuration(self):
        response = self.client.get(
            "/api/health",
            headers={"Origin": "http://localhost:5173"},
        )
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://localhost:5173",
        )

    def test_missing_model_files_return_503(self):
        with patch(
            "backend.services.prediction_service.predict_news_ml",
            side_effect=FileNotFoundError("missing model"),
        ):
            response = self.client.post(
                "/api/predict",
                json={
                    "headline": "City council approves a public transport plan",
                    "model": "logistic_regression",
                },
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json["error"]["code"], "model_unavailable")

    def test_svm_fallback_is_identified(self):
        fake_svm = {
            "prediction": "potentially_fake",
            "label": 0,
            "probabilities": {
                "potentially_fake": 0.8,
                "potentially_real": 0.2,
            },
            "confidence": 0.8,
            "model": "linear_svm_calibrated",
            "model_display_name": "Calibrated Linear SVM",
            "input_type": "headline_only",
            "limitations": [],
        }

        def fake_predict(**kwargs):
            if kwargs["model_name"] == "linear_svm_calibrated":
                return fake_svm
            raise FileNotFoundError("missing model")

        with patch(
            "backend.services.prediction_service.predict_news_ml",
            side_effect=fake_predict,
        ):
            response = self.client.post(
                "/api/predict",
                json={
                    "headline": "City council approves a public transport plan",
                    "model": "logistic_regression",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["fallback"])
        self.assertEqual(response.json["actual_model"], "linear_svm_calibrated")


if __name__ == "__main__":
    unittest.main()
