import sys
import logging
from datetime import timedelta
from pathlib import Path

from flask import Flask
from flask_cors import CORS


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config import BackendConfig
from backend.database.connection import DatabaseManager
from backend.errors import register_error_handlers
from backend.routes.api import api
from backend.routes.explanation_routes import explanation_api
from backend.routes.news_routes import news_api
from backend.routes.database_routes import database_api
from backend.routes.history_routes import history_api
from backend.routes.analytics_routes import analytics_api
from backend.routes.report_routes import report_api
from backend.services.news_service import NewsService
from backend.services.history_service import HistoryService
from backend.services.analytics_service import AnalyticsService
from backend.services.report_service import ReportService
from backend.utils.security import register_security_middleware
from backend.routes.auth_routes import auth_api


def create_app(config_override: dict | None = None) -> Flask:
    config = BackendConfig.from_env()
    config.validate_production_settings()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    app = Flask(__name__)
    app.secret_key = config.auth_secret
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.cookie_secure,
        PERMANENT_SESSION_LIFETIME=(
            timedelta(minutes=config.session_expiration_minutes)
        ),
    )
    app.config.update(
        API_VERSION=config.api_version,
        MAX_TEXT_LENGTH=config.max_text_length,
        MAX_CONTENT_LENGTH=config.max_content_length,
        NEWS_API_ENABLED=config.news_api_enabled,
        NEWS_API_MAX_RESULTS=config.news_api_max_results,
        NEWS_API_LANGUAGE=config.news_api_language,
        NEWS_API_LOOKBACK_DAYS=config.news_api_lookback_days,
        XAI_MAX_FEATURES=config.xai_max_features,
        XAI_LIME_SAMPLES=config.xai_lime_samples,
        XAI_DL_OCCLUSION_BATCH_SIZE=config.xai_dl_occlusion_batch_size,
        XAI_TIMEOUT_SECONDS=config.xai_timeout_seconds,
        ENABLE_DATABASE=config.enable_database,
        LIGHTWEIGHT_MODE=config.lightweight_mode,
        STORE_ARTICLE_CONTENT=config.store_article_content,
        FRONTEND_ORIGIN=config.frontend_origin,
        CORS_ORIGINS=config.cors_origins,
        SMTP_HOST=config.smtp_host,
        SMTP_PORT=config.smtp_port,
        SMTP_USER=config.smtp_user,
        SMTP_PASSWORD=config.smtp_password,
        SMTP_FROM=config.smtp_from,
        PASSWORD_RESET_EXPIRATION_MINUTES=config.password_reset_expiration_minutes,
    )
    if config_override:
        app.config.update(config_override)
    CORS(
        app,
        supports_credentials=True,
        resources={
            r"/api/*": {
                "origins": list(app.config["CORS_ORIGINS"]),
            }
        },
    )
    app.register_blueprint(api)
    app.register_blueprint(explanation_api)
    app.register_blueprint(news_api)
    app.register_blueprint(database_api)
    app.register_blueprint(history_api)
    app.register_blueprint(analytics_api)
    app.register_blueprint(report_api)
    app.register_blueprint(auth_api)
    app.extensions["factora_news_service"] = NewsService(
        api_key=config.news_api_key,
        base_url=config.news_api_base_url,
        timeout=config.news_api_timeout,
        max_results=config.news_api_max_results,
        lookback_days=config.news_api_lookback_days,
        language=config.news_api_language,
        cache_ttl=config.news_api_cache_ttl,
        enabled=config.news_api_enabled,
        retries=config.news_api_retries,
        cache_max_size=config.news_api_cache_max_size,
        provider=config.news_provider,
    )
    database_manager = DatabaseManager(
        uri=config.mongodb_uri,
        database_name=config.mongodb_database,
        connect_timeout_ms=config.mongodb_connect_timeout_ms,
        server_selection_timeout_ms=config.mongodb_server_selection_timeout_ms,
        enabled=config.enable_database,
    )
    app.extensions["factora_database_manager"] = database_manager
    app.extensions["factora_history_service"] = HistoryService(
        database_manager,
        store_article_content=config.store_article_content,
    )
    analytics_service = AnalyticsService(database_manager)
    app.extensions["factora_analytics_service"] = analytics_service
    app.extensions["factora_report_service"] = ReportService(
        app.extensions["factora_history_service"],
        analytics_service=analytics_service,
        store_article_content=config.store_article_content,
    )
    app.logger.info(
        "FACTORA application initialized; API=%s database=%s",
        config.api_version,
        config.mongodb_database,
    )
    app.logger.info(
        "Services configured: news_api=%s database_enabled=%s",
        "enabled" if config.news_api_enabled else "disabled",
        "enabled" if config.enable_database else "disabled",
    )
    register_error_handlers(app)
    register_security_middleware(app)
    return app


app = create_app()


if __name__ == "__main__":
    config = BackendConfig.from_env()
    app.run(
        host=config.host,
        port=config.port,
        debug=config.debug,
    )
