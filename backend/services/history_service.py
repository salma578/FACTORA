"""Verification history business logic."""

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

from pymongo.errors import PyMongoError

from backend.database.ensure import ensure_database
from backend.repositories.feedback_repository import FeedbackRepository
from backend.repositories.verification_repository import VerificationRepository


def normalize_input(headline: str, article: str) -> str:
    text = " ".join((headline, article)).casefold()
    return re.sub(r"\s+", " ", text).strip()


def article_hash(headline: str, article: str) -> str:
    return hashlib.sha256(normalize_input(headline, article).encode("utf-8")).hexdigest()


def _safe_preview(article: str, limit: int = 500) -> str:
    return re.sub(r"\s+", " ", article).strip()[:limit]


def build_verification_record(
    headline: str,
    article: str,
    result: dict[str, Any],
    explanation: dict[str, Any] | None,
    store_article_content: bool,
    user_id: str | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    article_preview = _safe_preview(article) if store_article_content else ""
    evidence = result.get("retrieved_articles") or []
    stored_articles = [
        {
            "source_name": item.get("source_name"),
            "source_id": item.get("source_id"),
            "title": item.get("title"),
            "url": item.get("url"),
            "published_at": item.get("published_at"),
            "description": item.get("description"),
            "relevance_score": item.get("relevance_score"),
            "evidence_classification": item.get(
                "evidence_classification"
            ),
        }
        for item in evidence[:20]
    ]
    explanation_record = None
    if explanation:
        explanation_record = {
            "method": explanation.get("explanation_method"),
            "target_class": explanation.get("explanation_target_class"),
            "important_features": explanation.get(
                "important_features",
                [],
            )[:15],
            "summary": explanation.get("explanation_summary"),
            "input_truncated": explanation.get("input_truncated", False),
            "processing_time_ms": explanation.get(
                "explanation_processing_time_ms"
            ),
            "limitations": explanation.get("limitations", []),
        }
    return {
        "user_id": user_id,
        "verification_id": result["verification_id"],
        "headline": headline,
        "article_preview": article_preview,
        "article_hash": article_hash(headline, article),
        "input_type": (
            "headline_only"
            if headline.strip() and not article.strip()
            else "article_only"
            if article.strip() and not headline.strip()
            else "headline_and_article"
        ),
        "prediction": {
            "classification": result["ai_prediction"],
            "label": result.get("label"),
            "confidence": result.get("ai_confidence"),
            "probabilities": {
                "potentially_fake": result.get("fake_news_probability"),
                "potentially_real": result.get("real_news_probability"),
            },
            "requested_model": result.get("requested_model"),
            "actual_model": result.get("actual_model"),
            "model_version": "factora-v1",
            "fallback_used": result.get("fallback", False),
            "fallback_reason": result.get("fallback_reason"),
        },
        "news_verification": {
            "status": result.get("evidence_status"),
            "search_queries": result.get("generated_search_queries", []),
            "related_articles": stored_articles,
            "source_count": result.get("number_of_distinct_sources", 0),
            "retrieval_timestamp": result.get("verification_timestamp"),
            "api_status": result.get("news_api_availability"),
        },
        "explanation": explanation_record,
        "processing_time_ms": result.get("processing_duration_ms"),
        "limitations": result.get("system_limitations", []),
        "is_bookmarked": False,
        "created_at": now,
        "updated_at": now,
        "schema_version": 1,
    }


class HistoryService:
    def __init__(
        self,
        database_manager,
        store_article_content: bool,
    ) -> None:
        self.database_manager = database_manager
        self.store_article_content = store_article_content

    def _repository(self) -> VerificationRepository:
        database = self.database_manager.get_database()
        ensure_database(database)
        return VerificationRepository(database)

    def save(
        self,
        headline: str,
        article: str,
        result: dict[str, Any],
        explanation: dict[str, Any] | None,
        allow_duplicate: bool,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        if not self.database_manager.enabled:
            return {
                "history_saved": False,
                "history_warning": "Database storage is disabled.",
                "duplicate": False,
            }
        try:
            repository = self._repository()
            record = build_verification_record(
                headline,
                article,
                result,
                explanation,
                self.store_article_content,
                user_id,
            )
            if not allow_duplicate:
                existing = repository.find_recent_by_hash(
                    record["article_hash"],
                    user_id=user_id,
                )
                if existing:
                    return {
                        "history_saved": True,
                        "history_warning": None,
                        "duplicate": True,
                        "record": existing,
                    }
            repository.insert(record)
            return {
                "history_saved": True,
                "history_warning": None,
                "duplicate": False,
                "record": record,
            }
        except (PyMongoError, RuntimeError, OSError) as error:
            return {
                "history_saved": False,
                "history_warning": (
                    "Verification completed, but history storage failed."
                ),
                "duplicate": False,
                "error": str(error),
            }

    def list(
        self,
        page: int,
        page_size: int,
        query: str,
        prediction: str,
        model: str,
        date_from,
        date_to,
        bookmarked,
        sort: str,
        user_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        repository = self._repository()
        return repository.list_records(
            page,
            page_size,
            query,
            prediction,
            model,
            date_from,
            date_to,
            bookmarked,
            sort,
            user_id,
        )

    def get(self, verification_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        return self._repository().find_by_id(verification_id, user_id)

    def delete(self, verification_id: str, user_id: str | None = None) -> bool:
        return self._repository().delete(verification_id, user_id)

    def bookmark(
        self,
        verification_id: str,
        is_bookmarked: bool,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        return self._repository().set_bookmark(
            verification_id,
            is_bookmarked,
            user_id,
        )

    def statistics(self, date_from=None, date_to=None, user_id: str | None = None) -> dict[str, Any]:
        return self._repository().statistics(date_from, date_to, user_id)

    def clear_all(self, user_id: str | None = None) -> int:
        database = self.database_manager.get_database()
        ensure_database(database)
        filters = {"user_id": user_id} if user_id else {}
        result = database["verifications"].delete_many(filters)
        return int(result.deleted_count)

    def feedback(
        self,
        feedback_id: str,
        verification_id: str,
        category: str,
        comment: str | None,
        user_id: str | None = None,
    ) -> bool:
        database = self.database_manager.get_database()
        ensure_database(database)
        repository = FeedbackRepository(database)
        repository.insert(
            {
                "feedback_id": feedback_id,
                "verification_id": verification_id,
                "category": category,
                "comment": comment,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc),
            }
        )
        return True

    def feedback_summary(self) -> dict[str, Any]:
        database = self.database_manager.get_database()
        ensure_database(database)
        return FeedbackRepository(database).summary()
