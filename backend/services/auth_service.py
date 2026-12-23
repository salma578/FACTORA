"""Password, session and account logic for FACTORA authentication."""

import hashlib
import secrets
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import re
from typing import Any
from urllib.parse import quote

import bcrypt
from pymongo.errors import DuplicateKeyError, PyMongoError

from backend.database.ensure import ensure_database
from backend.errors import APIError
from backend.repositories.auth_repository import AuthRepository, serialize_user

_DUMMY_PASSWORD_HASH = bcrypt.hashpw(
    secrets.token_bytes(32),
    bcrypt.gensalt(rounds=12),
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_password(password: str) -> None:
    if len(password.encode("utf-8")) > 72:
        raise APIError(400, "weak_password", "Password must not exceed 72 UTF-8 bytes.")
    if len(password) < 10:
        raise APIError(400, "weak_password", "Password must be at least 10 characters.")
    if not any(char.islower() for char in password):
        raise APIError(400, "weak_password", "Password must contain a lowercase letter.")
    if not any(char.isupper() for char in password):
        raise APIError(400, "weak_password", "Password must contain an uppercase letter.")
    if not any(char.isdigit() for char in password):
        raise APIError(400, "weak_password", "Password must contain a number.")


class AuthService:
    def __init__(self, database_manager) -> None:
        self.database_manager = database_manager

    def _repository(self) -> AuthRepository:
        database = self.database_manager.get_database()
        ensure_database(database)
        return AuthRepository(database)

    def has_users(self) -> bool:
        return self._repository().has_users()

    def register(self, full_name: str, email: str, password: str) -> dict[str, Any]:
        full_name = full_name.strip()
        email_normalized = normalize_email(email)
        if len(full_name) < 2 or len(full_name) > 100:
            raise APIError(400, "invalid_full_name", "Full name must be 2-100 characters.")
        if (
            len(email_normalized) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email_normalized)
        ):
            raise APIError(400, "invalid_email", "Enter a valid email address.")
        validate_password(password)
        repository = self._repository()
        if repository.find_by_email(email_normalized):
            raise APIError(409, "email_already_registered", "An account with this email already exists.")
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        try:
            document = repository.create_user(full_name, email_normalized, password_hash)
        except DuplicateKeyError as error:
            raise APIError(409, "email_already_registered", "An account with this email already exists.") from error
        return serialize_user(document)

    def authenticate(self, email: str, password: str) -> dict[str, Any]:
        repository = self._repository()
        document = repository.find_by_email(normalize_email(email))
        candidate = (
            document["password_hash"].encode("utf-8")
            if document
            else _DUMMY_PASSWORD_HASH
        )
        password_matches = bcrypt.checkpw(password.encode("utf-8"), candidate)
        if not document or not password_matches or not document["is_active"]:
            raise APIError(401, "invalid_credentials", "Email or password is incorrect.")
        repository.update_last_login(str(document["_id"]))
        return serialize_user(repository.find_by_id(str(document["_id"])))

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        document = self._repository().find_by_id(user_id)
        return serialize_user(document)

    def get_session_user(self, user_id: str):
        repository = self._repository()
        document = repository.find_by_id(user_id)
        if not document:
            return None, None
        return (
            serialize_user(document),
            int(document.get("session_version", 0)),
        )

    def update_profile(self, user_id: str, full_name: str) -> dict[str, Any]:
        if len(full_name.strip()) < 2 or len(full_name.strip()) > 100:
            raise APIError(400, "invalid_full_name", "Full name must be 2-100 characters.")
        user = self._repository().update_profile(user_id, full_name.strip())
        if not user:
            raise APIError(404, "user_not_found", "Account not found.")
        return user

    def change_password(self, user_id: str, current_password: str, new_password: str) -> None:
        validate_password(new_password)
        repository = self._repository()
        document = repository.find_by_id(user_id)
        if not document:
            raise APIError(404, "user_not_found", "Account not found.")
        if not bcrypt.checkpw(current_password.encode("utf-8"), document["password_hash"].encode("utf-8")):
            raise APIError(401, "invalid_credentials", "The current password is incorrect.")
        password_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        repository.update_password(user_id, password_hash)
        repository.invalidate_user_reset_tokens(user_id)

    def create_reset_request(
        self,
        email: str,
        *,
        frontend_origin: str,
        smtp_host: str,
        smtp_port: int,
        smtp_user: str,
        smtp_password: str,
        smtp_from: str,
        expiration_minutes: int,
    ) -> bool:
        if not smtp_host or not smtp_from or bool(smtp_user) != bool(smtp_password):
            raise APIError(
                503,
                "password_reset_unavailable",
                "Password reset email is not configured. Contact the administrator.",
            )
        repository = self._repository()
        document = repository.find_by_email(normalize_email(email))
        if not document:
            return False
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=expiration_minutes)
        repository.invalidate_user_reset_tokens(str(document["_id"]))
        repository.create_reset_token(str(document["_id"]), token_hash, expires_at)
        reset_url = f"{frontend_origin}/reset-password?token={quote(raw_token)}"
        message = EmailMessage()
        message["Subject"] = "FACTORA password reset"
        message["From"] = smtp_from
        message["To"] = document["email"]
        message.set_content(
            "A password reset was requested for your FACTORA account. "
            f"Use this link within {expiration_minutes} minutes:\n\n{reset_url}\n\n"
            "If you did not request this, you can ignore this message."
        )
        try:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.starttls(context=ssl.create_default_context())
                if smtp_user:
                    server.login(smtp_user, smtp_password)
                server.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            repository.discard_reset_token(token_hash)
            raise APIError(
                503,
                "password_reset_delivery_failed",
                "Password reset email could not be sent. Try again later.",
            ) from error
        return True

    def reset_password(self, token: str, new_password: str) -> bool:
        validate_password(new_password)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        repository = self._repository()
        reset = repository.find_reset_token(token_hash)
        if not reset:
            raise APIError(400, "invalid_or_expired_reset_token", "Reset link is invalid or expired.")
        if not repository.consume_reset_token(token_hash):
            raise APIError(400, "invalid_or_expired_reset_token", "Reset link is invalid or expired.")
        password_hash = bcrypt.hashpw(new_password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        if not repository.update_password(reset["user_id"], password_hash):
            raise APIError(404, "user_not_found", "Account not found.")
        repository.invalidate_user_reset_tokens(reset["user_id"])
        return True

    def list_users(
        self,
        query: str,
        page: int,
        page_size: int,
        active: bool | None = None,
    ):
        return self._repository().list_admin_users(
            query,
            page,
            page_size,
            active,
        )

    def admin_overview(self) -> dict[str, Any]:
        return self._repository().admin_overview()

    def set_user_active(self, user_id: str, is_active: bool) -> dict[str, Any]:
        user = self._repository().set_user_active(user_id, is_active)
        if not user:
            raise APIError(404, "user_not_found", "Account not found.")
        return user

    def create_initial_admin(self, full_name: str, email: str, password: str) -> dict[str, Any]:
        full_name = full_name.strip()
        email_normalized = normalize_email(email)
        if len(full_name) < 2 or len(full_name) > 100:
            raise APIError(400, "invalid_full_name", "Full name must be 2-100 characters.")
        if (
            len(email_normalized) > 254
            or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email_normalized)
        ):
            raise APIError(400, "invalid_email", "Enter a valid email address.")
        validate_password(password)
        repository = self._repository()
        if repository.has_admins():
            raise APIError(409, "administrator_exists", "An administrator account already exists.")
        if repository.find_by_email(email_normalized):
            raise APIError(409, "email_already_registered", "An account with this email already exists.")
        password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        try:
            document = repository.create_initial_admin(full_name, email_normalized, password_hash)
        except DuplicateKeyError as error:
            raise APIError(409, "email_already_registered", "An account with this email already exists.") from error
        return serialize_user(document)
