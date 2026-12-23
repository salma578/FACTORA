"""Explainable AI REST API routes."""

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify

from backend.services.explanation_service import (
    explain_compare,
    explain_prediction,
    explanation_status,
)
from backend.services.keyword_highlighter import linguistic_analysis
from backend.utils.validation import (
    validate_analyze_payload,
    validate_explain_compare_payload,
    validate_explanation_payload,
)


explanation_api = Blueprint("explanation_api", __name__)


@explanation_api.get("/api/explain/status")
def explain_status():
    return jsonify(explanation_status()), 200


@explanation_api.post("/api/explain")
def explain():
    headline, article, model, method, top_features, lime_samples = (
        validate_explanation_payload(current_app.config["MAX_TEXT_LENGTH"])
    )
    result = explain_prediction(
        headline=headline,
        article=article,
        requested_model=model,
        method=method,
        top_features=top_features,
        lime_samples=lime_samples,
        occlusion_batch_size=current_app.config[
            "XAI_DL_OCCLUSION_BATCH_SIZE"
        ],
        timeout_seconds=current_app.config["XAI_TIMEOUT_SECONDS"],
    )
    return jsonify(result), 200


@explanation_api.post("/api/explain/compare")
def explain_multiple():
    headline, article, models, top_features = (
        validate_explain_compare_payload(
            current_app.config["MAX_TEXT_LENGTH"]
        )
    )
    result = explain_compare(
        headline=headline,
        article=article,
        requested_models=models,
        top_features=top_features,
    )
    return jsonify(result), 200


@explanation_api.post("/api/analyze/text")
def analyze_text():
    headline, article = validate_analyze_payload(
        current_app.config["MAX_TEXT_LENGTH"]
    )
    return jsonify(
        {
            "analysis": linguistic_analysis(headline, article),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "limitations": [
                "These are descriptive language statistics.",
                "They do not establish factual truth or misinformation.",
            ],
        }
    ), 200
