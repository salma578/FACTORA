"""DistilBERT inference with a transparent fallback to the Phase 4 ML models."""

import json
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from backend.config import lightweight_mode_enabled
from backend.ml_predictor import predict_news as predict_news_ml
from backend.model_constants import CLASS_NAMES
from backend.text_normalization import combine_article_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DL_MODEL_DIR = PROJECT_ROOT / "models" / "distilbert"
DEFAULT_ML_MODEL_DIR = PROJECT_ROOT / "models"


def _validate_text_inputs(
    headline: str | None,
    article: str | None,
) -> tuple[str, str]:
    if headline is not None and not isinstance(headline, str):
        raise TypeError("headline must be a string or None.")
    if article is not None and not isinstance(article, str):
        raise TypeError("article must be a string or None.")
    normalized_headline = headline or ""
    normalized_article = article or ""
    if not normalized_headline.strip() and not normalized_article.strip():
        raise ValueError("Provide a non-empty headline, article, or both.")
    return normalized_headline, normalized_article


def _ready_distilbert_path(model_dir: Path) -> bool:
    has_weights = (model_dir / "model.safetensors").is_file() or (
        model_dir / "pytorch_model.bin"
    ).is_file()
    has_tokenizer = (model_dir / "tokenizer.json").is_file() or (
        model_dir / "vocab.txt"
    ).is_file()
    return (
        (model_dir / "config.json").is_file()
        and (model_dir / "tokenizer_config.json").is_file()
        and has_weights
        and has_tokenizer
        and (model_dir / "dl_metrics.json").is_file()
    )


def _classical_recommendation(model_dir: Path) -> tuple[str | None, str | None]:
    metrics_path = model_dir / "ml_metrics.json"
    if not metrics_path.is_file():
        return None, f"Classical ML metrics not found: {metrics_path}"
    report = json.loads(metrics_path.read_text(encoding="utf-8"))
    selected_model = report.get("selected_model")
    if not isinstance(selected_model, str):
        return None, "Classical ML report has no selected_model."
    if not (model_dir / f"{selected_model}.joblib").is_file():
        return None, f"Selected classical model file is missing: {selected_model}.joblib"
    return selected_model, None


def get_model_availability(
    dl_model_dir: str | Path = DEFAULT_DL_MODEL_DIR,
    ml_model_dir: str | Path = DEFAULT_ML_MODEL_DIR,
) -> dict[str, Any]:
    """Report which trained predictors are loadable and which validation chose."""
    dl_path = Path(dl_model_dir).resolve()
    ml_path = Path(ml_model_dir).resolve()
    ml_model, ml_error = _classical_recommendation(ml_path)
    if lightweight_mode_enabled():
        return {
            "classical_ml": {
                "available": ml_model is not None,
                "model": ml_model,
                "reason": ml_error,
            },
            "distilbert": {
                "available": False,
                "reason": "Disabled by lightweight deployment mode.",
            },
            "recommended_default_model": ml_model,
        }
    availability: dict[str, Any] = {
        "classical_ml": {
            "available": ml_model is not None,
            "model": ml_model,
            "reason": ml_error,
        },
        "distilbert": {"available": False, "reason": None},
    }
    if not _ready_distilbert_path(dl_path):
        availability["distilbert"]["reason"] = (
            f"Completed DistilBERT files are missing or incomplete: {dl_path}"
        )
    else:
        try:
            _load_distilbert(str(dl_path))
            availability["distilbert"]["available"] = True
        except (ImportError, OSError, RuntimeError) as error:
            availability["distilbert"]["reason"] = str(error)

    recommended = ml_model
    distil_metrics_path = dl_path / "dl_metrics.json"
    if availability["distilbert"]["available"] and distil_metrics_path.is_file():
        report = json.loads(distil_metrics_path.read_text(encoding="utf-8"))
        preferred = report.get("default_model_recommendation", {}).get("model")
        if preferred == "distilbert":
            recommended = "distilbert"
    availability["recommended_default_model"] = recommended
    return availability


@lru_cache(maxsize=1)
def _load_distilbert(model_dir_string: str):
    try:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
    except ImportError as error:
        raise ImportError(
            "DistilBERT inference dependencies are not installed. "
            "Install backend\\requirements-dl.txt to enable Deep Learning."
        ) from error

    model_dir = Path(model_dir_string)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        model_dir,
        local_files_only=True,
        use_safetensors=True,
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    model.eval()
    try:
        import os
        import torch as torch_module
        torch_module.set_num_threads(
            max(1, min(4, os.cpu_count() or 1))
        )
    except (RuntimeError, AttributeError, TypeError):
        pass
    return torch, tokenizer, model, device


