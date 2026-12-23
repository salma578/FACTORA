import json
import tempfile
import unittest
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from backend.ml_predictor import predict_news


class MlPredictorTests(unittest.TestCase):
    def test_requires_news_text(self):
        with self.assertRaises(ValueError):
            predict_news()

    def test_headline_only_prediction_returns_probability_and_limitation(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            model_dir = Path(temporary_directory)
            pipeline = Pipeline(
                [
                    ("tfidf", TfidfVectorizer()),
                    ("classifier", LogisticRegression(random_state=42)),
                ]
            )
            pipeline.fit(
                [
                    "verified report says council approved the measure",
                    "official report says policy passed after review",
                    "wild claim says aliens secretly control all events",
                    "shocking rumor says impossible hidden conspiracy",
                ],
                [1, 1, 0, 0],
            )
            joblib.dump(pipeline, model_dir / "logistic_regression.joblib")
            (model_dir / "ml_metrics.json").write_text(
                json.dumps({"selected_model": "logistic_regression"}),
                encoding="utf-8",
            )

            result = predict_news(
                headline="Council approved the measure",
                model_dir=model_dir,
            )

        self.assertIn(result["prediction"], {"potentially_fake", "potentially_real"})
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=6)
        self.assertEqual(result["input_type"], "headline_only")
        self.assertTrue(
            any("Headline-only" in item for item in result["limitations"])
        )


if __name__ == "__main__":
    unittest.main()
