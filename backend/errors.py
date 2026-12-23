"""Centralized API error types and handlers."""

from uuid import uuid4

from flask import Flask, jsonify
from werkzeug.exceptions import BadRequest, NotFound, RequestEntityTooLarge, UnsupportedMediaType


class APIError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def _error_payload(error: APIError, request_id: str) -> dict:
    payload = {
        "error": {
            "code": error.code,
            "message": error.message,
            "request_id": request_id,
        }
    }
    if error.details:
        payload["error"]["details"] = error.details
    return payload


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(APIError)
    def handle_api_error(error: APIError):
        return jsonify(_error_payload(error, str(uuid4()))), error.status_code

    @app.errorhandler(BadRequest)
    def handle_bad_request(_error):
        error = APIError(400, "invalid_json", "The request body contains invalid JSON.")
        return jsonify(_error_payload(error, str(uuid4()))), 400

    @app.errorhandler(UnsupportedMediaType)
    def handle_unsupported_media_type(_error):
        error = APIError(
            415,
            "unsupported_media_type",
            "Use Content-Type: application/json.",
        )
        return jsonify(_error_payload(error, str(uuid4()))), 415

    @app.errorhandler(RequestEntityTooLarge)
    def handle_payload_too_large(_error):
        error = APIError(
            413,
            "request_too_large",
            "The request body exceeds the configured size limit.",
        )
        return jsonify(_error_payload(error, str(uuid4()))), 413

    @app.errorhandler(NotFound)
    def handle_not_found(_error):
        error = APIError(404, "endpoint_not_found", "The requested endpoint was not found.")
        return jsonify(_error_payload(error, str(uuid4()))), 404

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        app.logger.exception("Unhandled backend error")
        api_error = APIError(
            500,
            "internal_server_error",
            "The server could not complete the request.",
        )
        return jsonify(_error_payload(api_error, str(uuid4()))), 500
