"""Environment-backed Flask configuration."""

import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from flask import current_app, has_app_context
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _is_https_origin(value: str) -> bool:
    parsed = urlsplit(value)
    return (
        parsed.scheme == "https"
        and bool(parsed.netloc)
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
        and not parsed.username
        and not parsed.password
    )


@dataclass(frozen=True)
class BackendConfig:
    host: str = "127.0.0.1"
    port: int = 5000
    debug: bool = False
    production: bool = False
    api_version: str = "1.0.0"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    max_content_length: int = 1_048_576
    max_text_length: int = 10_000
    news_provider: str = "newsapi"
    news_api_key: str = ""
    news_api_base_url: str = "https://newsapi.org/v2"
    news_api_timeout: float = 15.0
    news_api_max_results: int = 20
    news_api_lookback_days: int = 30
    news_api_language: str = "en"
    news_api_cache_ttl: int = 900
    news_api_enabled: bool = True
    news_api_retries: int = 2
    news_api_cache_max_size: int = 128
    xai_max_features: int = 15
    xai_lime_samples: int = 100
    xai_dl_occlusion_batch_size: int = 8
    xai_timeout_seconds: float = 120.0
    mongodb_uri: str = "mongodb://127.0.0.1:27017/"
    mongodb_database: str = "factora_db"
    mongodb_connect_timeout_ms: int = 5000
    mongodb_server_selection_timeout_ms: int = 5000
    enable_database: bool = True
    store_article_content: bool = False
    auth_secret: str = ""
    frontend_origin: str = "http://localhost:5173"
    session_expiration_minutes: int = 480
    cookie_secure: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    password_reset_expiration_minutes: int = 30
    lightweight_mode: bool = False

    @classmethod
    def from_env(cls) -> "BackendConfig":
        production = os.getenv("ENVIRONMENT", "").strip().lower() == "production"
        news_provider = (
            os.getenv("NEWS_PROVIDER", "").strip().lower()
            or ("gdelt" if production else "newsapi")
        )
        if news_provider not in {"newsapi", "gdelt"}:
            raise RuntimeError("NEWS_PROVIDER must be 'newsapi' or 'gdelt'.")
        news_enabled = os.getenv("NEWS_ENABLED")
        if news_enabled is None:
            news_enabled = os.getenv("NEWS_API_ENABLED")
        origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        )
        auth_secret = (
            os.getenv("AUTH_SECRET")
            or os.getenv("FLASK_SECRET_KEY")
            or ("" if production else secrets.token_urlsafe(32))
        )
        return cls(
            host=os.getenv("FLASK_HOST", "127.0.0.1"),
            port=int(os.getenv("FLASK_PORT", "5000")),
            debug=_bool(os.getenv("FLASK_DEBUG"), default=False),
            production=production,
            api_version=os.getenv("API_VERSION", "1.0.0"),
            cors_origins=tuple(
                origin.strip() for origin in origins.split(",") if origin.strip()
            ),
            max_content_length=int(
                os.getenv("MAX_CONTENT_LENGTH", "1048576")
            ),
            max_text_length=int(os.getenv("MAX_TEXT_LENGTH", "10000")),
            news_provider=news_provider,
            news_api_key=os.getenv("NEWS_API_KEY", "").strip(),
            news_api_base_url=os.getenv(
                "NEWS_API_BASE_URL",
                "https://newsapi.org/v2",
            ).strip(),
            news_api_timeout=float(os.getenv("NEWS_API_TIMEOUT", "15")),
            news_api_max_results=int(
                os.getenv("NEWS_API_MAX_RESULTS", "20")
            ),
            news_api_lookback_days=int(
                os.getenv("NEWS_API_LOOKBACK_DAYS", "30")
            ),
            news_api_language=os.getenv("NEWS_API_LANGUAGE", "en").strip(),
            news_api_cache_ttl=int(os.getenv("NEWS_API_CACHE_TTL", "900")),
            news_api_enabled=_bool(news_enabled, default=True),
            news_api_retries=int(os.getenv("NEWS_API_RETRIES", "2")),
            news_api_cache_max_size=int(
                os.getenv("NEWS_API_CACHE_MAX_SIZE", "128")
            ),
            xai_max_features=int(os.getenv("XAI_MAX_FEATURES", "15")),
            xai_lime_samples=int(os.getenv("XAI_LIME_SAMPLES", "100")),
            xai_dl_occlusion_batch_size=int(
                os.getenv("XAI_DL_OCCLUSION_BATCH_SIZE", "8")
            ),
            xai_timeout_seconds=float(
                os.getenv("XAI_TIMEOUT_SECONDS", "120")
            ),
            mongodb_uri=os.getenv(
                "MONGODB_URI",
                "mongodb://127.0.0.1:27017/",
            ),
            mongodb_database=os.getenv(
                "MONGODB_DATABASE",
                "factora_db",
            ),
            mongodb_connect_timeout_ms=int(
                os.getenv("MONGODB_CONNECT_TIMEOUT_MS", "5000")
            ),
            mongodb_server_selection_timeout_ms=int(
                os.getenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "5000")
            ),
            enable_database=_bool(
                os.getenv("ENABLE_DATABASE"),
                default=True,
            ),
            store_article_content=_bool(
                os.getenv("STORE_ARTICLE_CONTENT"),
                default=False,
            ),
            auth_secret=auth_secret,
            frontend_origin=os.getenv(
                "FRONTEND_ORIGIN",
                "http://localhost:5173",
            ).rstrip("/"),
            session_expiration_minutes=int(
                os.getenv("SESSION_EXPIRATION_MINUTES", "480")
            ),
            cookie_secure=_bool(
                os.getenv("AUTH_COOKIE_SECURE"),
                default=False,
            ),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER", "").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
            smtp_from=os.getenv("SMTP_FROM", "").strip(),
            password_reset_expiration_minutes=int(
                os.getenv("PASSWORD_RESET_EXPIRATION_MINUTES", "30")
            ),
            lightweight_mode=_bool(
                os.getenv("LIGHTWEIGHT_MODE"),
                default=False,
            ),
        )

    def validate_production_settings(self) -> None:
        if not self.production:
            return
        if (
            len(self.auth_secret) < 32
            or "replace-with" in self.auth_secret.lower()
            or "change-me" in self.auth_secret.lower()
        ):
            raise RuntimeError(
                "Production requires a non-placeholder AUTH_SECRET with at least 32 characters."
            )
        if not self.cookie_secure:
            raise RuntimeError("Production requires AUTH_COOKIE_SECURE=true.")
        if not self.enable_database:
            raise RuntimeError("Production requires ENABLE_DATABASE=true.")
        if self.news_provider != "gdelt":
            raise RuntimeError(
                "Production requires NEWS_PROVIDER=gdelt; NewsAPI's Developer plan is for development use."
            )
        if not _is_https_origin(self.frontend_origin):
            raise RuntimeError("Production FRONTEND_ORIGIN must be an HTTPS origin.")
        if self.frontend_origin not in self.cors_origins:
            raise RuntimeError(
                "Production FRONTEND_ORIGIN must also be listed in CORS_ORIGINS."
            )
        if not self.cors_origins or any(
            origin == "*" or not _is_https_origin(origin)
            for origin in self.cors_origins
        ):
            raise RuntimeError(
                "Production CORS_ORIGINS must contain only explicit HTTPS origins."
            )
        mongo = urlsplit(self.mongodb_uri)
        mongo_options = parse_qs(mongo.query, keep_blank_values=True)
        tls_options = [
            value.strip().lower()
            for key, values in mongo_options.items()
            if key.lower() in {"tls", "ssl"}
            for value in values
        ]
        mongo_tls_disabled = any(
            value == "false"
            for value in tls_options
        )
        mongo_tls = not mongo_tls_disabled and (
            mongo.scheme == "mongodb+srv"
            or any(value == "true" for value in tls_options)
        )
        if (
            mongo.scheme not in {"mongodb", "mongodb+srv"}
            or not mongo.hostname
            or mongo.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
            or not mongo_tls
        ):
            raise RuntimeError(
                "Production requires a remote TLS-enabled MongoDB URI in MONGODB_URI."
            )


def lightweight_mode_enabled() -> bool:
    if has_app_context():
        return bool(current_app.config.get("LIGHTWEIGHT_MODE", False))
    return _bool(os.getenv("LIGHTWEIGHT_MODE"), default=False)
