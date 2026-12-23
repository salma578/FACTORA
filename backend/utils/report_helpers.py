"""Safe validation and filename helpers for PDF reports."""

from datetime import datetime, timezone
import re
from uuid import uuid4
from xml.sax.saxutils import escape

from backend.errors import APIError


DEFAULT_OPTIONS = {
    "include_article": True,
    "include_prediction": True,
    "include_confidence_chart": True,
    "include_model_info": True,
    "include_model_metrics": True,
    "include_news_evidence": True,
    "include_explanation": True,
    "include_metadata": True,
}


def validate_report_options(payload):
    options = dict(DEFAULT_OPTIONS)
    raw = payload.get("options")
    if raw is not None:
        if not isinstance(raw, dict):
            raise APIError(400, "invalid_report_options", "options must be an object.")
        for key in options:
            if key in raw:
                if not isinstance(raw[key], bool):
                    raise APIError(
                        400,
                        "invalid_report_options",
                        f"{key} must be a boolean.",
                    )
                options[key] = raw[key]
    return options


def safe_text(value, fallback="N/A", limit=5000):
    if value is None:
        return fallback
    text = str(value).replace("\r", " ").replace("\n", " ").strip()
    if not text:
        return fallback
    return escape(text[:limit])


def valid_probability(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def make_report_id():
    return str(uuid4())


def make_filename(report_type, report_id, date=None):
    day = (date or datetime.now(timezone.utc)).strftime("%Y-%m-%d")
    if report_type == "analytics":
        stem = f"FACTORA_Analytics_{day}"
    else:
        stem = f"FACTORA_Verification_{day}_{report_id[:8]}"
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("._")[:100]
    return f"{stem}.pdf"

