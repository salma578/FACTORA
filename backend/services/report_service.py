"""PDF report service using server snapshots and existing verification data."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from pymongo.errors import PyMongoError

from backend.services.model_service import get_model_comparison
from backend.utils.report_helpers import make_filename, make_report_id


class ReportService:
    def __init__(
        self,
        history_service,
        analytics_service=None,
        ttl_minutes=30,
        store_article_content=False,
    ) -> None:
        self.history_service = history_service
        self.analytics_service = analytics_service
        self.ttl = timedelta(minutes=ttl_minutes)
        self.store_article_content = store_article_content
        self._snapshots: dict[str, tuple[datetime, dict[str, Any]]] = {}
        self._lock = Lock()
        self._pdf_generator = None
        self._pdf_generator_lock = Lock()

    def _get_pdf_generator(self):
        if self._pdf_generator is None:
            with self._pdf_generator_lock:
                if self._pdf_generator is None:
                    from backend.services.pdf_generator import PdfGenerator

                    self._pdf_generator = PdfGenerator()
        return self._pdf_generator

    def status(self) -> dict[str, Any]:
        try:
            get_model_comparison()
        except Exception:
            pass
        return {
            "available": True,
            "generator": "ReportLab",
            "formats": ["pdf"],
            "temporary_snapshots": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def create_snapshot(
        self,
        result: dict[str, Any],
        user_id: str | None = None,
    ) -> str:
        snapshot_id = str(uuid4())
        snapshot = deepcopy(result)
        if not self.store_article_content:
            snapshot["article"] = ""
            snapshot["article_preview"] = ""
        snapshot["verification_id"] = snapshot.get("verification_id")
        snapshot["_snapshot"] = True
        snapshot["_snapshot_user_id"] = user_id
        now = datetime.now(timezone.utc)
        with self._lock:
            self._snapshots[snapshot_id] = (now + self.ttl, snapshot)
            expired = [
                key for key, (expires, _) in self._snapshots.items()
                if expires <= now
            ]
            for key in expired:
                self._snapshots.pop(key, None)
        return snapshot_id

    def get_snapshot(
        self,
        snapshot_id: str,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc)
        with self._lock:
            entry = self._snapshots.get(snapshot_id)
            if not entry:
                return None
            expires, snapshot = entry
            if snapshot.get("_snapshot_user_id") != user_id:
                return None
            if expires <= now:
                self._snapshots.pop(snapshot_id, None)
                return None
            return deepcopy(snapshot)

    def get_saved_verification(
        self,
        verification_id: str,
        user_id: str | None = None,
    ) -> dict[str, Any] | None:
        if not self.history_service:
            return None
        try:
            record = self.history_service.get(verification_id, user_id)
        except (PyMongoError, RuntimeError, OSError):
            raise
        if not record:
            return None
        return self._normalize_saved_record(record)

    def _normalize_saved_record(self, record: dict[str, Any]) -> dict[str, Any]:
        prediction = record.get("prediction", {})
        news = record.get("news_verification", {})
        explanation = record.get("explanation")
        explanation_payload = None
        if explanation:
            explanation_payload = {
                "status": "available",
                "method": explanation.get("method"),
                "target_class": explanation.get("target_class"),
                "important_features": explanation.get("important_features", []),
                "summary": explanation.get("summary"),
                "processing_time_ms": explanation.get("processing_time_ms"),
            }
        return {
            "verification_id": record.get("verification_id"),
            "created_at": record.get("created_at"),
            "timestamp": record.get("created_at"),
            "headline": record.get("headline"),
            "article_preview": record.get("article_preview"),
            "input_type": record.get("input_type"),
            "prediction": {
                "classification": prediction.get("classification"),
                "label": prediction.get("label"),
                "confidence": prediction.get("confidence"),
                "probabilities": prediction.get("probabilities", {}),
                "actual_model": prediction.get("actual_model"),
                "requested_model": prediction.get("requested_model"),
                "fallback_used": prediction.get("fallback_used", False),
                "fallback_reason": prediction.get("fallback_reason"),
            },
            "news_verification": news,
            "evidence_status": news.get("status"),
            "retrieved_articles": news.get("related_articles", []),
            "explanation": explanation_payload,
            "explanation_error": None,
            "processing_time_ms": record.get("processing_time_ms"),
            "history": {"saved": True},
            "history_saved": True,
            "limitations": record.get("limitations", []),
        }

    def generate_verification_pdf(self, data, options, report_type="verification"):
        report_id = make_report_id()
        data = deepcopy(data)
        data["_model_performance"] = get_model_comparison()
        pdf = self._get_pdf_generator().generate_verification(
            data,
            report_id,
            options,
        )
        filename = make_filename(report_type, report_id)
        return pdf, filename, report_id

    def generate_analytics_pdf(self, filters):
        if not self.analytics_service:
            return None
        live = self.analytics_service.live(filters)
        performance = self.analytics_service.model_performance()
        report_id = make_report_id()
        pdf = self._get_pdf_generator().generate_analytics(
            live,
            performance,
            filters,
            report_id,
        )
        filename = make_filename("analytics", report_id)
        return pdf, filename, report_id
