"""Prediction orchestration and API response normalization."""

import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from backend.config import lightweight_mode_enabled
from backend.dl_predictor import (
    DEFAULT_DL_MODEL_DIR,
    predict_news_dl,
)
from backend.errors import APIError
from backend.ml_predictor import DEFAULT_MODEL_DIR, predict_news as predict_news_ml
from backend.services.model_service import (
    DL_MODEL_ID,
    ML_MODEL_IDS,
    get_default_model,
)
from backend.model_constants import MODEL_NAMES


def _selected_ml_model(ml_dir: Path) -> str:
    metrics_path = ml_dir / "ml_metrics.json"
    if not metrics_path.is_file():
        return "linear_svm_calibrated"
    try:
        report = json.loads(metrics_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "linear_svm_calibrated"
    selected = report.get("selected_model")
    return str(selected) if selected in ML_MODEL_IDS else "linear_svm_calibrated"


def _predict_ml(
    headline: str,
    article: str,
    requested_model: str,
    ml_dir: Path,
) -> tuple[dict[str, Any], bool, str | None]:
    candidates = [requested_model]
    selected = _selected_ml_model(ml_dir)
    for candidate in (selected, "linear_svm_calibrated"):
        if candidate not in candidates:
            candidates.append(candidate)
    last_error: Exception | None = None
    for index, model_id in enumerate(candidates):
        try:
            result = predict_news_ml(
                headline=headline,
                article=article,
                model_name=model_id,
                model_dir=ml_dir,
            )
            return result, index > 0, (
                f"Requested model {requested_model} was unavailable; "
                f"used {model_id}."
                if index > 0
                else None
            )
        except (FileNotFoundError, OSError, RuntimeError, ValueError) as error:
            last_error = error
    raise APIError(
        503,
        "model_unavailable",
        "No requested or fallback classical ML model is available.",
    ) from last_error


def _predict_distilbert(
    headline: str,
    article: str,
    ml_dir: Path,
    dl_dir: Path,
) -> tuple[dict[str, Any], bool, str | None]:
    try:
        result = predict_news_dl(
            headline=headline,
            article=article,
            model_dir=dl_dir,
        )
        return result, False, None
    except (FileNotFoundError, ImportError, OSError, RuntimeError) as error:
        selected = _selected_ml_model(ml_dir)
        result, fallback, fallback_reason = _predict_ml(
            headline,
            article,
            selected,
            ml_dir,
        )
        return result, True, f"DistilBERT unavailable: {error}. {fallback_reason or ''}".strip()


def predict_one(
    headline: str,
    article: str,
    requested_model: str,
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    started = perf_counter()
    lightweight = lightweight_mode_enabled()
    default_model = (
        _selected_ml_model(ml_dir)
        if lightweight
        else get_default_model(ml_dir, dl_dir)
    )
    if lightweight and requested_model not in {"auto", default_model}:
        raise APIError(
            503,
            "model_unavailable",
            (
                "Lightweight deployment mode supports only the validation-selected "
                f"classical model ({default_model}); DistilBERT and other models are disabled."
            ),
        )
    fallback = False
    fallback_reason = None
    if requested_model == "auto":
        if default_model == DL_MODEL_ID:
            result, fallback, fallback_reason = _predict_distilbert(
                headline,
                article,
                ml_dir,
                dl_dir,
            )
        else:
            result, fallback, fallback_reason = _predict_ml(
                headline,
                article,
                default_model,
                ml_dir,
            )
    elif requested_model == DL_MODEL_ID:
        result, fallback, fallback_reason = _predict_distilbert(
            headline,
            article,
            ml_dir,
            dl_dir,
        )
    else:
        result, fallback, fallback_reason = _predict_ml(
            headline,
            article,
            requested_model,
            ml_dir,
        )

    actual_model = str(result["model"])
    model_type = "DL" if actual_model == DL_MODEL_ID else "ML"
    display_name = (
        "DistilBERT"
        if actual_model == DL_MODEL_ID
        else MODEL_NAMES[actual_model]
    )
    return {
        "request_id": str(uuid4()),
        "prediction": result["prediction"],
        "label": result["label"],
        "probabilities": result["probabilities"],
        "fake_news_probability": result["probabilities"]["potentially_fake"],
        "real_news_probability": result["probabilities"]["potentially_real"],
        "confidence": result["confidence"],
        "requested_model": requested_model,
        "actual_model": actual_model,
        "model_display_name": display_name,
        "model_type": model_type,
        "input_type": result["input_type"],
        "processing_time_ms": (perf_counter() - started) * 1000,
        "input_truncated": result.get("input_truncated", False),
        "fallback": fallback,
        "fallback_reason": fallback_reason,
        "limitations": result.get("limitations", []),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def predict_compare(
    headline: str,
    article: str,
    requested_models: list[str],
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    started = perf_counter()
    if not requested_models:
        if lightweight_mode_enabled():
            selected = _selected_ml_model(ml_dir)
            requested_models = [
                selected
            ] if (ml_dir / f"{selected}.joblib").is_file() else []
        else:
            requested_models = [
                item
                for item in (*ML_MODEL_IDS, DL_MODEL_ID)
                if (ml_dir / f"{item}.joblib").is_file()
                or item == DL_MODEL_ID
            ]
    predictions = []
    unavailable = []
    for model_id in requested_models:
        try:
            prediction = predict_one(
                headline,
                article,
                model_id,
                ml_dir,
                dl_dir,
            )
            predictions.append(prediction)
        except APIError as error:
            unavailable.append(
                {
                    "model": model_id,
                    "reason": error.message,
                }
            )
    labels = [item["label"] for item in predictions]
    agreement = "agree" if labels and len(set(labels)) == 1 else "disagree"
    return {
        "request_id": str(uuid4()),
        "predictions": predictions,
        "unavailable_models": unavailable,
        "model_agreement": agreement,
        "agreement_note": (
            "Agreement between models does not prove that news is true or false."
        ),
        "processing_time_ms": (perf_counter() - started) * 1000,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
