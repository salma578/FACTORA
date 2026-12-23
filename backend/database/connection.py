"""Shared MongoDB client and safe connection status."""

from datetime import datetime, timezone
from typing import Any

from pymongo import MongoClient
from pymongo.errors import PyMongoError


class DatabaseManager:
    def __init__(
        self,
        uri: str,
        database_name: str,
        connect_timeout_ms: int,
        server_selection_timeout_ms: int,
        enabled: bool,
    ) -> None:
        self.uri = uri
        self.database_name = database_name
        self.connect_timeout_ms = connect_timeout_ms
        self.server_selection_timeout_ms = server_selection_timeout_ms
        self.enabled = enabled
        self._client: MongoClient | None = None

    def get_client(self) -> MongoClient:
        if not self.enabled:
            raise RuntimeError("Database storage is disabled.")
        if self._client is None:
            self._client = MongoClient(
                self.uri,
                connectTimeoutMS=self.connect_timeout_ms,
                serverSelectionTimeoutMS=self.server_selection_timeout_ms,
                retryWrites=True,
            )
        return self._client

    def get_database(self):
        return self.get_client()[self.database_name]

    def ping(self) -> bool:
        if not self.enabled:
            return False
        try:
            self.get_client().admin.command("ping")
            return True
        except PyMongoError:
            return False

    def status(self) -> dict[str, Any]:
        if not self.enabled:
            return {
                "enabled": False,
                "connected": False,
                "available": False,
                "database_name": self.database_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error": "Database storage is disabled.",
            }
        try:
            connected = self.ping()
            return {
                "enabled": True,
                "connected": connected,
                "available": connected,
                "database_name": self.database_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error": None if connected else "MongoDB is unavailable.",
            }
        except Exception:
            return {
                "enabled": True,
                "connected": False,
                "available": False,
                "database_name": self.database_name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error": "MongoDB connection failed.",
            }

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
