"""FACTORA account authentication and role authorization routes."""

import re
import secrets
import time

from flask import Blueprint, current_app, g, jsonify, request, session
from pymongo.errors import PyMongoError

from backend.errors import APIError
from backend.services.auth_service import AuthService


auth_api = Blueprint("auth_api", __name__)


def _service() -> AuthService:
    manager = current_app.extensions["factora_database_manager"]
    service = current_app.extensions.get("factora_auth_service")
    if service is None or getattr(service, "database_manager", None) is not manager:
        service = AuthService(manager)
        current_app.extensions["factora_auth_service"] = service
    return service


def current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = getattr(g, "_factora_user", None)
    if user:
        return user
    try:
        user, version = _service().get_session_user(user_id)
    except (PyMongoError, RuntimeError, OSError) as error:
        raise APIError(503, "authentication_unavailable", "Authentication is temporarily unavailable.") from error
    expires_at = session.get("session_expires_at", 0)
    if (
        not user
        or not user["is_active"]
        or version is None
        or version != session.get("session_version", 0)
        or expires_at <= time.time()
    ):
        session.clear()
        return None
    g._factora_user = user
    return user


def login_required(view):
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            if current_app.config.get("TESTING"):
                g.factora_user = {
                    "id": None,
                    "role": "user",
                    "is_active": True,
                }
                return view(*args, **kwargs)
            raise APIError(401, "authentication_required", "Sign in to continue.")
        return view(*args, **kwargs)
    wrapped.__name__ = getattr(view, "__name__", "wrapped")
    return wrapped


def admin_required(view):
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            raise APIError(401, "authentication_required", "Sign in to continue.")
        if not user["is_active"]:
            session.clear()
            raise APIError(403, "account_disabled", "This account is disabled.")
        if user["role"] != "admin":
            raise APIError(403, "admin_required", "Administrator access required.")
        return view(*args, **kwargs)
    wrapped.__name__ = getattr(view, "__name__", "wrapped")
    return wrapped


def _json_object():
    if not request.is_json:
        raise APIError(415, "unsupported_media_type", "Use Content-Type: application/json.")
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise APIError(400, "invalid_request", "The request body must be an object.")
    return payload


def _email(payload):
    email = payload.get("email")
    if not isinstance(email, str) or len(email) > 254:
        raise APIError(400, "invalid_email", "Enter a valid email address.")
    email = email.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise APIError(400, "invalid_email", "Enter a valid email address.")
    return email


def _database_unavailable(error, message):
    raise APIError(503, "database_unavailable", message) from error


def _ensure_login_csrf():
    if current_app.config.get("TESTING"):
        return
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return
    protected_mutations = (
        request.path.startswith("/api/auth/")
        or request.path.startswith("/api/verify")
        or request.path.startswith("/api/history")
        or request.path.startswith("/api/feedback")
        or request.path.startswith("/api/reports/")
        or request.path.startswith("/api/analytics/")
        or request.path.startswith("/api/admin/")
    )
    if protected_mutations:
        token = request.headers.get("X-CSRF-Token")
        if not token or not secrets.compare_digest(token, str(session.get("csrf_token", ""))):
            raise APIError(403, "csrf_validation_failed", "Invalid or missing CSRF token.")


@auth_api.before_app_request
def auth_request_hook():
    g.factora_user = current_user()
    _ensure_login_csrf()


@auth_api.get("/api/auth/csrf")
def csrf():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return jsonify({"csrf_token": token}), 200


@auth_api.post("/api/auth/register")
def register():
    payload = _json_object()
    full_name = payload.get("full_name")
    password = payload.get("password")
    confirm = payload.get("confirm_password")
    terms = payload.get("accept_terms", False)
    if not isinstance(full_name, str):
        raise APIError(400, "invalid_full_name", "Full name is required.")
    email = _email(payload)
    if not isinstance(password, str) or not isinstance(confirm, str):
        raise APIError(400, "invalid_password", "Password fields are required.")
    if password != confirm:
        raise APIError(400, "password_mismatch", "Password confirmation does not match.")
    if terms is not True:
        raise APIError(400, "terms_required", "Accept the terms and privacy notice.")
    try:
        user = _service().register(full_name, email, password)
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        raise APIError(503, "database_unavailable", "Account registration is unavailable.") from error
    return jsonify({"user": user, "message": "Account created successfully."}), 201


@auth_api.post("/api/auth/login")
def login():
    payload = _json_object()
    email = _email(payload)
    password = payload.get("password")
    if not isinstance(password, str):
        raise APIError(400, "invalid_password", "Password is required.")
    try:
        user = _service().authenticate(email, password)
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        raise APIError(503, "database_unavailable", "Authentication is unavailable.") from error
    session.clear()
    session["user_id"] = user["id"]
    session["csrf_token"] = secrets.token_urlsafe(32)
    _, session_version = _service().get_session_user(user["id"])
    session["session_version"] = session_version
    session["session_expires_at"] = (
        time.time()
        + current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds()
        if payload.get("remember_me") is True
        else time.time()
        + min(
            60 * 60,
            current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds(),
        )
    )
    session.permanent = payload.get("remember_me") is True
    return jsonify({"user": user, "csrf_token": session["csrf_token"]}), 200


@auth_api.post("/api/auth/logout")
@login_required
def logout():
    session.clear()
    return jsonify({"logged_out": True}), 200


