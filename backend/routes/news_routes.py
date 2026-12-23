"""News retrieval and real-time verification routes."""

from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from flask import Blueprint, current_app, jsonify
from flask import g

from backend.ml_predictor import DEFAULT_MODEL_DIR
from backend.dl_predictor import DEFAULT_DL_MODEL_DIR
from backend.services.verification_service import verify_news
from backend.services.explanation_service import explain_prediction
from backend.errors import APIError
from backend.utils.validation import (
    validate_latest_params,
    validate_search_payload,
    validate_verify_payload,
)
from backend.routes.auth_routes import login_required


news_api = Blueprint("news_api", __name__)


def _service():
    return current_app.extensions["factora_news_service"]


@news_api.get("/api/news/status")
def news_status():
    return jsonify(_service().status()), 200


@news_api.post("/api/news/search")
def news_search():
    query, language, max_results, from_date, to_date, sort_by = (
        validate_search_payload(
            current_app.config["MAX_TEXT_LENGTH"],
            current_app.config["NEWS_API_MAX_RESULTS"],
        )
    )
    started = perf_counter()
    result = _service().search(
        query=query,
        language=language,
        max_results=max_results,
        from_date=from_date,
        to_date=to_date,
        sort_by=sort_by,
    )
    result["processing_time_ms"] = (perf_counter() - started) * 1000
    result["retrieval_timestamp"] = datetime.now(timezone.utc).isoformat()
    return jsonify(result), 200


@news_api.post("/api/verify")
@login_required
def verify():
    (
        headline,
        article,
        model,
        language,
        max_results,
        include_explanation,
        explanation_method,
        save_history,
        allow_duplicate,
        retrieve_news,
    ) = validate_verify_payload(
        current_app.config["MAX_TEXT_LENGTH"],
        current_app.config["NEWS_API_MAX_RESULTS"],
    )
    result = verify_news(
        headline=headline,
        article=article,
        model=model,
        language=language,
        max_results=max_results,
        news_service=_service(),
        ml_dir=DEFAULT_MODEL_DIR,
        dl_dir=DEFAULT_DL_MODEL_DIR,
        retrieve_news=retrieve_news,
    )
    if include_explanation:
        try:
            result["explanation"] = explain_prediction(
                headline=headline,
                article=article,
                requested_model=model,
                method=explanation_method,
            )
        except (APIError, OSError, RuntimeError, ValueError) as error:
            result["explanation_error"] = {
                "code": (
                    error.code
                    if isinstance(error, APIError)
                    else "explanation_failed"
                ),
                "message": str(error),
            }
    history_service = current_app.extensions.get("factora_history_service")
    if save_history and history_service:
        history_result = history_service.save(
            headline=headline,
            article=article,
            result=result,
            explanation=result.get("explanation"),
            allow_duplicate=allow_duplicate,
            user_id=g.factora_user["id"],
        )
        result["history_saved"] = history_result["history_saved"]
        result["history_warning"] = history_result["history_warning"]
        result["duplicate_record"] = history_result["duplicate"]
        if history_result["history_saved"]:
            record = history_result.get("record")
            if record:
                result["verification_id"] = record["verification_id"]
    else:
        result["history_saved"] = False
        result["history_warning"] = (
            "History storage was disabled for this request."
            if not save_history
            else "Database history service is unavailable."
        )
        result["duplicate_record"] = False
    request_id = str(uuid4())
    prediction = {
        "classification": result["ai_prediction"],
        "label": result.get("label"),
        "confidence": result.get("ai_confidence"),
        "probabilities": {
            "potentially_fake": result.get("fake_news_probability"),
            "potentially_real": result.get("real_news_probability"),
        },
        "requested_model": result.get("requested_model"),
        "actual_model": result["actual_model"],
        "fallback_used": result.get("fallback", False),
        "fallback_reason": result.get("fallback_reason"),
    }
    explanation_result = result.get("explanation")
    explanation_payload = (
        {
            "status": "available",
            "prediction": explanation_result.get("prediction"),
            "method": explanation_result.get("explanation_method"),
            "target_class": explanation_result.get("explanation_target_class"),
            "important_features": explanation_result.get(
                "important_features",
                [],
            ),
            "summary": explanation_result.get("explanation_summary"),
            "explanation_summary": explanation_result.get(
                "explanation_summary"
            ),
            "highlighted_text_spans": explanation_result.get(
                "highlighted_text_spans",
                [],
            ),
            "processing_time_ms": explanation_result.get(
                "explanation_processing_time_ms"
            ),
            "limitations": explanation_result.get("limitations", []),
        }
        if explanation_result
        else {
            "status": "unavailable",
            "method": None,
            "important_features": [],
            "summary": None,
            "limitations": (
                [result["explanation_error"]["message"]]
                if result.get("explanation_error")
                else []
            ),
        }
    )
    result.update(
        {
            "success": True,
            "request_id": request_id,
            "headline": headline,
            "article": article,
            "input_type": (
                "headline_only"
                if headline.strip() and not article.strip()
                else "article_only"
                if article.strip() and not headline.strip()
                else "headline_and_article"
            ),
            "prediction": prediction,
            "news_verification": {
                "status": result["evidence_status"],
                "related_articles": result.get("retrieved_articles", []),
                "source_count": result.get("number_of_distinct_sources", 0),
                "generated_search_queries": result.get(
                    "generated_search_queries",
                    [],
                ),
                "retrieval_timestamp": result.get("verification_timestamp"),
            },
            "explanation": explanation_payload,
            "history": {
                "saved": result.get("history_saved", False),
                "warning": result.get("history_warning"),
                "duplicate": result.get("duplicate_record", False),
            },
            "warnings": (
                [result["explanation_error"]["message"]]
                if result.get("explanation_error")
                else []
            ),
            "limitations": result.get("system_limitations", []),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "processing_time_ms": result.get("processing_duration_ms"),
        }
    )
    report_service = current_app.extensions.get("factora_report_service")
    if report_service:
        result["report_snapshot_id"] = report_service.create_snapshot(
            result,
            g.factora_user["id"],
        )
    return jsonify(result), 200


@news_api.get("/api/news/latest")
def latest_news():
    category, country, max_results = validate_latest_params(
        current_app.config["NEWS_API_MAX_RESULTS"]
    )
    started = perf_counter()
    result = _service().latest(
        category=category,
        country=country,
        max_results=max_results,
    )
    result["processing_time_ms"] = (perf_counter() - started) * 1000
    result["retrieval_timestamp"] = datetime.now(timezone.utc).isoformat()
    return jsonify(result), 200


@news_api.get("/api/news")
def latest_news_alias():
    return latest_news()
