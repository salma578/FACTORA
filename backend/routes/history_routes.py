"""Verification history, feedback, and statistics routes."""

from datetime import datetime, timezone
from math import ceil
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request
from backend.routes.auth_routes import login_required

from backend.errors import APIError
from backend.utils.validation import (
    validate_history_params,
    validate_bookmark_payload,
    validate_feedback_payload,
)


history_api = Blueprint("history_api", __name__)


def _service():
    return current_app.extensions["factora_history_service"]


def _database_error(error):
    raise APIError(
        503,
        "database_unavailable",
        "MongoDB history is currently unavailable.",
    ) from error


@history_api.get("/api/history")
@login_required
def history():
    params = validate_history_params()
    try:
        records, total = _service().list(
            **params,
            user_id=g.factora_user["id"],
        )
    except APIError:
        raise
    except APIError:
        raise
    except Exception as error:
        _database_error(error)
    page = params["page"]
    page_size = params["page_size"]
    return jsonify(
        {
            "records": records,
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
            "applied_filters": {
                key: value
                for key, value in params.items()
                if key not in {"page", "page_size"}
            },
        }
    ), 200


@history_api.get("/api/history/<verification_id>")
@login_required
def history_detail(verification_id):
    if not verification_id or len(verification_id) > 100:
        raise APIError(400, "invalid_verification_id", "Invalid verification ID.")
    try:
        record = _service().get(verification_id, g.factora_user["id"])
    except Exception as error:
        _database_error(error)
    if record is None:
        raise APIError(404, "record_not_found", "Verification record not found.")
    return jsonify(record), 200


@history_api.delete("/api/history/<verification_id>")
@login_required
def history_delete(verification_id):
    if not verification_id or len(verification_id) > 100:
        raise APIError(400, "invalid_verification_id", "Invalid verification ID.")
    try:
        deleted = _service().delete(verification_id, g.factora_user["id"])
    except Exception as error:
        _database_error(error)
    if not deleted:
        raise APIError(404, "record_not_found", "Verification record not found.")
    return jsonify(
        {
            "deleted": True,
            "verification_id": verification_id,
        }
    ), 200


@history_api.patch("/api/history/<verification_id>/bookmark")
@login_required
def history_bookmark(verification_id):
    is_bookmarked = validate_bookmark_payload()
    try:
        record = _service().bookmark(
            verification_id,
            is_bookmarked,
            g.factora_user["id"],
        )
    except Exception as error:
        _database_error(error)
    if record is None:
        raise APIError(404, "record_not_found", "Verification record not found.")
    return jsonify(
        {
            "verification_id": verification_id,
            "is_bookmarked": record["is_bookmarked"],
            "updated_at": record["updated_at"],
        }
    ), 200


@history_api.delete("/api/history")
@login_required
def clear_history():
    if request.args.get("confirm") != "true":
        raise APIError(
            400,
            "confirmation_required",
            "Clearing history requires confirm=true.",
        )
    try:
        deleted = _service().clear_all(g.factora_user["id"])
    except Exception as error:
        _database_error(error)
    return jsonify(
        {
            "deleted": True,
            "deleted_records": deleted,
        }
    ), 200


@history_api.post("/api/feedback")
@login_required
def feedback():
    verification_id, category, comment = validate_feedback_payload()
    try:
        if _service().get(verification_id, g.factora_user["id"]) is None:
            raise APIError(
                404,
                "record_not_found",
                "Verification record not found.",
            )
        feedback_id = str(uuid4())
        _service().feedback(
            feedback_id,
            verification_id,
            category,
            comment,
            g.factora_user["id"],
        )
    except APIError:
        raise
    except Exception as error:
        _database_error(error)
    return jsonify(
        {
            "feedback_id": feedback_id,
            "verification_id": verification_id,
            "stored": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    ), 200


@history_api.get("/api/feedback/summary")
@login_required
def feedback_summary():
    try:
        summary = _service().feedback_summary()
    except Exception as error:
        _database_error(error)
    return jsonify({"summary": summary}), 200


@history_api.get("/api/history/statistics")
@login_required
def history_statistics():
    date_from = None
    date_to = None
    try:
        if request.args.get("from"):
            date_from = datetime.fromisoformat(
                request.args["from"].replace("Z", "+00:00")
            )
        if request.args.get("to"):
            date_to = datetime.fromisoformat(
                request.args["to"].replace("Z", "+00:00")
            )
        if date_from is not None and date_from.tzinfo is None:
            date_from = date_from.replace(tzinfo=timezone.utc)
        if date_to is not None and date_to.tzinfo is None:
            date_to = date_to.replace(tzinfo=timezone.utc)
    except ValueError as error:
        raise APIError(
            400,
            "invalid_date",
            "Date filters must use ISO 8601.",
        ) from error
    try:
        statistics = _service().statistics(
            date_from,
            date_to,
            g.factora_user["id"],
        )
    except Exception as error:
        _database_error(error)
    return jsonify(statistics), 200