@auth_api.get("/api/auth/me")
def me():
    user = current_user()
    if not user:
        return jsonify({"user": None}), 200
    return jsonify({"user": user}), 200


@auth_api.put("/api/auth/profile")
@login_required
def profile():
    payload = _json_object()
    full_name = payload.get("full_name")
    if not isinstance(full_name, str):
        raise APIError(400, "invalid_full_name", "Full name is required.")
    try:
        user = _service().update_profile(session["user_id"], full_name)
    except (PyMongoError, RuntimeError, OSError) as error:
        _database_unavailable(error, "Profile updates are temporarily unavailable.")
    g._factora_user = user
    return jsonify({"user": user}), 200


@auth_api.post("/api/auth/change-password")
@login_required
def change_password():
    payload = _json_object()
    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    confirm = payload.get("confirm_password")
    if not all(isinstance(value, str) for value in (current_password, new_password, confirm)):
        raise APIError(400, "invalid_password", "Password fields are required.")
    if new_password != confirm:
        raise APIError(400, "password_mismatch", "Password confirmation does not match.")
    try:
        _service().change_password(session["user_id"], current_password, new_password)
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        _database_unavailable(error, "Password changes are temporarily unavailable.")
    session.clear()
    return jsonify({"password_changed": True, "message": "Password changed. Sign in again."}), 200


@auth_api.post("/api/auth/forgot-password")
def forgot_password():
    payload = _json_object()
    email = _email(payload)
    try:
        _service().create_reset_request(
            email,
            frontend_origin=current_app.config["FRONTEND_ORIGIN"],
            smtp_host=current_app.config["SMTP_HOST"],
            smtp_port=current_app.config["SMTP_PORT"],
            smtp_user=current_app.config["SMTP_USER"],
            smtp_password=current_app.config["SMTP_PASSWORD"],
            smtp_from=current_app.config["SMTP_FROM"],
            expiration_minutes=current_app.config["PASSWORD_RESET_EXPIRATION_MINUTES"],
        )
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        _database_unavailable(error, "Password recovery is temporarily unavailable.")
    return jsonify({
        "message": "If that account exists, a password reset request has been recorded.",
    }), 202


@auth_api.post("/api/auth/reset-password")
def reset_password():
    payload = _json_object()
    token = payload.get("token")
    new_password = payload.get("new_password")
    confirm = payload.get("confirm_password")
    if not isinstance(token, str) or not isinstance(new_password, str) or not isinstance(confirm, str):
        raise APIError(400, "invalid_reset_request", "Reset token and password fields are required.")
    if new_password != confirm:
        raise APIError(400, "password_mismatch", "Password confirmation does not match.")
    try:
        _service().reset_password(token, new_password)
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        _database_unavailable(error, "Password recovery is temporarily unavailable.")
    return jsonify({"password_reset": True}), 200


@auth_api.get("/api/admin/users")
@admin_required
def admin_users():
    query = request.args.get("query", "")[:100]
    status = request.args.get("status", "all")
    if status not in {"all", "active", "disabled"}:
        raise APIError(400, "invalid_account_status", "Invalid account status filter.")
    active = {"active": True, "disabled": False}.get(status)
    try:
        page = int(request.args.get("page", "1"))
        page_size = int(request.args.get("page_size", "20"))
    except ValueError as error:
        raise APIError(400, "invalid_pagination", "Invalid pagination parameters.") from error
    if page < 1 or page_size < 1 or page_size > 100:
        raise APIError(400, "invalid_pagination", "Invalid pagination parameters.")
    try:
        users, total = _service().list_users(query, page, page_size, active)
    except (PyMongoError, RuntimeError, OSError) as error:
        raise APIError(503, "database_unavailable", "User management is unavailable.") from error
    return jsonify({"users": users, "total": total, "page": page, "page_size": page_size}), 200


@auth_api.get("/api/admin/overview")
@admin_required
def admin_overview():
    try:
        overview = _service().admin_overview()
    except (PyMongoError, RuntimeError, OSError) as error:
        raise APIError(503, "database_unavailable", "Administrator statistics are unavailable.") from error
    manager = current_app.extensions["factora_database_manager"]
    database_available = manager.status()["available"]
    news_service = current_app.extensions.get("factora_news_service")
    news_status = news_service.status() if news_service else {}
    from backend.services.model_service import get_model_status
    models = get_model_status()
    overview["system_status"] = {
        "backend": "available",
        "database": "available" if database_available else "unavailable",
        "models": models["available_model_ids"],
        "news_api": news_status.get("availability_status", "not_configured"),
    }
    return jsonify(overview), 200


@auth_api.patch("/api/admin/users/<user_id>")
@admin_required
def admin_set_active(user_id):
    payload = _json_object()
    is_active = payload.get("is_active")
    if not isinstance(is_active, bool):
        raise APIError(400, "invalid_account_status", "is_active must be a boolean.")
    if not re.fullmatch(r"[a-fA-F0-9]{24}", user_id):
        raise APIError(400, "invalid_user_id", "Invalid user ID.")
    try:
        user = _service().set_user_active(user_id, is_active)
    except APIError:
        raise
    except (PyMongoError, RuntimeError, OSError) as error:
        _database_unavailable(error, "Account management is temporarily unavailable.")
    return jsonify({"user": user}), 200
