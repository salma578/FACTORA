"""Analytics service for live MongoDB data and saved evaluation reports."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.database.ensure import ensure_database
from backend.repositories.analytics_repository import AnalyticsRepository
from backend.services.model_service import get_model_comparison, get_model_status


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class AnalyticsService:
    def __init__(self, database_manager) -> None:
        self.database_manager = database_manager

    def _repository(self) -> AnalyticsRepository:
        database = self.database_manager.get_database()
        ensure_database(database)
        return AnalyticsRepository(database)

    def live(self, filters: dict[str, Any]) -> dict[str, Any]:
        return self._repository().live_analytics(filters)

    def model_performance(self) -> dict[str, Any]:
        return get_model_comparison()

    def system_status(self) -> dict[str, Any]:
        from flask import current_app
        manager = current_app.extensions.get("factora_database_manager")
        news = current_app.extensions.get("factora_news_service")
        status = get_model_status()
        database_status = manager.status() if manager else {"available": False}
        news_status = news.status() if news else {"availability_status": "not_configured"}
        return {
            "flask_backend": "available",
            "mongodb": "available" if database_status.get("available") else "unavailable",
            "classical_ml": "available" if any(
                item["available"] for item in status["models"] if item["type"] == "ML"
            ) else "unavailable",
            "distilbert": "available" if any(
                item["available"] for item in status["models"] if item["id"] == "distilbert"
            ) else "unavailable",
            "news_api": news_status.get("availability_status", "not_checked"),
            "news_provider": news_status.get("provider", "unknown"),
            "explainable_ai": "available" if any(
                item["available"] and item["type"] == "ML"
                for item in status["models"]
            ) else "degraded",
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

