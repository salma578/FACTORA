"""Reusable request validation helpers."""

import re
from datetime import datetime, timezone
from typing import Any

from flask import request
from werkzeug.exceptions import RequestEntityTooLarge

from backend.errors import APIError


SUPPORTED_MODELS = {
    "auto",
    "distilbert",
    "logistic_regression",
    "multinomial_naive_bayes",
    "linear_svm_calibrated",
}


def _json_object() -> dict[str, Any]:
    if not request.is_json:
        raise APIError(
            415,
            "unsupported_media_type",
            "Use Content-Type: application/json.",
        )
    try:
        payload = request.get_json()
    except RequestEntityTooLarge as error:
        raise APIError(
            413,
            "request_too_large",
            "The request body exceeds the configured size limit.",
        ) from error
    except Exception as error:
        raise APIError(
            400,
            "invalid_json",
            "The request body contains invalid JSON.",
        ) from error
    if not isinstance(payload, dict):
        raise APIError(400, "invalid_request", "The JSON body must be an object.")
    return payload


def _text_field(payload: dict[str, Any], field: str) -> str:
    value = payload.get(field)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise APIError(
            400,
            "invalid_input",
            f"{field} must be a string.",
            {"field": field},
        )
    return value


def validate_news_payload(max_text_length: int) -> tuple[str, str, str]:
    payload = _json_object()
    headline = _text_field(payload, "headline")
    article = _text_field(payload, "article")
    if not headline.strip() and not article.strip():
        raise APIError(
            400,
            "missing_news_text",
            "Provide a non-empty headline, article, or both.",
        )
    for field, value in (("headline", headline), ("article", article)):
        if len(value) > max_text_length:
            raise APIError(
                400,
                "text_too_long",
                f"{field} exceeds the configured maximum length.",
                {
                    "field": field,
                    "maximum_characters": max_text_length,
                },
            )
    model = payload.get("model", "auto")
    if not isinstance(model, str):
        raise APIError(
            400,
            "invalid_model",
            "model must be a string.",
            {"field": "model"},
        )
    if model not in SUPPORTED_MODELS:
        raise APIError(
            400,
            "unsupported_model",
            f"Unsupported model identifier: {model}.",
            {"supported_models": sorted(SUPPORTED_MODELS)},
        )
    return headline, article, model


def validate_compare_payload(max_text_length: int) -> tuple[str, str, list[str]]:
    payload = _json_object()
    headline = _text_field(payload, "headline")
    article = _text_field(payload, "article")
    if not headline.strip() and not article.strip():
        raise APIError(
            400,
            "missing_news_text",
            "Provide a non-empty headline, article, or both.",
        )
    for field, value in (("headline", headline), ("article", article)):
        if len(value) > max_text_length:
            raise APIError(
                400,
                "text_too_long",
                f"{field} exceeds the configured maximum length.",
                {"field": field, "maximum_characters": max_text_length},
            )
    raw_models = payload.get("models")
    if raw_models is None:
        raw_models = payload.get("model")
    if raw_models is None:
        return headline, article, []
    if isinstance(raw_models, str):
        raw_models = [raw_models]
    if not isinstance(raw_models, list) or not raw_models:
        raise APIError(
            400,
            "invalid_models",
            "models must be a non-empty array of model identifiers.",
        )
    if any(not isinstance(item, str) for item in raw_models):
        raise APIError(
            400,
            "invalid_models",
            "Every model identifier must be a string.",
        )
    unsupported = sorted(set(raw_models) - SUPPORTED_MODELS)
    if unsupported:
        raise APIError(
            400,
            "unsupported_model",
            "One or more model identifiers are unsupported.",
            {"unsupported_models": unsupported},
        )
    if "auto" in raw_models:
        raise APIError(
            400,
            "unsupported_model",
            "The compare endpoint requires explicit model identifiers.",
        )
    return headline, article, raw_models


