"""Phase 16 authentication and account-isolation tests."""

import hashlib
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

from backend.app import create_app
from backend.database.connection import DatabaseManager
from backend.errors import APIError
from backend.database.ensure import ensure_database
from backend.repositories.auth_repository import AuthRepository
from backend.services.auth_service import AuthService


class AuthPhase16Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manager = DatabaseManager(
            uri="mongodb://127.0.0.1:27017/",
            database_name="factora_auth_test_db",
            connect_timeout_ms=2000,
            server_selection_timeout_ms=2000,
            enabled=True,
        )
        if not cls.manager.ping():
            raise unittest.SkipTest("Local MongoDB server is not available.")
        cls.manager.get_client().drop_database("factora_auth_test_db")
        ensure_database(cls.manager.get_database())

    @classmethod
    def tearDownClass(cls):
        cls.manager.get_client().drop_database("factora_auth_test_db")
        cls.manager.close()

    def setUp(self):
        database = self.manager.get_database()
        database["users"].delete_many({})
        database["verifications"].delete_many({})
        database["password_reset_tokens"].delete_many({})
        self.app = create_app({
            "TESTING": True,
        })
        self.app.extensions["factora_database_manager"] = self.manager
        self.app.extensions.pop("factora_auth_service", None)
        self.app.extensions.pop("factora_history_service", None)
        from backend.services.history_service import HistoryService
        self.app.extensions["factora_history_service"] = HistoryService(
            self.manager,
            store_article_content=False,
        )
        self.client = self.app.test_client()

    def register(self, email, full_name="Test User", password="SecurePass123"):
        return self.client.post(
            "/api/auth/register",
            json={
                "full_name": full_name,
                "email": email,
                "password": password,
                "confirm_password": password,
                "accept_terms": True,
            },
        )

    def test_successful_registration_login_logout_and_me(self):
        registered = self.register("user-a@example.com", "User A")
        self.assertEqual(registered.status_code, 201)
        login = self.client.post(
            "/api/auth/login",
            json={"email": "user-a@example.com", "password": "SecurePass123"},
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.get_json()["user"]["role"], "user")
        self.assertNotIn("password_hash", login.get_json()["user"])
        me = self.client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.get_json()["user"]["full_name"], "User A")
        logout = self.client.post("/api/auth/logout")
        self.assertEqual(logout.status_code, 200)
        me = self.client.get("/api/auth/me")
        self.assertIsNone(me.get_json()["user"])

    def test_duplicate_email_and_invalid_credentials(self):
        self.assertEqual(self.register("duplicate@example.com").status_code, 201)
        duplicate = self.register("duplicate@example.com")
        self.assertEqual(duplicate.status_code, 409)
        login = self.client.post(
            "/api/auth/login",
            json={"email": "duplicate@example.com", "password": "WrongPassword123"},
        )
        self.assertEqual(login.status_code, 401)

    def test_profile_update_and_password_change(self):
        self.register("profile@example.com")
        self.client.post(
            "/api/auth/login",
            json={"email": "profile@example.com", "password": "SecurePass123"},
        )
        profile = self.client.put(
            "/api/auth/profile",
            json={"full_name": "Updated Name"},
        )
        self.assertEqual(profile.status_code, 200)
        changed = self.client.post(
            "/api/auth/change-password",
            json={
                "current_password": "SecurePass123",
                "new_password": "UpdatedPass123",
                "confirm_password": "UpdatedPass123",
            },
        )
        self.assertEqual(changed.status_code, 200)

    def test_password_reset_requires_configured_email(self):
        self.register("reset@example.com")
        forgot = self.client.post(
            "/api/auth/forgot-password",
            json={"email": "reset@example.com"},
        )
        self.assertEqual(forgot.status_code, 503)
        self.assertEqual(
            forgot.get_json()["error"]["code"],
            "password_reset_unavailable",
        )
        self.assertIsNone(
            self.manager.get_database()["password_reset_tokens"].find_one()
        )

    def test_users_cannot_modify_admin_role(self):
        self.register("role@example.com")
        self.client.post(
            "/api/auth/login",
            json={"email": "role@example.com", "password": "SecurePass123"},
        )
        profile = self.client.put(
            "/api/auth/profile",
            json={"full_name": "Role User", "role": "admin"},
        )
        self.assertEqual(profile.status_code, 200)
        user = self.manager.get_database()["users"].find_one(
            {"email_normalized": "role@example.com"}
        )
        self.assertEqual(user["role"], "user")

    def test_normal_user_cannot_access_administrator_api(self):
        self.register("regular@example.com")
        self.client.post(
            "/api/auth/login",
            json={"email": "regular@example.com", "password": "SecurePass123"},
        )
        response = self.client.get("/api/admin/overview")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"]["code"], "admin_required")

    def test_account_isolation_filters_verification_records(self):
        client_a = self.app.test_client()
        client_b = self.app.test_client()
        user_a = self.register("a@example.com", "User A").get_json()["user"]
        user_b = self.register("b@example.com", "User B").get_json()["user"]
        for client, email in (
            (client_a, "a@example.com"),
            (client_b, "b@example.com"),
        ):
            login = client.post(
                "/api/auth/login",
                json={"email": email, "password": "SecurePass123"},
            )
            self.assertEqual(login.status_code, 200)
        records = self.manager.get_database()["verifications"]
        now = datetime.now(timezone.utc)
        records.insert_many([
            {
                "verification_id": "user-a-record",
                "user_id": user_a["id"],
                "prediction": {"classification": "potentially_real"},
                "created_at": now,
                "updated_at": now,
                "schema_version": 1,
            },
            {
                "verification_id": "user-b-record",
                "user_id": user_b["id"],
                "prediction": {"classification": "potentially_fake"},
                "created_at": now,
                "updated_at": now,
                "schema_version": 1,
            },
        ])
        history_a = client_a.get("/api/history").get_json()["records"]
        history_b = client_b.get("/api/history").get_json()["records"]
        self.assertEqual([item["verification_id"] for item in history_a], ["user-a-record"])
        self.assertEqual([item["verification_id"] for item in history_b], ["user-b-record"])
        self.assertEqual(client_a.get("/api/history/user-b-record").status_code, 404)
        self.assertEqual(client_a.delete("/api/history/user-b-record").status_code, 404)

    def test_password_change_invalidates_other_sessions(self):
        self.register("sessions@example.com")
        second_client = self.app.test_client()
        for client in (self.client, second_client):
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    json={
                        "email": "sessions@example.com",
                        "password": "SecurePass123",
                    },
                ).status_code,
                200,
            )
        changed = self.client.post(
            "/api/auth/change-password",
            json={
                "current_password": "SecurePass123",
                "new_password": "UpdatedPass123",
                "confirm_password": "UpdatedPass123",
            },
        )
        self.assertEqual(changed.status_code, 200)
        self.assertIsNone(second_client.get("/api/auth/me").get_json()["user"])

    def test_expired_password_reset_token_is_rejected(self):
        user = self.register("expired@example.com").get_json()["user"]
        token = "expired-reset-token"
        repository = AuthRepository(self.manager.get_database())
        repository.create_reset_token(
            user["id"],
            hashlib.sha256(token.encode("utf-8")).hexdigest(),
            datetime.now(timezone.utc) - timedelta(minutes=1),
        )
        with self.assertRaises(APIError):
            AuthService(self.manager).reset_password(token, "UpdatedPass123")

    def test_password_reset_is_single_use_and_revokes_existing_sessions(self):
        user = self.register("reset-session@example.com").get_json()["user"]
        second_client = self.app.test_client()
        for client in (self.client, second_client):
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    json={
                        "email": "reset-session@example.com",
                        "password": "SecurePass123",
                    },
                ).status_code,
                200,
            )
        token = "one-time-reset-token"
        repository = AuthRepository(self.manager.get_database())
        repository.create_reset_token(
            user["id"],
            hashlib.sha256(token.encode("utf-8")).hexdigest(),
            datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        service = AuthService(self.manager)
        service.reset_password(token, "UpdatedPass123")
        self.assertIsNone(second_client.get("/api/auth/me").get_json()["user"])
        self.assertEqual(
            service.authenticate("reset-session@example.com", "UpdatedPass123")["id"],
            user["id"],
        )
        with self.assertRaises(APIError):
            service.reset_password(token, "AnotherPass123")

    def test_password_reset_sends_only_a_hashed_token_to_storage(self):
        self.register("mail-reset@example.com")
        smtp_context = MagicMock()
        smtp_server = smtp_context.__enter__.return_value
        self.app.config.update(
            SMTP_HOST="smtp.example.test",
            SMTP_PORT=587,
            SMTP_USER="",
            SMTP_PASSWORD="",
            SMTP_FROM="no-reply@example.test",
        )
        with patch(
            "backend.services.auth_service.smtplib.SMTP",
            return_value=smtp_context,
        ):
            response = self.client.post(
                "/api/auth/forgot-password",
                json={"email": "mail-reset@example.com"},
            )
        self.assertEqual(response.status_code, 202)
        message = smtp_server.send_message.call_args.args[0]
        body = message.get_body(preferencelist=("plain",)).get_content()
        reset_url = next(
            line for line in body.splitlines() if "/reset-password?token=" in line
        )
        token = parse_qs(urlparse(reset_url).query)["token"][0]
        reset_record = self.manager.get_database()["password_reset_tokens"].find_one()
        self.assertNotIn("raw_token", reset_record)
        self.assertEqual(
            reset_record["token_hash"],
            hashlib.sha256(token.encode("utf-8")).hexdigest(),
        )
        self.assertNotIn(token, response.get_data(as_text=True))

    def test_initial_admin_command_service_and_admin_overview(self):
        service = AuthService(self.manager)
        admin = service.create_initial_admin(
            "Initial Admin",
            "admin@example.com",
            "AdminPass123",
        )
        self.assertEqual(admin["role"], "admin")
        with self.assertRaises(APIError):
            service.create_initial_admin(
                "Second Admin",
                "second-admin@example.com",
                "AdminPass123",
            )
        login = self.client.post(
            "/api/auth/login",
            json={"email": "admin@example.com", "password": "AdminPass123"},
        )
        self.assertEqual(login.status_code, 200)
        overview = self.client.get("/api/admin/overview")
        self.assertEqual(overview.status_code, 200)
        self.assertEqual(overview.get_json()["registered_users"], 1)

    def test_protected_route_rejects_anonymous_requests_in_production_mode(self):
        app = create_app({"TESTING": False, "ENABLE_DATABASE": False})
        try:
            response = app.test_client().get("/api/history")
            self.assertEqual(response.status_code, 401)
            self.assertEqual(
                response.get_json()["error"]["code"],
                "authentication_required",
            )
        finally:
            app.extensions["factora_database_manager"].close()

    def test_mutating_auth_route_requires_csrf_even_before_first_user(self):
        app = create_app({"TESTING": False, "ENABLE_DATABASE": False})
        try:
            response = app.test_client().post(
                "/api/auth/register",
                json={
                    "full_name": "First User",
                    "email": "first@example.com",
                    "password": "SecurePass123",
                    "confirm_password": "SecurePass123",
                    "accept_terms": True,
                },
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(
                response.get_json()["error"]["code"],
                "csrf_validation_failed",
            )
        finally:
            app.extensions["factora_database_manager"].close()

    def test_login_rate_limit(self):
        for _ in range(8):
            response = self.client.post(
                "/api/auth/login",
                json={
                    "email": "unknown@example.com",
                    "password": "WrongPassword123",
                },
            )
            self.assertEqual(response.status_code, 401)
        limited = self.client.post(
            "/api/auth/login",
            json={
                "email": "unknown@example.com",
                "password": "WrongPassword123",
            },
        )
        self.assertEqual(limited.status_code, 429)


if __name__ == "__main__":
    unittest.main()
