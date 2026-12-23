"""MongoDB aggregation repository for FACTORA analytics."""

from datetime import datetime
from typing import Any

from backend.database.collections import FEEDBACK, VERIFICATIONS


class AnalyticsRepository:
    def __init__(self, database) -> None:
        self.verifications = database[VERIFICATIONS]
        self.feedback = database[FEEDBACK]

    def _match(self, filters: dict[str, Any]) -> dict[str, Any]:
        match: dict[str, Any] = {}
        if filters.get("user_id"):
            match["user_id"] = filters["user_id"]
        date_filter: dict[str, datetime] = {}
        if filters["date_from"]:
            date_filter["$gte"] = filters["date_from"]
        if filters["date_to"]:
            date_filter["$lte"] = filters["date_to"]
        if date_filter:
            match["created_at"] = date_filter
        if filters["model"]:
            match["prediction.actual_model"] = filters["model"]
        if filters["classification"]:
            match["prediction.classification"] = filters["classification"]
        if filters["bookmarked"] is not None:
            match["is_bookmarked"] = filters["bookmarked"]
        if filters["confidence_min"] != 0 or filters["confidence_max"] != 1:
            match["prediction.confidence"] = {
                "$gte": filters["confidence_min"],
                "$lte": filters["confidence_max"],
            }
        return match

    def live_analytics(self, filters: dict[str, Any]) -> dict[str, Any]:
        match = self._match(filters)
        interval = filters["interval"]
        if interval == "weekly":
            trend_id = {"$dateToString": {"format": "%Y-W%V", "date": "$created_at"}}
        elif interval == "monthly":
            trend_id = {"$dateToString": {"format": "%Y-%m", "date": "$created_at"}}
        else:
            trend_id = {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}}
        pipeline = [
            {"$match": match},
            {"$facet": {
                "totals": [{"$group": {
                    "_id": None,
                    "total": {"$sum": 1},
                    "bookmarked": {"$sum": {"$cond": ["$is_bookmarked", 1, 0]}},
                    "avg_confidence": {"$avg": "$prediction.confidence"},
                    "min_confidence": {"$min": "$prediction.confidence"},
                    "max_confidence": {"$max": "$prediction.confidence"},
                    "avg_processing": {"$avg": "$processing_time_ms"},
                    "min_processing": {"$min": "$processing_time_ms"},
                    "max_processing": {"$max": "$processing_time_ms"},
                    "explanations": {"$sum": {"$cond": [{"$ne": ["$explanation", None]}, 1, 0]}},
                    "explanation_failures": {"$sum": {"$cond": [{"$eq": ["$explanation", None]}, 1, 0]}},
                    "truncated_explanations": {"$sum": {"$cond": [{"$eq": ["$explanation.input_truncated", True]}, 1, 0]}},
                    "avg_explanation_processing": {"$avg": "$explanation.processing_time_ms"},
                    "confidence_values": {"$push": "$prediction.confidence"},
                    "processing_values": {"$push": "$processing_time_ms"},
                    "retrieved_article_count": {"$sum": {"$size": {"$ifNull": ["$news_verification.related_articles", []]}}},
                    "retrieval_failures": {"$sum": {"$cond": [{"$eq": ["$news_verification.api_status", "unavailable"]}, 1, 0]}},
                    "no_related_articles": {"$sum": {"$cond": [{"$lte": [{"$size": {"$ifNull": ["$news_verification.related_articles", []]}}, 0]}, 1, 0]}},
                }}],
                "classifications": [{"$group": {"_id": "$prediction.classification", "count": {"$sum": 1}}}],
                "models": [{"$group": {
                    "_id": "$prediction.actual_model",
                    "count": {"$sum": 1},
                    "avg_confidence": {"$avg": "$prediction.confidence"},
                    "avg_processing": {"$avg": "$processing_time_ms"},
                    "fallback": {"$sum": {"$cond": ["$prediction.fallback_used", 1, 0]}},
                }}],
                "confidence_buckets": [{"$bucket": {
                    "groupBy": "$prediction.confidence",
                    "boundaries": [0, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0000001],
                    "default": "malformed",
                    "output": {"count": {"$sum": 1}},
                }}],
                "trends": [{"$group": {
                    "_id": trend_id,
                    "total": {"$sum": 1},
                    "fake": {"$sum": {"$cond": [{"$eq": ["$prediction.classification", "potentially_fake"]}, 1, 0]}},
                    "real": {"$sum": {"$cond": [{"$eq": ["$prediction.classification", "potentially_real"]}, 1, 0]}},
                }}, {"$sort": {"_id": 1}}],
                "sources": [{"$unwind": {"path": "$news_verification.related_articles", "preserveNullAndEmptyArrays": True}},
                    {"$group": {
                        "_id": "$news_verification.related_articles.source_name",
                        "references": {"$sum": {"$cond": [{"$ne": ["$news_verification.related_articles", None]}, 1, 0]}},
                    }},
                    {"$sort": {"references": -1}},
                ],
                "explanation_methods": [{"$match": {"explanation": {"$ne": None}}},
                    {"$group": {"_id": "$explanation.method", "count": {"$sum": 1}}},
                ],
                "recent": [
                    {"$sort": {"created_at": -1}},
                    {"$limit": 50},
                    {"$project": {
                        "_id": 0,
                        "verification_id": 1,
                        "headline": 1,
                        "prediction": 1,
                        "processing_time_ms": 1,
                        "created_at": 1,
                    }},
                ],
            }},
        ]
        aggregate = list(self.verifications.aggregate(pipeline))
        result = aggregate[0] if aggregate else {}
        total_row = (result.get("totals") or [{}])[0]

        def median(values):
            valid = sorted(value for value in values if isinstance(value, (int, float)))
            if not valid:
                return None
            middle = len(valid) // 2
            if len(valid) % 2:
                return float(valid[middle])
            return float((valid[middle - 1] + valid[middle]) / 2)

        def percentile(values, fraction):
            valid = sorted(value for value in values if isinstance(value, (int, float)))
            if not valid:
                return None
            if len(valid) == 1:
                return float(valid[0])
            position = (len(valid) - 1) * fraction
            lower = int(position)
            upper = min(lower + 1, len(valid) - 1)
            weight = position - lower
            return float(valid[lower] * (1 - weight) + valid[upper] * weight)

        confidence_values = total_row.get("confidence_values", [])
        processing_values = total_row.get("processing_values", [])
        valid_confidence_count = sum(
            1 for value in confidence_values
            if isinstance(value, (int, float)) and 0 <= value <= 1
        )
        malformed_confidence_count = len(confidence_values) - valid_confidence_count

        # Feedback is aggregated under the same date/model/classification scope where model data exists.
        feedback_match: dict[str, Any] = {}
        if filters["date_from"] or filters["date_to"]:
            date_filter = {}
            if filters["date_from"]:
                date_filter["$gte"] = filters["date_from"]
            if filters["date_to"]:
                date_filter["$lte"] = filters["date_to"]
            feedback_match["created_at"] = date_filter
        feedback_groups = list(self.feedback.aggregate([
            {"$match": feedback_match},
            {"$group": {"_id": "$category", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]))

        return {
            "totals": {
                "total": total_row.get("total", 0),
                "bookmarked": total_row.get("bookmarked", 0),
                "average_confidence": total_row.get("avg_confidence"),
                "minimum_confidence": total_row.get("min_confidence"),
                "maximum_confidence": total_row.get("max_confidence"),
                "average_processing_time_ms": total_row.get("avg_processing"),
                "minimum_processing_time_ms": total_row.get("min_processing"),
                "maximum_processing_time_ms": total_row.get("max_processing"),
                "median_processing_time_ms": median(processing_values),
                "p95_processing_time_ms": percentile(processing_values, 0.95),
                "median_confidence": median(confidence_values),
                "explanation_count": total_row.get("explanations", 0),
                "explanation_failure_count": total_row.get("explanation_failures", 0),
                "truncated_explanation_count": total_row.get("truncated_explanations", 0),
                "average_explanation_time_ms": total_row.get("avg_explanation_processing"),
                "retrieved_article_references": total_row.get("retrieved_article_count", 0),
                "retrieval_failure_count": total_row.get("retrieval_failures", 0),
                "no_related_article_count": total_row.get("no_related_articles", 0),
                "excluded_malformed_confidence_count": malformed_confidence_count,
            },
            "classifications": result.get("classifications", []),
            "models": result.get("models", []),
            "confidence_buckets": result.get("confidence_buckets", []),
            "trends": result.get("trends", []),
            "sources": result.get("sources", []),
            "explanation_methods": result.get("explanation_methods", []),
            "feedback": feedback_groups,
            "recent": result.get("recent", []),
        }
