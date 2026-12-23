"""Feedback repository."""

from datetime import datetime, timezone
from typing import Any

from backend.database.collections import FEEDBACK
from backend.repositories.verification_repository import serialize_document


class FeedbackRepository:
    def __init__(self, database) -> None:
        self.collection = database[FEEDBACK]

    def insert(self, document: dict[str, Any]) -> bool:
        self.collection.insert_one(document)
        return True

    def summary(self) -> dict[str, Any]:
        pipeline = [
            {
                "$group": {
                    "_id": "$category",
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"count": -1}},
        ]
        return {
            item["_id"]: item["count"]
            for item in self.collection.aggregate(pipeline)
        }
