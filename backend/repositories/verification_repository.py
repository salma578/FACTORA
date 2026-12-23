"""Verification history repository."""

from datetime import datetime, timedelta, timezone
import re
from typing import Any

from bson import ObjectId
from pymongo import DESCENDING

from backend.database.collections import VERIFICATIONS


def serialize_document(document: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for key, value in document.items():
        if isinstance(value, ObjectId):
            result[key] = str(value)
        elif isinstance(value, dict):
            result[key] = serialize_document(value)
        elif isinstance(value, list):
            result[key] = [
                serialize_document(item) if isinstance(item, dict) else item
                for item in value
            ]
        elif isinstance(value, datetime):
            result[key] = value.astimezone(timezone.utc).isoformat()
        else:
            result[key] = value
    return result


class VerificationRepository:
    def __init__(self, database) -> None:
        self.collection = database[VERIFICATIONS]

    def insert(self, document: dict[str, Any]) -> bool:
        self.collection.insert_one(document)
        return True

    def find_by_id(self, verification_id: str, user_id: str | None = None) -> dict[str, Any] | None:
        document = self.collection.find_one(
            {
                "verification_id": verification_id,
                **({"user_id": user_id} if user_id else {}),
            },
            {"_id": 0},
        )
        return serialize_document(document) if document else None

    def find_recent_by_hash(
        self,
        article_hash: str,
        minutes: int = 5,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=minutes)
        document = self.collection.find_one(
            {
                "article_hash": article_hash,
                "created_at": {"$gte": cutoff},
                **({"user_id": user_id} if user_id else {}),
            },
            {"_id": 0},
            sort=[("created_at", DESCENDING)],
        )
        return serialize_document(document) if document else None

    def list_records(
        self,
        page: int,
        page_size: int,
        query: str = "",
        prediction: str = "",
        model: str = "",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        bookmarked: bool | None = None,
        sort: str = "newest",
        user_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        filters: dict[str, Any] = {}
        if user_id:
            filters["user_id"] = user_id
        if query:
            safe_query = re.escape(query[:100])
            filters["$or"] = [
                {"headline": {"$regex": safe_query, "$options": "i"}},
                {"article_preview": {"$regex": safe_query, "$options": "i"}},
                {"verification_id": {"$regex": safe_query, "$options": "i"}},
            ]
        if prediction:
            filters["prediction.classification"] = prediction
        if model:
            filters["prediction.actual_model"] = model
        if bookmarked is not None:
            filters["is_bookmarked"] = bookmarked
        if date_from or date_to:
            date_filter: dict[str, datetime] = {}
            if date_from:
                date_filter["$gte"] = date_from
            if date_to:
                date_filter["$lte"] = date_to
            filters["created_at"] = date_filter
        sort_direction = DESCENDING if sort != "oldest" else 1
        sort_field = "created_at"
        if sort == "confidence":
            sort_field = "prediction.confidence"
        total = self.collection.count_documents(filters)
        cursor = (
            self.collection.find(filters, {"_id": 0})
            .sort(sort_field, sort_direction)
            .skip((page - 1) * page_size)
            .limit(page_size)
        )
        return [
            serialize_document(document)
            for document in cursor
        ], total

    def delete(self, verification_id: str, user_id: str | None = None) -> bool:
        result = self.collection.delete_one(
            {
                "verification_id": verification_id,
                **({"user_id": user_id} if user_id else {}),
            }
        )
        return result.deleted_count == 1

    def set_bookmark(
        self,
        verification_id: str,
        is_bookmarked: bool,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        result = self.collection.find_one_and_update(
            {
                "verification_id": verification_id,
                **({"user_id": user_id} if user_id else {}),
            },
            {
                "$set": {
                    "is_bookmarked": is_bookmarked,
                    "updated_at": datetime.now(timezone.utc),
                }
            },
            projection={"_id": 0},
            return_document=True,
        )
        return serialize_document(result) if result else None

    def statistics(self, date_from=None, date_to=None, user_id: str | None = None) -> dict[str, Any]:
        match = {}
        if user_id:
            match["user_id"] = user_id
        if date_from or date_to:
            date_filter = {}
            if date_from:
                date_filter["$gte"] = date_from
            if date_to:
                date_filter["$lte"] = date_to
            match["created_at"] = date_filter
        pipeline = [
            {"$match": match},
            {
                "$facet": {
                    "totals": [
                        {
                            "$group": {
                                "_id": None,
                                "total": {"$sum": 1},
                                "average_confidence": {
                                    "$avg": "$prediction.confidence"
                                },
                                "average_processing_time_ms": {
                                    "$avg": "$processing_time_ms"
                                },
                                "bookmarked": {
                                    "$sum": {
                                        "$cond": ["$is_bookmarked", 1, 0]
                                    }
                                },
                                "with_explanation": {
                                    "$sum": {
                                        "$cond": [
                                            {"$ne": ["$explanation", None]},
                                            1,
                                            0,
                                        ]
                                    }
                                },
                                "with_news": {
                                    "$sum": {
                                        "$cond": [
                                            {
                                                "$gt": [
                                                    "$news_verification.source_count",
                                                    0,
                                                ]
                                            },
                                            1,
                                            0,
                                        ]
                                    }
                                },
                            }
                        }
                    ],
                    "predictions": [
                        {
                            "$group": {
                                "_id": "$prediction.classification",
                                "count": {"$sum": 1},
                            }
                        }
                    ],
                    "models": [
                        {
                            "$group": {
                                "_id": "$prediction.actual_model",
                                "count": {"$sum": 1},
                            }
                        }
                    ],
                    "dates": [
                        {
                            "$group": {
                                "_id": {
                                    "$dateToString": {
                                        "format": "%Y-%m-%d",
                                        "date": "$created_at",
                                    }
                                },
                                "count": {"$sum": 1},
                            }
                        },
                        {"$sort": {"_id": 1}},
                    ],
                }
            },
        ]
        result = next(iter(self.collection.aggregate(pipeline)), {})
        totals = (result.get("totals") or [{}])[0]
        return {
            "total_verifications": totals.get("total", 0),
            "potentially_fake_predictions": sum(
                item["count"]
                for item in result.get("predictions", [])
                if item["_id"] == "potentially_fake"
            ),
            "potentially_real_predictions": sum(
                item["count"]
                for item in result.get("predictions", [])
                if item["_id"] == "potentially_real"
            ),
            "other_prediction_statuses": {
                item["_id"]: item["count"]
                for item in result.get("predictions", [])
                if item["_id"] not in {"potentially_fake", "potentially_real"}
            },
            "average_model_confidence": totals.get("average_confidence"),
            "verifications_by_model": {
                item["_id"]: item["count"]
                for item in result.get("models", [])
                if item["_id"]
            },
            "verifications_by_date": {
                item["_id"]: item["count"]
                for item in result.get("dates", [])
            },
            "bookmarked_records": totals.get("bookmarked", 0),
            "news_evidence_available": totals.get("with_news", 0),
            "explanation_available": totals.get("with_explanation", 0),
            "average_processing_time_ms": totals.get(
                "average_processing_time_ms"
            ),
        }