def predict_news_dl(
    headline: str | None = None,
    article: str | None = None,
    model_dir: str | Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    """Classify text with the locally saved DistilBERT model."""
    started = perf_counter()
    headline, article = _validate_text_inputs(headline, article)
    if lightweight_mode_enabled():
        raise FileNotFoundError(
            "DistilBERT is disabled by lightweight deployment mode."
        )

    root = Path(model_dir).resolve()
    if not _ready_distilbert_path(root):
        raise FileNotFoundError(
            f"DistilBERT model not found or incomplete at {root}; "
            "the fine-tuned weights, tokenizer, and dl_metrics.json are required."
        )
    combined_text = combine_article_text(headline, article)
    if not combined_text.strip():
        raise ValueError("The submitted text contains no usable content after cleaning.")

    torch, tokenizer, model, device = _load_distilbert(str(root))
    max_length = int(getattr(model.config, "factora_max_length", 256))
    full_tokens = tokenizer(
        combined_text,
        add_special_tokens=True,
        truncation=False,
    )["input_ids"]
    truncated = len(full_tokens) > max_length
    inputs = tokenizer(
        combined_text,
        return_tensors="pt",
        truncation=True,
        max_length=max_length,
        padding=False,
        add_special_tokens=True,
    )
    inputs = {key: value.to(device) for key, value in inputs.items()}
    with torch.inference_mode():
        logits = model(**inputs).logits
        probabilities = torch.softmax(logits.float(), dim=-1)[0].cpu().numpy()

    predicted_label = int(np.argmax(probabilities))
    label = CLASS_NAMES[predicted_label]
    headline_only = bool(headline.strip()) and not article.strip()
    article_only = bool(article.strip()) and not headline.strip()
    limitations = [
        "This is a machine-learning classification, not a fact-check or guarantee of truth.",
        "Model confidence is not a calibrated measure of factual correctness.",
        "The model was trained on a historical dataset and may not generalize to current events or other domains.",
    ]
    if headline_only:
        limitations.append(
            "Headline-only input provides limited context; article claims and supporting evidence were not analyzed."
        )
    if truncated:
        limitations.append(
            f"Input was truncated to its first {max_length} WordPieces; later article content was not analyzed."
        )

    return {
        "prediction": label,
        "label": predicted_label,
        "probabilities": {
            CLASS_NAMES[index]: float(probabilities[index])
            for index in range(len(probabilities))
        },
        "confidence": float(probabilities[predicted_label]),
        "probability_fake": float(probabilities[0]),
        "probability_real": float(probabilities[1]),
        "model": "distilbert",
        "model_display_name": "DistilBERT",
        "input_type": (
            "headline_only"
            if headline_only
            else "article_only"
            if article_only
            else "headline_and_article"
        ),
        "input_truncated": truncated,
        "max_input_length_wordpieces": max_length,
        "processing_time_ms": (perf_counter() - started) * 1000,
        "limitations": limitations,
    }


def predict_news_with_fallback(
    headline: str | None = None,
    article: str | None = None,
    dl_model_dir: str | Path = DEFAULT_DL_MODEL_DIR,
    ml_model_dir: str | Path = DEFAULT_ML_MODEL_DIR,
) -> dict[str, Any]:
    """Use the validation-recommended model and transparently fall back if needed."""
    started = perf_counter()
    headline, article = _validate_text_inputs(headline, article)

    dl_path = Path(dl_model_dir).resolve()
    ml_path = Path(ml_model_dir).resolve()
    if lightweight_mode_enabled():
        result = predict_news_ml(
            headline=headline,
            article=article,
            model_dir=ml_path,
        )
        result["probability_fake"] = result["probabilities"]["potentially_fake"]
        result["probability_real"] = result["probabilities"]["potentially_real"]
        result["processing_time_ms"] = (perf_counter() - started) * 1000
        result["fallback"] = True
        result["fallback_reason"] = (
            "DistilBERT is disabled by lightweight deployment mode."
        )
        return result
    try:
        if not _ready_distilbert_path(dl_path):
            raise FileNotFoundError(
                f"DistilBERT model not found or incomplete at {dl_path}"
            )
        report = json.loads((dl_path / "dl_metrics.json").read_text(encoding="utf-8"))
        preferred_model = report.get("default_model_recommendation", {}).get("model")
        if preferred_model != "distilbert":
            raise RuntimeError(
                "Validation selected the classical ML model as the default; "
                "DistilBERT remains available for explicit evaluation."
            )
        result = predict_news_dl(headline, article, dl_path)
        result["processing_time_ms"] = (perf_counter() - started) * 1000
        result["fallback"] = False
        return result
    except (ImportError, FileNotFoundError, OSError, RuntimeError, json.JSONDecodeError) as error:
        result = predict_news_ml(
            headline=headline,
            article=article,
            model_dir=ml_path,
        )
        result["probability_fake"] = result["probabilities"]["potentially_fake"]
        result["probability_real"] = result["probabilities"]["potentially_real"]
        result["processing_time_ms"] = (perf_counter() - started) * 1000
        result["fallback"] = True
        result["fallback_reason"] = str(error)
        return result
