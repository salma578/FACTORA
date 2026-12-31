"""Load saved FACTORA ML pipelines and classify submitted news text."""

import json
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

import joblib
import numpy as np

from backend.config import lightweight_mode_enabled
from backend.errors import APIError
from backend.model_constants import CLASS_NAMES, MODEL_NAMES
from backend.text_normalization import combine_article_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models"


@lru_cache(maxsize=8)
def _load_pipeline(model_dir_string: str, model_name: str):
    return _load_pipeline_from_disk(model_dir_string, model_name)


@lru_cache(maxsize=1)
def _load_lightweight_pipeline(model_dir_string: str, model_name: str):
    return _load_pipeline_from_disk(model_dir_string, model_name)


def _load_pipeline_from_disk(model_dir_string: str, model_name: str):
    model_path = Path(model_dir_string) / f"{model_name}.joblib"
    if not model_path.is_file():
        raise FileNotFoundError(f"Saved model pipeline not found: {model_path}")
    return joblib.load(model_path)


_PIPELINE_LOAD_LOCK = Lock()


def load_pipeline(
    model_name: str,
    model_dir: str | Path = DEFAULT_MODEL_DIR,
):
    """Load a saved pipeline with a serialized cold-load path."""
    model_dir_string = str(Path(model_dir).resolve())
    with _PIPELINE_LOAD_LOCK:
        loader = (
            _load_lightweight_pipeline
            if lightweight_mode_enabled()
            else _load_pipeline
        )
        return loader(model_dir_string, model_name)


def predict_news(
    headline: str | None = None,
    article: str | None = None,
    model_name: str | None = None,
    model_dir: str | Path = DEFAULT_MODEL_DIR,
) -> dict[str, Any]:
    """Return a cautious binary prediction, class probabilities, and caveats."""
    headline = headline or ""
    article = article or ""
    if not headline.strip() and not article.strip():
        raise ValueError("Provide a non-empty headline, article, or both.")

    root = Path(model_dir)
    metrics_path = root / "ml_metrics.json"
    if not metrics_path.is_file():
        raise FileNotFoundError(
            f"Model metrics not found at {metrics_path}. Run backend\\train_ml.py first."
        )
    report = json.loads(metrics_path.read_text(encoding="utf-8"))
    selected_key = report.get("selected_model")
    key = model_name or selected_key
    if key not in MODEL_NAMES:
        choices = ", ".join(sorted(MODEL_NAMES))
        raise ValueError(f"Unknown model {key!r}. Choose one of: {choices}.")
    if lightweight_mode_enabled() and key != selected_key:
        raise APIError(
            503,
            "model_unavailable",
            f"Lightweight mode enables only the validation-selected model ({selected_key}).",
        )

    pipeline = load_pipeline(key, root)
    combined_text = combine_article_text(headline, article)
    if not combined_text.strip():
        raise ValueError("The submitted text contains no usable content after cleaning.")

    probabilities = pipeline.predict_proba([combined_text])[0]
    predicted_label = int(np.argmax(probabilities))
    label_key = CLASS_NAMES[predicted_label]
    headline_only = bool(headline.strip()) and not article.strip()
    article_only = bool(article.strip()) and not headline.strip()
    limitations = [
        "This is a machine-learning classification, not a fact-check or guarantee of truth.",
        "The model was trained on a historical dataset and may not generalize to current events or other domains.",
    ]
    if headline_only:
        limitations.append(
            "Headline-only input provides limited context; article claims and supporting evidence were not analyzed."
        )

    return {
        "prediction": label_key,
        "label": predicted_label,
        "probabilities": {
            CLASS_NAMES[index]: float(probabilities[index])
            for index in range(len(probabilities))
        },
        "confidence": float(probabilities[predicted_label]),
        "model": key,
        "model_display_name": MODEL_NAMES[key],
        "selected_by_validation": key == selected_key,
        "input_type": (
            "headline_only"
            if headline_only
            else "article_only"
            if article_only
            else "headline_and_article"
        ),
        "limitations": limitations,
    }
