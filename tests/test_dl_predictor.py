import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from backend.dl_predictor import (
    get_model_availability,
    predict_news_with_fallback,
)
from backend.train_dl import (
    _metrics,
    _save_evaluation_charts,
    load_and_validate_splits,
)


class DistilBertFallbackTests(unittest.TestCase):
    def test_distilbert_unavailable_uses_saved_ml_pipeline(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            ml_dir = root / "models"
            dl_dir = root / "distilbert"
            ml_dir.mkdir()
            dl_dir.mkdir()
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
            joblib.dump(pipeline, ml_dir / "logistic_regression.joblib")
            (ml_dir / "ml_metrics.json").write_text(
                json.dumps({"selected_model": "logistic_regression"}),
                encoding="utf-8",
            )

            with patch(
                "backend.dl_predictor._load_distilbert",
                side_effect=ImportError("DistilBERT inference dependencies are not installed."),
            ):
                result = predict_news_with_fallback(
                    headline="Council approved the measure",
                    dl_model_dir=dl_dir,
                    ml_model_dir=ml_dir,
                )

        self.assertTrue(result["fallback"])
        self.assertIn("DistilBERT model not found", result["fallback_reason"])
        self.assertEqual(result["model"], "logistic_regression")
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=6)
        self.assertAlmostEqual(
            result["probability_fake"] + result["probability_real"],
            1.0,
            places=6,
        )
        self.assertGreaterEqual(result["processing_time_ms"], 0)

    def test_missing_optional_deep_learning_dependencies_fall_back_to_ml(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            ml_dir = root / "models"
            dl_dir = root / "distilbert"
            ml_dir.mkdir()
            dl_dir.mkdir()
            (dl_dir / "config.json").write_text("{}", encoding="utf-8")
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
            joblib.dump(pipeline, ml_dir / "logistic_regression.joblib")
            (ml_dir / "ml_metrics.json").write_text(
                json.dumps({"selected_model": "logistic_regression"}),
                encoding="utf-8",
            )
            for name in (
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
            ):
                (dl_dir / name).write_bytes(b"test")
            (dl_dir / "dl_metrics.json").write_text(
                json.dumps(
                    {"default_model_recommendation": {"model": "distilbert"}}
                ),
                encoding="utf-8",
            )

            with patch(
                "backend.dl_predictor._load_distilbert",
                side_effect=ImportError(
                    "DistilBERT inference dependencies are not installed."
                ),
            ):
                result = predict_news_with_fallback(
                    headline="Council approved the measure",
                    dl_model_dir=dl_dir,
                    ml_model_dir=ml_dir,
                )

        self.assertTrue(result["fallback"])
        self.assertIn("DistilBERT inference dependencies", result["fallback_reason"])
        self.assertEqual(result["model"], "logistic_regression")

    def test_validation_recommendation_keeps_classical_default(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            ml_dir = root / "models"
            dl_dir = root / "distilbert"
            ml_dir.mkdir()
            dl_dir.mkdir()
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
            joblib.dump(pipeline, ml_dir / "logistic_regression.joblib")
            (ml_dir / "ml_metrics.json").write_text(
                json.dumps({"selected_model": "logistic_regression"}),
                encoding="utf-8",
            )
            for name in (
                "config.json",
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
            ):
                (dl_dir / name).write_bytes(b"test")
            (dl_dir / "dl_metrics.json").write_text(
                json.dumps(
                    {"default_model_recommendation": {"model": "logistic_regression"}}
                ),
                encoding="utf-8",
            )

            with patch("backend.dl_predictor._load_distilbert") as load_model:
                result = predict_news_with_fallback(
                    headline="Council approved the measure",
                    dl_model_dir=dl_dir,
                    ml_model_dir=ml_dir,
                )

        load_model.assert_not_called()
        self.assertTrue(result["fallback"])
        self.assertIn("Validation selected the classical ML model", result["fallback_reason"])
        self.assertEqual(result["model"], "logistic_regression")

    def test_invalid_input_types_are_rejected(self):
        with self.assertRaisesRegex(TypeError, "headline must be a string"):
            predict_news_with_fallback(headline=123)  # type: ignore[arg-type]

    def test_model_availability_reports_missing_distilbert_and_ml(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            status = get_model_availability(
                dl_model_dir=root / "distilbert",
                ml_model_dir=root / "models",
            )

        self.assertFalse(status["distilbert"]["available"])
        self.assertFalse(status["classical_ml"]["available"])
        self.assertIsNone(status["recommended_default_model"])

    def test_metrics_and_charts_cover_calibration_and_validation(self):
        labels = [0, 0, 1, 1]
        probabilities = [[0.9, 0.1], [0.4, 0.6], [0.2, 0.8], [0.3, 0.7]]
        metrics = _metrics(labels, [0, 1, 1, 1], probabilities)
        history = [
            {
                "epoch": 1,
                "training_loss": 0.5,
                "validation_metrics": {
                    **metrics,
                    "loss": 0.4,
                },
                "epoch_duration_seconds": 10.0,
            }
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            charts = _save_evaluation_charts(
                Path(temporary_directory),
                history,
                metrics,
                labels,
                probabilities,
                {
                    "validation_models": {
                        "Logistic Regression": {"f1_macro": 0.7},
                        "DistilBERT": {"f1_macro": 0.8},
                    },
                    "classical_test_metrics": {
                        "accuracy": 0.7,
                        "precision_real": 0.7,
                        "recall_real": 0.7,
                        "f1_real": 0.7,
                    },
                },
            )
            chart_paths = [Path(temporary_directory) / "charts" / name for name in charts]
            self.assertTrue(all(path.is_file() for path in chart_paths))

        self.assertIn("calibration", metrics)
        self.assertIn("roc_auc", metrics)
        self.assertEqual(len(charts), 6)

    def test_shared_splits_reject_group_overlap(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            records = {
                "train": [
                    {"bert_text": "fake item", "label": 0, "group_id": "shared"},
                    {"bert_text": "real item", "label": 1, "group_id": "train-real"},
                ],
                "validation": [
                    {"bert_text": "fake validation", "label": 0, "group_id": "shared"},
                    {"bert_text": "real validation", "label": 1, "group_id": "val-real"},
                ],
                "test": [
                    {"bert_text": "fake test", "label": 0, "group_id": "test-fake"},
                    {"bert_text": "real test", "label": 1, "group_id": "test-real"},
                ],
            }
            for name, rows in records.items():
                pd.DataFrame(rows).to_csv(root / f"{name}.csv", index=False)

            with self.assertRaisesRegex(ValueError, "overlap"):
                load_and_validate_splits(root)


if __name__ == "__main__":
    unittest.main()
