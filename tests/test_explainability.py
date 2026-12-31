import unittest
from unittest.mock import patch

from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.app import create_app
from backend.services.explanation_service import explain_prediction
from backend.services.keyword_highlighter import (
    build_highlight_spans,
    linguistic_analysis,
)


class ExplainabilityTests(unittest.TestCase):
    def test_logistic_regression_direct_contributions_reconstruct_score(self):
        result = explain_prediction(
            headline="City council approved a public transport plan",
            article="Officials said the plan was reviewed.",
            requested_model="logistic_regression",
            method="direct",
            top_features=10,
        )
        self.assertEqual(result["actual_model"], "logistic_regression")
        self.assertEqual(result["explanation_method"], "linear_coefficient_contribution")
        self.assertTrue(result["reconstruction"]["reconstructed"])
        self.assertTrue(result["important_features"])
        self.assertAlmostEqual(
            result["reconstruction"]["score"],
            result["reconstruction"]["baseline"]
            + result["reconstruction"]["feature_sum"],
            places=6,
        )

    def test_naive_bayes_and_svm_direct_explanations(self):
        naive = explain_prediction(
            headline="Council approved the transport plan",
            article="",
            requested_model="multinomial_naive_bayes",
            method="direct",
            top_features=8,
        )
        svm = explain_prediction(
            headline="Council approved the transport plan",
            article="",
            requested_model="linear_svm_calibrated",
            method="direct",
            top_features=8,
        )
        self.assertEqual(
            naive["explanation_method"],
            "naive_bayes_log_probability_difference",
        )
        self.assertEqual(
            svm["explanation_method"],
            "calibrated_svm_mean_linear_coefficients",
        )
        self.assertTrue(naive["important_features"])
        self.assertTrue(svm["important_features"])
        self.assertIn("Calibrated probabilities", " ".join(svm["limitations"]))

    def test_direct_explanation_does_not_densify_tfidf_features(self):
        with patch.object(
            csr_matrix,
            "toarray",
            side_effect=AssertionError("TF-IDF row was densified"),
        ), patch.object(
            TfidfVectorizer,
            "get_feature_names_out",
            side_effect=AssertionError("Full vocabulary names were materialized"),
        ):
            result = explain_prediction(
                headline="Council approved the transport plan",
                article="",
                requested_model="linear_svm_calibrated",
                method="direct",
                top_features=8,
            )
        self.assertEqual(result["actual_model"], "linear_svm_calibrated")
        self.assertTrue(result["important_features"])

    def test_lime_is_reproducible_and_approximate(self):
        first = explain_prediction(
            headline="City council approved a public transport plan",
            article="",
            requested_model="logistic_regression",
            method="lime",
            top_features=8,
            lime_samples=20,
        )
        second = explain_prediction(
            headline="City council approved a public transport plan",
            article="",
            requested_model="logistic_regression",
            method="lime",
            top_features=8,
            lime_samples=20,
        )
        self.assertEqual(
            first["explanation_method"],
            "lime_lite_weighted_local_perturbation",
        )
        self.assertEqual(first["fidelity"]["seed"], 42)
        self.assertEqual(
            [item["feature"] for item in first["important_features"]],
            [item["feature"] for item in second["important_features"]],
        )
        self.assertTrue(first["limitations"])

    def test_actual_distilbert_token_occlusion(self):
        result = explain_prediction(
            headline="Council approved transport plan",
            article="Officials said the plan was reviewed.",
            requested_model="distilbert",
            method="occlusion",
            top_features=5,
        )
        self.assertEqual(result["actual_model"], "distilbert")
        self.assertEqual(result["explanation_method"], "token_occlusion")
        self.assertTrue(result["important_features"])
        self.assertFalse(result["input_truncated"])
        self.assertGreater(result["analyzed_token_count"], 0)
        self.assertTrue(
            all(
                item["direction"] in {"toward_target", "toward_opposite"}
                for item in result["important_features"]
            )
        )

    def test_highlights_repeated_words_and_linguistic_analysis(self):
        text = "Council approved the plan. Council reviewed the plan!"
        spans = build_highlight_spans(
            text,
            [
                {
                    "feature": "Council",
                    "contribution": 0.5,
                    "direction": "toward_target",
                    "target_class": "potentially_real",
                }
            ],
        )
        self.assertEqual(len(spans), 2)
        self.assertEqual([span["text"] for span in spans], ["Council", "Council"])
        analysis = linguistic_analysis(
            "Council approved the plan",
            "Council reviewed the plan!",
        )
        self.assertEqual(analysis["word_count"], 8)
        self.assertEqual(analysis["exclamation_mark_count"], 1)
        self.assertEqual(analysis["repeated_words"][0]["word"], "council")

    def test_explanation_api_status_and_compare(self):
        app = create_app()
        client = app.test_client()
        status = client.get("/api/explain/status")
        compare = client.post(
            "/api/explain/compare",
            json={
                "headline": "City council approved a public transport plan",
                "models": [
                    "logistic_regression",
                    "multinomial_naive_bayes",
                    "linear_svm_calibrated",
                ],
                "top_features": 5,
            },
        )
        self.assertEqual(status.status_code, 200)
        self.assertIn("distilbert", status.json["available_methods"])
        self.assertEqual(compare.status_code, 200)
        self.assertEqual(len(compare.json["models"]), 3)
        self.assertEqual(compare.json["unavailable_models"], [])

    def test_explanation_api_validation_and_unsupported_shap(self):
        app = create_app()
        client = app.test_client()
        empty = client.post("/api/explain", json={"headline": " "})
        unsupported = client.post(
            "/api/explain",
            json={
                "headline": "A headline",
                "model": "logistic_regression",
                "method": "shap",
            },
        )
        invalid_count = client.post(
            "/api/explain",
            json={
                "headline": "A headline",
                "model": "logistic_regression",
                "top_features": 0,
            },
        )
        self.assertEqual(empty.status_code, 400)
        self.assertEqual(unsupported.status_code, 400)
        self.assertEqual(invalid_count.status_code, 400)

    def test_linguistic_analysis_api(self):
        app = create_app()
        response = app.test_client().post(
            "/api/analyze/text",
            json={
                "headline": "Council APPROVED the plan!",
                "article": "Was it approved? It was approved.",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertGreater(response.json["analysis"]["word_count"], 0)
        self.assertEqual(response.json["analysis"]["exclamation_mark_count"], 1)
        self.assertEqual(response.json["analysis"]["question_mark_count"], 1)

    def test_verification_with_optional_explanation_preserves_result(self):
        app = create_app({"TESTING": True})
        fake_verification = {
            "verification_id": "test",
            "ai_prediction": "potentially_real",
            "actual_model": "logistic_regression",
            "evidence_status": "insufficient_evidence",
            "retrieved_articles": [],
        }
        fake_explanation = {
            "explanation_id": "test",
            "prediction": "potentially_real",
            "important_features": [],
        }
        with patch(
            "backend.routes.news_routes.verify_news",
            return_value=fake_verification,
        ), patch(
            "backend.routes.news_routes.explain_prediction",
            return_value=fake_explanation,
        ):
            response = app.test_client().post(
                "/api/verify",
                json={
                    "headline": "Council approved the plan",
                    "model": "logistic_regression",
                    "include_explanation": True,
                    "explanation_method": "direct",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["evidence_status"], "insufficient_evidence")
        self.assertEqual(
            response.json["explanation"]["prediction"],
            "potentially_real",
        )


if __name__ == "__main__":
    unittest.main()
