"""Model availability, metadata, and measured evaluation metrics."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.dl_predictor import (
    DEFAULT_DL_MODEL_DIR,
    get_model_availability,
)
from backend.config import lightweight_mode_enabled
from backend.ml_predictor import DEFAULT_MODEL_DIR
from backend.model_constants import MODEL_NAMES


ML_MODEL_IDS = tuple(MODEL_NAMES)
DL_MODEL_ID = "distilbert"


@lru_cache(maxsize=4)
def _read_json(path_string: str) -> dict[str, Any]:
    path = Path(path_string)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _model_file_available(model_id: str, ml_dir: Path) -> bool:
    return (ml_dir / f"{model_id}.joblib").is_file()


def get_default_model(
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> str:
    if lightweight_mode_enabled():
        ml_report = _read_json(str(ml_dir / "ml_metrics.json"))
        selected = ml_report.get("selected_model")
        return str(selected) if selected in ML_MODEL_IDS else "linear_svm_calibrated"
    dl_report = _read_json(str(dl_dir / "dl_metrics.json"))
    preferred = dl_report.get("default_model_recommendation", {}).get("model")
    if preferred in {*ML_MODEL_IDS, DL_MODEL_ID}:
        return str(preferred)
    ml_report = _read_json(str(ml_dir / "ml_metrics.json"))
    selected = ml_report.get("selected_model")
    if selected in ML_MODEL_IDS:
        return str(selected)
    return "linear_svm_calibrated"


def get_model_status(
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    ml_report = _read_json(str(ml_dir / "ml_metrics.json"))
    selected_ml = ml_report.get("selected_model")
    lightweight = lightweight_mode_enabled()
    availability = (
        {
            "classical_ml": {
                "available": (
                    selected_ml in ML_MODEL_IDS
                    and _model_file_available(selected_ml, ml_dir)
                ),
                "model": selected_ml,
                "reason": None,
            },
            "distilbert": {
                "available": False,
                "reason": "Disabled by lightweight deployment mode.",
            },
        }
        if lightweight
        else get_model_availability(
            dl_model_dir=dl_dir,
            ml_model_dir=ml_dir,
        )
    )
    default_model = get_default_model(ml_dir, dl_dir)
    models = []
    for model_id in ML_MODEL_IDS:
        available = _model_file_available(model_id, ml_dir) and (
            not lightweight or model_id == default_model
        )
        models.append(
            {
                "id": model_id,
                "display_name": MODEL_NAMES[model_id],
                "type": "ML",
                "available": available,
                "is_default": model_id == default_model,
                "validation_selected": model_id == selected_ml,
                "limitations": [
                    "Machine-learning classification, not a fact-check.",
                    "Historical training data may not generalize to current events.",
                ],
            }
        )
    dl_available = bool(availability["distilbert"]["available"])
    models.append(
        {
            "id": DL_MODEL_ID,
            "display_name": "DistilBERT",
            "type": "DL",
            "available": dl_available,
            "is_default": default_model == DL_MODEL_ID,
            "validation_selected": default_model == DL_MODEL_ID,
            "limitations": [
                "Machine-learning classification, not a fact-check.",
                "Historical training data may not generalize to current events.",
                "Long inputs are truncated to the configured WordPiece limit.",
            ],
        }
    )
    return {
        "models": models,
        "default_model": default_model,
        "available_model_ids": [
            item["id"] for item in models if item["available"]
        ],
    }


def get_model_comparison(
    ml_dir: Path = DEFAULT_MODEL_DIR,
    dl_dir: Path = DEFAULT_DL_MODEL_DIR,
) -> dict[str, Any]:
    ml_report = _read_json(str(ml_dir / "ml_metrics.json"))
    dl_report = _read_json(str(dl_dir / "dl_metrics.json"))
    status = get_model_status(ml_dir, dl_dir)
    available_models = {
        item["id"]: item["available"] for item in status["models"]
    }
    model_entries = []
    for model_id in ML_MODEL_IDS:
        validation = ml_report.get("validation_metrics", {}).get(model_id)
        test_metrics = None
        held_out = ml_report.get("held_out_test_metrics", {})
        if held_out.get("evaluated_model") == model_id:
            test_metrics = held_out.get("metrics")
        model_path = ml_dir / f"{model_id}.joblib"
        model_entries.append(
            {
                "id": model_id,
                "display_name": MODEL_NAMES[model_id],
                "type": "ML",
                "available": available_models[model_id],
                "metrics": {
                    "validation": validation,
                    "held_out_test": test_metrics,
                    "inference_time_ms_per_article": None,
                    "model_size_bytes": model_path.stat().st_size if model_path.is_file() else None,
                },
                "evaluation_dataset": {
                    "split_sizes": ml_report.get("split_sizes"),
                    "test_used_for_tuning": (
                        ml_report.get("tuning", {}).get("test_used_for_tuning")
                    ),
                },
            }
        )
    dl_test = dl_report.get("test_metrics")
    dl_validation = dl_report.get("validation_metrics_best_checkpoint")
    dl_model_path = dl_dir / "model.safetensors"
    model_entries.append(
        {
            "id": DL_MODEL_ID,
            "display_name": "DistilBERT",
            "type": "DL",
            "available": bool(
                available_models[DL_MODEL_ID]
            ),
            "metrics": {
                "validation": dl_validation,
                "held_out_test": dl_test,
                "inference_time_ms_per_article": (
                    dl_test.get("inference_timing", {}).get(
                        "mean_milliseconds_per_article"
                    )
                    if dl_test
                    else None
                ),
                "model_size_bytes": (
                    dl_model_path.stat().st_size if dl_model_path.is_file() else None
                ),
            },
            "evaluation_dataset": {
                "split_sizes": dl_report.get("split_sizes"),
                "test_used_for_tuning": False,
            },
        }
    )
    return {
        "models": model_entries,
        "default_model": status["default_model"],
        "default_model_recommendation": (
            {"model": status["default_model"]}
            if lightweight_mode_enabled()
            else dl_report.get("default_model_recommendation")
            or {"model": status["default_model"]}
        ),
        "comparison_split": (
            dl_report.get("classical_ml_comparison", {}).get("comparison_split")
        ),
    }