def validate_search_payload(
    max_text_length: int,
    max_results: int,
) -> tuple[str, str, int, str | None, str | None, str]:
    payload = _json_object()
    query = _text_field(payload, "query")
    if not query.strip():
        raise APIError(400, "missing_query", "Provide a non-empty search query.")
    if len(query) > min(max_text_length, 500):
        raise APIError(
            400,
            "query_too_long",
            "query exceeds the configured maximum length.",
        )
    language = payload.get("language", "en")
    if not isinstance(language, str) or not re.fullmatch(r"[a-z]{2}", language):
        raise APIError(400, "invalid_language", "language must be a two-letter code.")
    raw_max_results = payload.get("max_results", max_results)
    if isinstance(raw_max_results, bool) or not isinstance(raw_max_results, int):
        raise APIError(400, "invalid_max_results", "max_results must be an integer.")
    if raw_max_results < 1 or raw_max_results > max_results:
        raise APIError(
            400,
            "invalid_max_results",
            f"max_results must be between 1 and {max_results}.",
        )
    from_date = payload.get("from")
    to_date = payload.get("to")
    for field, value in (("from", from_date), ("to", to_date)):
        if value is not None and (
            not isinstance(value, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        ):
            raise APIError(
                400,
                "invalid_date",
                f"{field} must use YYYY-MM-DD.",
            )
    sort_by = payload.get("sort_by", "publishedAt")
    if sort_by not in {"relevancy", "popularity", "publishedAt"}:
        raise APIError(
            400,
            "invalid_sort_by",
            "sort_by must be relevancy, popularity, or publishedAt.",
        )
    return query, language, raw_max_results, from_date, to_date, sort_by


def validate_verify_payload(
    max_text_length: int,
    max_results: int,
) -> tuple[
    str,
    str,
    str,
    str,
    int,
    bool,
    str,
    bool,
    bool,
    bool,
]:
    headline, article, model = validate_news_payload(max_text_length)
    payload = _json_object()
    language = payload.get("language", "en")
    if not isinstance(language, str) or not re.fullmatch(r"[a-z]{2}", language):
        raise APIError(400, "invalid_language", "language must be a two-letter code.")
    raw_max_results = payload.get("max_results", max_results)
    if isinstance(raw_max_results, bool) or not isinstance(raw_max_results, int):
        raise APIError(400, "invalid_max_results", "max_results must be an integer.")
    if raw_max_results < 1 or raw_max_results > max_results:
        raise APIError(
            400,
            "invalid_max_results",
            f"max_results must be between 1 and {max_results}.",
        )
    include_explanation = payload.get(
        "include_explanation",
        payload.get("generate_explanation", False),
    )
    if not isinstance(include_explanation, bool):
        raise APIError(
            400,
            "invalid_include_explanation",
            "include_explanation must be a boolean.",
        )
    explanation_method = payload.get("explanation_method", "auto")
    if not isinstance(explanation_method, str):
        raise APIError(
            400,
            "invalid_explanation_method",
            "explanation_method must be a string.",
        )
    if explanation_method not in {
        "auto",
        "direct",
        "lime",
        "occlusion",
        "shap",
    }:
        raise APIError(
            400,
            "unsupported_explanation_method",
            "Unsupported explanation method.",
        )
    save_history = payload.get("save_history", True)
    if not isinstance(save_history, bool):
        raise APIError(
            400,
            "invalid_save_history",
            "save_history must be a boolean.",
        )
    allow_duplicate = payload.get("allow_duplicate", False)
    if not isinstance(allow_duplicate, bool):
        raise APIError(
            400,
            "invalid_allow_duplicate",
            "allow_duplicate must be a boolean.",
        )
    retrieve_news = payload.get("retrieve_news", True)
    if not isinstance(retrieve_news, bool):
        raise APIError(
            400,
            "invalid_retrieve_news",
            "retrieve_news must be a boolean.",
        )
    return (
        headline,
        article,
        model,
        language,
        raw_max_results,
        include_explanation,
        explanation_method,
        save_history,
        allow_duplicate,
        retrieve_news,
    )


def validate_explanation_payload(
    max_text_length: int,
) -> tuple[str, str, str, str, int, int]:
    payload = _json_object()
    headline = _text_field(payload, "headline")
    article = _text_field(payload, "article")
    if not headline.strip() and not article.strip():
        raise APIError(
            400,
            "missing_news_text",
            "Provide a non-empty headline, article, or both.",
        )
    for field, value in (("headline", headline), ("article", article)):
        if len(value) > max_text_length:
            raise APIError(
                400,
                "text_too_long",
                f"{field} exceeds the configured maximum length.",
            )
    model = payload.get("model", "auto")
    if model not in SUPPORTED_MODELS:
        raise APIError(
            400,
            "unsupported_model",
            "Unsupported model identifier.",
        )
    method = payload.get("method", "auto")
    if method not in {"auto", "direct", "lime", "occlusion", "shap"}:
        raise APIError(
            400,
            "unsupported_explanation_method",
            "Unsupported explanation method.",
        )
    top_features = payload.get("top_features", 15)
    if isinstance(top_features, bool) or not isinstance(top_features, int):
        raise APIError(
            400,
            "invalid_top_features",
            "top_features must be an integer.",
        )
    if top_features < 1 or top_features > 50:
        raise APIError(
            400,
            "invalid_top_features",
            "top_features must be between 1 and 50.",
        )
    lime_samples = payload.get("lime_samples", 100)
    if isinstance(lime_samples, bool) or not isinstance(lime_samples, int):
        raise APIError(
            400,
            "invalid_lime_samples",
            "lime_samples must be an integer.",
        )
    if lime_samples < 20 or lime_samples > 500:
        raise APIError(
            400,
            "invalid_lime_samples",
            "lime_samples must be between 20 and 500.",
        )
    return headline, article, model, method, top_features, lime_samples


def validate_explain_compare_payload(
    max_text_length: int,
) -> tuple[str, str, list[str], int]:
    headline, article, models = validate_compare_payload(max_text_length)
    payload = _json_object()
    top_features = payload.get("top_features", 15)
    if isinstance(top_features, bool) or not isinstance(top_features, int):
        raise APIError(
            400,
            "invalid_top_features",
            "top_features must be an integer.",
        )
    if top_features < 1 or top_features > 50:
        raise APIError(
            400,
            "invalid_top_features",
            "top_features must be between 1 and 50.",
        )
    return headline, article, models, top_features


def validate_analyze_payload(
    max_text_length: int,
) -> tuple[str, str]:
    payload = _json_object()
    headline = _text_field(payload, "headline")
    article = _text_field(payload, "article")
    if not headline.strip() and not article.strip():
        raise APIError(
            400,
            "missing_news_text",
            "Provide a non-empty headline, article, or both.",
        )
    for field, value in (("headline", headline), ("article", article)):
        if len(value) > max_text_length:
            raise APIError(
                400,
                "text_too_long",
                f"{field} exceeds the configured maximum length.",
            )
    return headline, article


def validate_history_params() -> dict[str, Any]:
    page = request.args.get("page", "1")
    page_size = request.args.get("page_size", "20")
    try:
        page = int(page)
        page_size = int(page_size)
    except (TypeError, ValueError) as error:
        raise APIError(
            400,
            "invalid_pagination",
            "page and page_size must be integers.",
        ) from error
    if page < 1 or page_size < 1 or page_size > 100:
        raise APIError(
            400,
            "invalid_pagination",
            "page must be positive and page_size must be 1-100.",
        )
    query = request.args.get("query", "")[:100]
    prediction = request.args.get("prediction", "")
    if prediction not in {"", "potentially_fake", "potentially_real"}:
        raise APIError(
            400,
            "invalid_prediction_filter",
            "Unsupported prediction filter.",
        )
    model = request.args.get("model", "")
    if model not in {
        "",
        "logistic_regression",
        "multinomial_naive_bayes",
        "linear_svm_calibrated",
        "distilbert",
    }:
        raise APIError(400, "invalid_model_filter", "Unsupported model filter.")
    bookmarked_value = request.args.get("bookmarked")
    bookmarked = None
    if bookmarked_value is not None:
        if bookmarked_value not in {"true", "false"}:
            raise APIError(
                400,
                "invalid_bookmark_filter",
                "bookmarked must be true or false.",
            )
        bookmarked = bookmarked_value == "true"
    sort = request.args.get("sort", "newest")
    if sort not in {"newest", "oldest", "confidence"}:
        raise APIError(400, "invalid_sort", "Unsupported sort option.")

    def parse_date(name: str) -> datetime | None:
        value = request.args.get(name)
        if value is None:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError as error:
            raise APIError(
                400,
                "invalid_date",
                f"{name} must be an ISO 8601 date.",
            ) from error

    return {
        "page": page,
        "page_size": page_size,
        "query": query,
        "prediction": prediction,
        "model": model,
        "date_from": parse_date("from"),
        "date_to": parse_date("to"),
        "bookmarked": bookmarked,
        "sort": sort,
    }


def validate_bookmark_payload() -> bool:
    payload = _json_object()
    value = payload.get("is_bookmarked")
    if not isinstance(value, bool):
        raise APIError(
            400,
            "invalid_bookmark",
            "is_bookmarked must be a boolean.",
        )
    return value


def validate_feedback_payload() -> tuple[str, str, str | None]:
    payload = _json_object()
    verification_id = payload.get("verification_id")
    category = payload.get("category")
    comment = payload.get("comment")
    if not isinstance(verification_id, str) or not verification_id:
        raise APIError(
            400,
            "invalid_verification_id",
            "verification_id must be a non-empty string.",
        )
    if category not in {
        "helpful",
        "not_helpful",
        "incorrect_prediction",
        "insufficient_evidence",
    }:
        raise APIError(400, "invalid_category", "Unsupported feedback category.")
    if comment is not None and not isinstance(comment, str):
        raise APIError(400, "invalid_comment", "comment must be a string.")
    if comment is not None and len(comment) > 1000:
        raise APIError(
            400,
            "comment_too_long",
            "comment exceeds 1000 characters.",
        )
    return verification_id, category, comment


def validate_latest_params(
    max_results: int,
) -> tuple[str | None, str | None, int]:
    category = request.args.get("category")
    country = request.args.get("country")
    raw_max_results = request.args.get("max_results", str(max_results))
    if category is not None and category not in {
        "business",
        "entertainment",
        "general",
        "health",
        "science",
        "sports",
        "technology",
    }:
        raise APIError(400, "invalid_category", "Unsupported news category.")
    if country is not None and not re.fullmatch(r"[a-z]{2}", country):
        raise APIError(400, "invalid_country", "country must be a two-letter code.")
    if request.args.get("language") is not None:
        raise APIError(
            400,
            "unsupported_parameter",
            "The top-headlines endpoint does not support language filtering.",
        )
    try:
        parsed_max_results = int(raw_max_results)
    except (TypeError, ValueError) as error:
        raise APIError(
            400,
            "invalid_max_results",
            "max_results must be an integer.",
        ) from error
    if parsed_max_results < 1 or parsed_max_results > max_results:
        raise APIError(
            400,
            "invalid_max_results",
            f"max_results must be between 1 and {max_results}.",
        )
    return category, country, parsed_max_results
