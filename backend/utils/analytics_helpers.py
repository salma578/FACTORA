"""Validation and date helpers for analytics endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Any

from flask import request

from backend.errors import APIError


SUPPORTED_MODELS = {
    "logistic_regression",
    "multinomial_naive_bayes",
    "linear_svm_calibrated",
    "distilbert",
}
SUPPORTED_CLASSIFICATIONS = {"potentially_fake", "potentially_real"}
SUPPORTED_INTERVALS = {"daily", "weekly", "monthly"}


def parse_iso_datetime(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as error:
        raise APIError(400, "invalid_date", f"{field} must use ISO 8601.") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def validate_filters() -> dict[str, Any]:
    from_value = request.args.get("from")
    to_value = request.args.get("to")
    preset = request.args.get("range", "all")
    date_from = None
    date_to = datetime.now(timezone.utc)

    if preset != "all" and preset not in {"today", "7d", "30d", "90d", "custom"}:
        raise APIError(400, "invalid_range", "Unsupported analytics date range.")

    if preset == "today":
        date_from = date_to.replace(hour=0, minute=0, second=0, microsecond=0)
    elif preset in {"7d", "30d", "90d"}:
        days = int(preset[:-1])
        date_from = date_to - timedelta(days=days)
    elif preset == "custom" or from_value or to_value:
        if not from_value or not to_value:
            raise APIError(400, "invalid_range", "Custom ranges require both from and to.")
        date_from = parse_iso_datetime(from_value, "from")
        date_to = parse_iso_datetime(to_value, "to")
        if date_from > date_to:
            raise APIError(400, "invalid_range", "from must be before or equal to to.")

    model = request.args.get("model", "")
    if model and model not in SUPPORTED_MODELS:
        raise APIError(400, "invalid_model", "Unsupported analytics model filter.")
    classification = request.args.get("classification", "")
    if classification and classification not in SUPPORTED_CLASSIFICATIONS:
        raise APIError(400, "invalid_classification", "Unsupported classification filter.")

    confidence_min = request.args.get("confidence_min")
    confidence_max = request.args.get("confidence_max")
    low = 0.0
    high = 1.0
    if confidence_min:
        try:
            low = float(confidence_min)
        except ValueError as error:
            raise APIError(400, "invalid_confidence", "confidence_min must be numeric.") from error
    if confidence_max:
        try:
            high = float(confidence_max)
        except ValueError as error:
            raise APIError(400, "invalid_confidence", "confidence_max must be numeric.") from error
    if low < 0 or high > 1 or low > high:
        raise APIError(400, "invalid_confidence", "Confidence range must be within 0 and 1.")

    bookmarked_value = request.args.get("bookmarked")
    bookmarked = None
    if bookmarked_value:
        if bookmarked_value not in {"true", "false"}:
            raise APIError(400, "invalid_bookmarked", "bookmarked must be true or false.")
        bookmarked = bookmarked_value == "true"

    interval = request.args.get("interval", "daily")
    if interval not in SUPPORTED_INTERVALS:
        raise APIError(400, "invalid_interval", "interval must be daily, weekly, or monthly.")

    return {
        "date_from": date_from,
        "date_to": date_to if preset != "all" and (from_value or to_value or preset != "all") else None,
        "model": model,
        "classification": classification,
        "confidence_min": low,
        "confidence_max": high,
        "bookmarked": bookmarked,
        "interval": interval,
        "preset": preset,
    }
