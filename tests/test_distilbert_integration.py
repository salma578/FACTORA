import unittest

from backend.dl_predictor import DEFAULT_DL_MODEL_DIR, predict_news_dl


def _installed_model_is_complete() -> bool:
    root = DEFAULT_DL_MODEL_DIR
    has_weights = (root / "model.safetensors").is_file() or (
        root / "pytorch_model.bin"
    ).is_file()
    has_tokenizer = (root / "tokenizer.json").is_file() or (
        root / "vocab.txt"
    ).is_file()
    return all(
        (
            (root / "config.json").is_file(),
            (root / "tokenizer_config.json").is_file(),
            (root / "dl_metrics.json").is_file(),
            has_weights,
            has_tokenizer,
        )
    )


@unittest.skipUnless(
    _installed_model_is_complete(),
    "Run the Colab fine-tuning and install its complete model bundle to enable this integration test.",
)
class DistilBertLocalIntegrationTests(unittest.TestCase):
    def test_headline_article_combined_and_long_inputs(self):
        headline = "City council approves a new public transport plan"
        article = (
            "The council voted on the proposal after a public meeting. "
            "Officials said the plan will be reviewed next year."
        )
        predictions = [
            predict_news_dl(headline=headline),
            predict_news_dl(article=article),
            predict_news_dl(headline=headline, article=article),
            predict_news_dl(article=("A report describes public policy. " * 400)),
        ]

        self.assertEqual(predictions[0]["input_type"], "headline_only")
        self.assertEqual(predictions[1]["input_type"], "article_only")
        self.assertEqual(predictions[2]["input_type"], "headline_and_article")
        self.assertTrue(predictions[3]["input_truncated"])
        for result in predictions:
            self.assertIn(result["prediction"], ("potentially_fake", "potentially_real"))
            self.assertAlmostEqual(
                result["probability_fake"] + result["probability_real"],
                1.0,
                places=5,
            )
            self.assertGreaterEqual(result["processing_time_ms"], 0)
            self.assertEqual(result["model"], "distilbert")


if __name__ == "__main__":
    unittest.main()
