"""Orchestrate model explanations, highlights, and linguistic analysis."""

from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from backend.dl_predictor import DEFAULT_DL_MODEL_DIR
from backend.model_constants import MODEL_NAMES
from backend.errors import APIError
from backend.ml_predictor import DEFAULT_MODEL_DIR, load_pipeline
from backend.text_normalization import combine_article_text
from backend.services.dl_explainer import explain_distilbert
from backend.services.explanation_summary import build_explanation_summary
from backend.services.keyword_highlighter import (
    build_highlight_spans,
    linguistic_analysis,
)
from backend.services.ml_explainer import (
    explain_calibrated_svm,
    explain_direct,
    explain_lime,
)
from backend.services.model_service import get_model_status
from backend.services.prediction_service import predict_one
ML_MODELS = set(MODEL_NAMES)
DL_MODEL = "distilbert"


def explanation_status() -> dict[str, Any]:
    status = get_model_status()
    return {
        "available_methods": {
            "logistic_regression": ["direct", "lime"],
            "multinomial_naive_bayes": ["direct", "lime"],
            "linear_svm_calibrated": ["direct", "lime"],
            "distilbert": ["occlusion"],
        },
        "default_methods": {
            "logistic_regression": "direct",
            "multinomial_naive_bayes": "direct",
            "linear_svm_calibrated": "direct",
            "distilbert": "occlusion",
        },
        "supported_models": [
            "logistic_regression",
            "multinomial_naive_bayes",
            "linear_svm_calibrated",
            "distilbert",
        ],
        "model_availability": {
            item["id"]: item["available"] for item in status["models"]
        },
        "limitations": [
            "SHAP is not implemented because generic SHAP explainers are not "
            "practical for this local DistilBERT setup.",
            "LIME is a lightweight local perturbation approximation.",
            "DistilBERT uses token occlusion, not attention weights.",
            "Explanations describe model behavior, not factual truth.",
        ],
    }


def _explain_ml(
    model_id: str,
    pipeline,
    text: str,
    target_class: int,
    method: str,
    top_features: int,
    lime_samples: int,
) -> dict[str, Any]:
    if method == "lime":
        return explain_lime(
            pipeline,
            text,
            target_class,
            top_features,
            lime_samples,
        )
    if model_id == "linear_svm_calibrated":
        return explain_calibrated_svm(
            pipeline,
            text,
            target_class,
            top_features,
        )
    return explain_direct(
        pipeline,
        text,
        target_class,
        top_features,
    )


def explain_prediction(
    headline: str,
    article: str,
    requested_model: str = "auto",
    method: str = "auto",
    top_features: int = 15,
    lime_samples: int = 100,
    occlusion_batch_size: int = 8,
    timeout_seconds: float = 120.0,
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    started = perf_counter()
    prediction = predict_one(
        headline,
        article,
        requested_model,
        ml_dir,
        dl_dir,
    )
    actual_model = prediction["actual_model"]
    target_class = int(prediction["label"])
    combined_text = combine_article_text(headline, article)
    original_text = "\n".join(
        part for part in (headline, article) if part
    )
    if method == "auto":
        method = "occlusion" if actual_model == DL_MODEL else "direct"
    if method == "shap":
        raise APIError(
            400,
            "unsupported_explanation_method",
            "SHAP is not implemented for this local Phase 8 configuration.",
        )

    if actual_model == DL_MODEL:
        if method != "occlusion":
            raise APIError(
                400,
                "unsupported_explanation_method",
                "DistilBERT supports only token occlusion.",
            )
        explanation = explain_distilbert(
            combined_text,
            dl_dir,
            target_class,
            top_features,
            occlusion_batch_size,
            timeout_seconds,
        )
    else:
        if method not in {"direct", "lime"}:
            raise APIError(
                400,
                "unsupported_explanation_method",
                f"{actual_model} supports direct or lime explanations.",
            )
        pipeline = load_pipeline(actual_model, ml_dir)
        explanation = _explain_ml(
            actual_model,
            pipeline,
            combined_text,
            target_class,
            method,
            top_features,
            lime_samples,
        )

    if perf_counter() - started > timeout_seconds:
        raise APIError(
            503,
            "explanation_timeout",
            "Explanation exceeded the configured time limit.",
        )
    features = explanation["features"]
    highlights = build_highlight_spans(combined_text, features)
    display_name = (
        "DistilBERT"
        if actual_model == DL_MODEL
        else MODEL_NAMES[actual_model]
    )
    summary = build_explanation_summary(
        prediction["prediction"],
        display_name,
        prediction["confidence"],
        features,
        explanation["method"],
    )
    return {
        "explanation_id": str(uuid4()),
        "prediction": prediction["prediction"],
        "label": prediction["label"],
        "confidence": prediction["confidence"],
        "fake_news_probability": prediction["fake_news_probability"],
        "real_news_probability": prediction["real_news_probability"],
        "requested_model": requested_model,
        "actual_model": actual_model,
        "model_display_name": display_name,
        "explanation_method": explanation["method"],
        "explanation_target_class": explanation["target_class"],
        "important_features": features,
        "features_toward_fake": (
            [
                item
                for item in features
                if item["direction"] == "toward_target"
            ]
            if target_class == 0
            else [
                item
                for item in features
                if item["direction"] == "toward_opposite"
            ]
        ),
        "features_toward_real": (
            [
                item
                for item in features
                if item["direction"] == "toward_target"
            ]
            if target_class == 1
            else [
                item
                for item in features
                if item["direction"] == "toward_opposite"
            ]
        ),
        "highlighted_text_spans": highlights,
        "original_text": original_text,
        "analyzed_text": combined_text,
        "explanation_summary": summary,
        "baseline": explanation.get("baseline"),
        "score": explanation.get("score"),
        "reconstruction": explanation.get("reconstruction"),
        "fidelity": explanation.get("fidelity"),
        "input_truncated": explanation.get("input_truncated", False),
        "analyzed_token_count": explanation.get("analyzed_token_count"),
        "full_token_count": explanation.get("full_token_count"),
        "explanation_processing_time_ms": (
            perf_counter() - started
        ) * 1000,
        "model_fallback": prediction["fallback"],
        "fallback_reason": prediction["fallback_reason"],
        "limitations": explanation.get("limitations", []),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def explain_compare(
    headline: str,
    article: str,
    requested_models: list[str],
    top_features: int = 15,
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    started = perf_counter()
    results = []
    unavailable = []
    for model_id in requested_models:
        try:
            results.append(
                explain_prediction(
                    headline=headline,
                    article=article,
                    requested_model=model_id,
                    method="auto",
                    top_features=top_features,
                    lime_samples=100,
                    ml_dir=ml_dir,
                    dl_dir=dl_dir,
                )
            )
        except APIError as error:
            unavailable.append({"model": model_id, "reason": error.message})
    feature_sets = {
        item["actual_model"]: {
            feature["feature"] for feature in item["important_features"]
        }
        for item in results
    }
    common = set.intersection(*feature_sets.values()) if feature_sets else set()
    return {
        "explanation_id": str(uuid4()),
        "models": results,
        "unavailable_models": unavailable,
        "common_influential_features": sorted(common),
        "comparison_limitations": [
            "Raw contribution magnitudes are not compared across methods.",
            "Feature sets may differ because explanation methods are model-specific.",
        ],
        "processing_time_ms": (perf_counter() - started) * 1000,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
