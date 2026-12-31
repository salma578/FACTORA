"""FACTORA REST API routes."""

from datetime import datetime, timezone
from importlib.util import find_spec
from pathlib import Path

from flask import Blueprint, current_app, jsonify

from backend.services.model_service import get_model_comparison, get_model_status
from backend.services.prediction_service import predict_compare, predict_one
from backend.utils.validation import validate_compare_payload, validate_news_payload


api = Blueprint("api", __name__)


@api.get("/healthz")
def liveness():
    return jsonify({"status": "ok"}), 200


@api.get("/")
def root():
    return jsonify(
        {
            "application": "FACTORA",
            "backend_status": "running",
            "api_version": current_app.config["API_VERSION"],
            "server_running": True,
        }
    )


@api.get("/api/health")
def health():
    status = get_model_status()
    database_manager = current_app.extensions.get(
        "factora_database_manager"
    )
    database_status = (
        database_manager.status()
        if database_manager
        else {"enabled": False, "connected": False, "available": False}
    )
    news_status = current_app.extensions.get(
        "factora_news_service"
    ).status() if current_app.extensions.get("factora_news_service") else {
        "configured": False,
        "enabled": False,
        "availability_status": "not_configured",
    }
    explainability_available = any(
        item["available"] and item["type"] == "ML"
        for item in status["models"]
    )
    project_root = Path(__file__).resolve().parents[2]
    tfidf_available = (
        project_root / "data" / "processed" / "tfidf_pipeline.joblib"
    ).is_file()
    pdf_available = find_spec("reportlab") is not None
    classical_available = any(
        model in status["available_model_ids"]
        for model in (
            "logistic_regression",
            "multinomial_naive_bayes",
            "linear_svm_calibrated",
        )
    )
    return jsonify(
        {
            "status": "ok",
            "api_version": current_app.config["API_VERSION"],
            "services": {
                "classical_ml": {
                    "status": "available" if classical_available else "unavailable",
                    "available_models": [
                        model
                        for model in status["available_model_ids"]
                        if model != "distilbert"
                    ],
                },
                "distilbert": {
                    "status": (
                        "available"
                        if "distilbert" in status["available_model_ids"]
                        else "unavailable"
                    ),
                },
                "news_api": {
                    "status": news_status["availability_status"],
                    "configured": news_status["configured"],
                    "enabled": news_status["enabled"],
                    "provider": news_status.get("provider"),
                    "provider_attribution": news_status.get(
                        "provider_attribution"
                    ),
                },
                "mongodb": {
                    "status": (
                        "available"
                        if database_status["available"]
                        else "unavailable"
                    ),
                    "database_name": (
                        database_status.get("database_name")
                        if "database_name" in database_status
                        else None
                    ),
                },
                "explainable_ai": {
                    "status": (
                        "available"
                        if explainability_available
                        else "degraded"
                    ),
                },
                "tfidf": {
                    "status": "available" if tfidf_available else "unavailable",
                },
                "pdf_reports": {
                    "status": "available" if pdf_available else "unavailable",
                },
            },
            "model_availability": {
                "available_models": status["available_model_ids"],
                "default_model": status["default_model"],
            },
            "database": {
                "enabled": database_status["enabled"],
                "connected": database_status["connected"],
                "available": database_status["available"],
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


@api.get("/api/models")
def models():
    status = get_model_status()
    return jsonify(
        {
            "api_version": current_app.config["API_VERSION"],
            "default_model": status["default_model"],
            "models": status["models"],
        }
    )


@api.post("/api/predict")
def predict():
    headline, article, model = validate_news_payload(
        current_app.config["MAX_TEXT_LENGTH"]
    )
    result = predict_one(headline, article, model)
    return jsonify(result), 200


@api.get("/api/model-comparison")
def model_comparison():
    return jsonify(get_model_comparison()), 200


@api.get("/api/models/metrics")
def model_metrics_alias():
    return jsonify(get_model_comparison()), 200


@api.post("/api/predict/compare")
def predict_multiple():
    headline, article, models = validate_compare_payload(
        current_app.config["MAX_TEXT_LENGTH"]
    )
    result = predict_compare(headline, article, models)
    return jsonify(result), 200
