"""Flask routes for downloadable FACTORA PDF reports."""

from datetime import datetime, timedelta, timezone
from time import perf_counter

from flask import Blueprint, Response, current_app, g, jsonify, request
from backend.routes.auth_routes import login_required
from pymongo.errors import PyMongoError

from backend.errors import APIError
from backend.services.analytics_service import AnalyticsService
from backend.services.report_service import ReportService
from backend.utils.analytics_helpers import parse_iso_datetime
from backend.utils.report_helpers import validate_report_options


report_api = Blueprint("report_api", __name__)


def _report_service():
    service = current_app.extensions["factora_report_service"]
    manager = current_app.extensions["factora_database_manager"]
    history = current_app.extensions.get("factora_history_service")
    analytics = current_app.extensions.get("factora_analytics_service")
    if getattr(service, "history_service", None) is not history:
        service.history_service = history
    if getattr(service, "analytics_service", None) is not analytics:
        service.analytics_service = analytics
    return service


def _json_payload():
    if not request.is_json:
        raise APIError(415, "unsupported_media_type", "Use Content-Type: application/json.")
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise APIError(400, "invalid_report_request", "The report request must be an object.")
    return payload


def _pdf_response(pdf, filename):
    return Response(
        pdf,
        status=200,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(pdf)),
            "Cache-Control": "no-store",
        },
    )


@report_api.get("/api/reports/status")
def report_status():
    return jsonify(_report_service().status()), 200


@report_api.post("/api/reports/generate")
@login_required
def generate_report():
    payload = _json_payload()
    options = validate_report_options(payload)
    verification_id = payload.get("verification_id")
    snapshot_id = payload.get("snapshot_id")
    report_type = payload.get("report_type", "verification")

    if report_type not in {"verification", "detailed"}:
        raise APIError(400, "invalid_report_type", "Unsupported report type.")
    if snapshot_id is not None:
        if not isinstance(snapshot_id, str) or not snapshot_id or len(snapshot_id) > 100:
            raise APIError(400, "invalid_snapshot", "Invalid report snapshot ID.")
        data = _report_service().get_snapshot(
            snapshot_id,
            g.factora_user["id"],
        )
        if data is None:
            raise APIError(410, "snapshot_expired", "The temporary report snapshot expired. Verify again to generate a new report.")
    elif verification_id is not None:
        if not isinstance(verification_id, str) or not verification_id or len(verification_id) > 100:
            raise APIError(400, "invalid_verification_id", "Invalid verification ID.")
        try:
            data = _report_service().get_saved_verification(
                verification_id,
                g.factora_user["id"],
            )
        except (PyMongoError, RuntimeError, OSError):
            raise APIError(503, "database_unavailable", "MongoDB history is currently unavailable.")
        if data is None:
            raise APIError(404, "record_not_found", "Verification record not found.")
    else:
        raise APIError(
            400,
            "missing_report_source",
            "Provide snapshot_id or verification_id.",
        )

    started = perf_counter()
    try:
        pdf, filename, report_id = _report_service().generate_verification_pdf(
            data,
            options,
            report_type,
        )
    except Exception as error:
        raise APIError(500, "pdf_generation_failed", "The PDF report could not be generated.") from error
    current_app.logger.info(
        "Generated PDF report id=%s verification_id=%s duration_ms=%.2f size_bytes=%d",
        report_id,
        data.get("verification_id", "not_saved"),
        (perf_counter() - started) * 1000,
        len(pdf),
    )
    return _pdf_response(pdf, filename)


@report_api.get("/api/reports/verification/<verification_id>")
@login_required
def saved_verification_report(verification_id):
    if not verification_id or len(verification_id) > 100:
        raise APIError(400, "invalid_verification_id", "Invalid verification ID.")
    try:
        data = _report_service().get_saved_verification(
            verification_id,
            g.factora_user["id"],
        )
    except (PyMongoError, RuntimeError, OSError):
        raise APIError(503, "database_unavailable", "MongoDB history is currently unavailable.")
    if data is None:
        raise APIError(404, "record_not_found", "Verification record not found.")
    try:
        pdf, filename, report_id = _report_service().generate_verification_pdf(
            data,
            validate_report_options({}),
            "detailed",
        )
    except Exception as error:
        raise APIError(500, "pdf_generation_failed", "The PDF report could not be generated.") from error
    current_app.logger.info("Generated saved-verification PDF report id=%s", report_id)
    return _pdf_response(pdf, filename)


@report_api.post("/api/reports/analytics")
@login_required
def analytics_report():
    payload = _json_payload()
    preset = payload.get("range", "all")
    now = datetime.now(timezone.utc)
    date_from = None
    date_to = None
    if preset == "today":
        date_from = now.replace(hour=0, minute=0, second=0, microsecond=0)
        date_to = now
    elif preset in {"7d", "30d", "90d"}:
        date_from = now - timedelta(days=int(preset[:-1]))
        date_to = now
    elif preset == "custom":
        if not payload.get("from") or not payload.get("to"):
            raise APIError(400, "invalid_range", "Custom ranges require from and to.")
        date_from = parse_iso_datetime(payload["from"], "from")
        date_to = parse_iso_datetime(payload["to"], "to")
        if date_from > date_to:
            raise APIError(400, "invalid_range", "from must be before or equal to to.")
    elif preset != "all":
        raise APIError(400, "invalid_range", "Unsupported analytics date range.")
    model = payload.get("model", "")
    classification = payload.get("classification", "")
    bookmarked = payload.get("bookmarked")
    confidence_min = payload.get(
        "confidence_min",
        payload.get("confidenceMin", 0),
    )
    confidence_max = payload.get(
        "confidence_max",
        payload.get("confidenceMax", 1),
    )
    try:
        confidence_min = float(confidence_min)
        confidence_max = float(confidence_max)
    except (TypeError, ValueError) as error:
        raise APIError(400, "invalid_confidence", "Confidence range must be numeric.") from error
    if confidence_min < 0 or confidence_max > 1 or confidence_min > confidence_max:
        raise APIError(400, "invalid_confidence", "Confidence range must be within 0 and 1.")
    service_filters = {
        "user_id": g.factora_user["id"],
        "date_from": date_from,
        "date_to": date_to,
        "model": model,
        "classification": classification,
        "confidence_min": confidence_min,
        "confidence_max": confidence_max,
        "bookmarked": bookmarked if bookmarked in {True, False} else None,
        "interval": payload.get("interval", "daily"),
        "preset": preset,
    }
    try:
        generated = _report_service().generate_analytics_pdf(service_filters)
    except Exception as error:
        raise APIError(503, "database_unavailable", "Analytics PDF data is unavailable.") from error
    if not generated:
        raise APIError(503, "analytics_unavailable", "Analytics report service is unavailable.")
    pdf, filename, report_id = generated
    current_app.logger.info("Generated analytics PDF report id=%s", report_id)
    return _pdf_response(pdf, filename)
