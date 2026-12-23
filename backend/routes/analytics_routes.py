"""Phase 12 analytics REST API routes."""

import csv
import io
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, g, jsonify
from backend.routes.auth_routes import login_required

from backend.errors import APIError
from backend.services.analytics_service import AnalyticsService
from backend.utils.analytics_helpers import validate_filters


analytics_api = Blueprint("analytics_api", __name__)


def _service() -> AnalyticsService:
    manager = current_app.extensions["factora_database_manager"]
    service = current_app.extensions.get("factora_analytics_service")
    if service is None or getattr(service, "database_manager", None) is not manager:
        service = AnalyticsService(manager)
        current_app.extensions["factora_analytics_service"] = service
    return service


def _database_call():
    try:
        filters = validate_filters()
        filters["user_id"] = g.factora_user["id"]
        return _service().live(filters)
    except APIError:
        raise
    except Exception as error:
        raise APIError(503, "database_unavailable", "MongoDB analytics are currently unavailable.") from error


@analytics_api.get("/api/analytics/dashboard")
@login_required
def dashboard():
    live = _database_call()
    return jsonify({
        "live": live,
        "model_performance": _service().model_performance(),
        "system_status": _service().system_status(),
        "filters": validate_filters(),
        "privacy": {"history_headlines_stored": True, "complete_article_content_disabled": True},
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }), 200


@analytics_api.get("/api/analytics/overview")
@login_required
def overview():
    live = _database_call()
    return jsonify(live["totals"] | {"classifications": live["classifications"]}), 200


@analytics_api.get("/api/analytics/trends")
@login_required
def trends():
    return jsonify({"trends": _database_call()["trends"]}), 200


@analytics_api.get("/api/analytics/classifications")
@login_required
def classifications():
    return jsonify({"classifications": _database_call()["classifications"]}), 200


@analytics_api.get("/api/analytics/model-usage")
@login_required
def model_usage():
    return jsonify({"models": _database_call()["models"]}), 200


@analytics_api.get("/api/analytics/model-performance")
def model_performance():
    return jsonify(_service().model_performance()), 200


@analytics_api.get("/api/analytics/confidence")
@login_required
def confidence():
    live = _database_call()
    return jsonify({
        "average": live["totals"]["average_confidence"],
        "minimum": live["totals"]["minimum_confidence"],
        "maximum": live["totals"]["maximum_confidence"],
        "median": live["totals"]["median_confidence"],
        "distribution": live["confidence_buckets"],
        "excluded_malformed_count": live["totals"]["excluded_malformed_confidence_count"],
    }), 200


@analytics_api.get("/api/analytics/news-sources")
@login_required
def news_sources():
    return jsonify({"sources": _database_call()["sources"]}), 200


@analytics_api.get("/api/analytics/processing-time")
@login_required
def processing_time():
    live = _database_call()
    totals = live["totals"]
    return jsonify({
        "average_ms": totals["average_processing_time_ms"],
        "median_ms": totals["median_processing_time_ms"],
        "minimum_ms": totals["minimum_processing_time_ms"],
        "maximum_ms": totals["maximum_processing_time_ms"],
        "p95_ms": totals["p95_processing_time_ms"],
        "by_model": live["models"],
    }), 200


@analytics_api.get("/api/analytics/explanations")
@login_required
def explanations():
    live = _database_call()
    return jsonify({
        "total": live["totals"]["explanation_count"],
        "failure_count": live["totals"]["explanation_failure_count"],
        "truncated_count": live["totals"]["truncated_explanation_count"],
        "average_processing_time_ms": live["totals"]["average_explanation_time_ms"],
        "methods": live["explanation_methods"],
    }), 200


@analytics_api.get("/api/analytics/feedback")
@login_required
def feedback():
    return jsonify({"feedback": _database_call()["feedback"]}), 200


@analytics_api.get("/api/analytics/system-status")
def system_status():
    return jsonify(_service().system_status()), 200


@analytics_api.get("/api/analytics/export")
@login_required
def export_csv():
    live = _database_call()
    output = io.StringIO()
    writer = csv.writer(output)
    def csv_safe(value):
        text = "" if value is None else str(value)
        if text.startswith(("=", "+", "-", "@")):
            return "'" + text
        return text
    writer.writerow(["section", "name", "count", "average", "minimum", "maximum"])
    for item in live["classifications"]:
        writer.writerow(["classification", csv_safe(item["_id"] or "unknown"), item["count"], "", "", ""])
    for item in live["trends"]:
        writer.writerow(["trend", item["_id"], item["total"], "", "", ""])
    for item in live["models"]:
        writer.writerow(["model_usage", csv_safe(item["_id"] or "unknown"), item["count"], item.get("avg_confidence"), item.get("avg_processing"), item.get("fallback")])
    totals = live["totals"]
    writer.writerow(["summary", "total_verifications", totals["total"], totals["average_confidence"], totals["minimum_confidence"], totals["maximum_confidence"]])
    for item in live["feedback"]:
        writer.writerow(["feedback", item["_id"] or "unknown", item["count"], "", "", ""])
    for item in live["sources"]:
        writer.writerow(["news_source", item["_id"] or "unknown", item["references"], "", "", ""])
    totals = live["totals"]
    writer.writerow(["confidence", "median", "", totals["median_confidence"], totals["minimum_confidence"], totals["maximum_confidence"]])
    writer.writerow(["processing_time_ms", "median", "", totals["median_processing_time_ms"], totals["minimum_processing_time_ms"], totals["maximum_processing_time_ms"]])
    writer.writerow(["processing_time_ms", "p95", "", totals["p95_processing_time_ms"], "", ""])
    writer.writerow(["explanation", "generated", totals["explanation_count"], "", "", ""])
    writer.writerow(["explanation", "failures", totals["explanation_failure_count"], "", "", ""])
    filename = f"factora_analytics_{datetime.now(timezone.utc).date().isoformat()}.csv"
    return Response(
        output.getvalue(),
        200,
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
