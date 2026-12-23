"""Environment-backed Flask configuration."""

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class BackendConfig:
    host: str = "127.0.0.1"
    port: int = 5000
    debug: bool = False
    api_version: str = "1.0.0"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    max_content_length: int = 1_048_576
    max_text_length: int = 10_000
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

    @classmethod
    def from_env(cls) -> "BackendConfig":
        origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        )
        return cls(
            host=os.getenv("FLASK_HOST", "127.0.0.1"),
            port=int(os.getenv("FLASK_PORT", "5000")),
            debug=_bool(os.getenv("FLASK_DEBUG"), default=False),
            api_version=os.getenv("API_VERSION", "1.0.0"),
            cors_origins=tuple(
                origin.strip() for origin in origins.split(",") if origin.strip()
            ),
            max_content_length=int(
                os.getenv("MAX_CONTENT_LENGTH", "1048576")
            ),
            max_text_length=int(os.getenv("MAX_TEXT_LENGTH", "10000")),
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
            news_api_enabled=_bool(
                os.getenv("NEWS_API_ENABLED"),
                default=True,
            ),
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
            auth_secret=os.getenv(
                "AUTH_SECRET",
                os.getenv("FLASK_SECRET_KEY", secrets.token_urlsafe(32)),
            ),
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
        )
