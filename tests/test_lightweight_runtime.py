import os
import subprocess
import sys
import unittest
from pathlib import Path

from backend.app import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class LightweightRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(
            {
                "TESTING": True,
                "ENABLE_DATABASE": False,
                "LIGHTWEIGHT_MODE": True,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.extensions["factora_database_manager"].close()

    def test_lightweight_mode_exposes_only_validation_selected_model(self):
        response = self.client.get("/api/models")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["default_model"], "linear_svm_calibrated")
        available = {
            item["id"]: item["available"] for item in response.json["models"]
        }
        self.assertEqual(
            available,
            {
                "logistic_regression": False,
                "multinomial_naive_bayes": False,
                "linear_svm_calibrated": True,
                "distilbert": False,
            },
        )

    def test_lightweight_prediction_uses_selected_model_and_rejects_others(self):
        prediction = self.client.post(
            "/api/predict",
            json={
                "headline": "Officials approved the public transportation plan",
                "model": "auto",
            },
        )
        unsupported = self.client.post(
            "/api/predict",
            json={
                "headline": "Officials approved the public transportation plan",
                "model": "logistic_regression",
            },
        )
        self.assertEqual(prediction.status_code, 200)
        self.assertEqual(prediction.json["actual_model"], "linear_svm_calibrated")
        self.assertEqual(unsupported.status_code, 503)

    def test_app_import_does_not_load_optional_training_or_dl_stacks(self):
        env = os.environ.copy()
        env["LIGHTWEIGHT_MODE"] = "true"
        code = (
            "import sys; from backend.app import app; "
            "assert app.config['LIGHTWEIGHT_MODE'] is True; "
            "heavy = {'torch', 'transformers', 'tensorflow', 'pandas', "
            "'matplotlib', 'datasketch', 'reportlab', 'sklearn', 'scipy'}; "
            "loaded = sorted(name for name in heavy if name in sys.modules); "
            "assert not loaded, f'unexpected optional imports: {loaded}'"
        )
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=PROJECT_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
