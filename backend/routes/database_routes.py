"""Database health and setup routes."""

from flask import Blueprint, current_app, jsonify

from backend.database.ensure import ensure_database
from backend.errors import APIError


database_api = Blueprint("database_api", __name__)


def _manager():
    return current_app.extensions["factora_database_manager"]


@database_api.get("/api/database/status")
def database_status():
    return jsonify(_manager().status()), 200


@database_api.post("/api/database/initialize")
def initialize_database():
    manager = _manager()
    if not manager.enabled:
        raise APIError(
            503,
            "database_disabled",
            "Database storage is disabled.",
        )
    try:
        database = manager.get_database()
        created = ensure_database(database)
        return jsonify(
            {
                "initialized": True,
                "database_name": manager.database_name,
                "collections": created,
            }
        ), 200
    except Exception as error:
        raise APIError(
            503,
            "database_unavailable",
            "MongoDB could not be initialized.",
        ) from error
