"""MongoDB repositories for FACTORA accounts and password resets."""

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId

from backend.database.collections import PASSWORD_RESET_TOKENS, USERS, VERIFICATIONS


def serialize_user(document: dict[str, Any] | None) -> dict[str, Any] | None:
    if not document:
        return None
    return {
        "id": str(document["_id"]),
        "full_name": document["full_name"],
        "email": document["email"],
        "role": document["role"],
        "is_active": document["is_active"],
        "created_at": document["created_at"].isoformat(),
        "updated_at": document["updated_at"].isoformat(),
        "last_login": (
            document["last_login"].isoformat()
            if document.get("last_login")
            else None
        ),
    }


class AuthRepository:
    def __init__(self, database) -> None:
        self.users = database[USERS]
        self.reset_tokens = database[PASSWORD_RESET_TOKENS]

    def has_users(self) -> bool:
        return self.users.estimated_document_count() > 0

    def find_by_email(self, email_normalized: str):
        return self.users.find_one({"email_normalized": email_normalized})

    def find_by_id(self, user_id: str):
        try:
            return self.users.find_one({"_id": ObjectId(user_id)})
        except (TypeError, ValueError):
            return None

    def session_version(self, user_id: str) -> int | None:
        try:
            document = self.users.find_one(
                {"_id": ObjectId(user_id)},
                {"session_version": 1},
            )
        except (TypeError, ValueError):
            return None
        if not document:
            return None
        return int(document.get("session_version", 0))

    def create_user(self, full_name: str, email: str, password_hash: str):
        now = datetime.now(timezone.utc)
        document = {
            "full_name": full_name,
            "email": email,
            "email_normalized": email.lower(),
            "password_hash": password_hash,
            "role": "user",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
            "last_login": None,
            "session_version": 0,
        }
        result = self.users.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def update_last_login(self, user_id: str) -> None:
        self.users.update_one(
            {"_id": ObjectId(user_id)},
            {"$set": {
                "last_login": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
            }},
        )

    def update_profile(self, user_id: str, full_name: str) -> dict[str, Any] | None:
        now = datetime.now(timezone.utc)
        document = self.users.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {"$set": {"full_name": full_name, "updated_at": now}},
            return_document=True,
        )
        return serialize_user(document)

    def update_password(self, user_id: str, password_hash: str) -> bool:
        result = self.users.update_one(
            {"_id": ObjectId(user_id)},
            {
                "$set": {
                    "password_hash": password_hash,
                    "updated_at": datetime.now(timezone.utc),
                    "password_changed_at": datetime.now(timezone.utc),
                },
                "$inc": {"session_version": 1},
            },
        )
        return result.matched_count == 1

    def create_reset_token(
        self,
        user_id: str,
        token_hash: str,
        expires_at: datetime,
    ) -> None:
        now = datetime.now(timezone.utc)
        self.reset_tokens.insert_one({
            "user_id": user_id,
            "token_hash": token_hash,
            "expires_at": expires_at,
            "used": False,
            "created_at": now,
        })

    def find_reset_token(self, token_hash: str):
        return self.reset_tokens.find_one({
            "token_hash": token_hash,
            "used": False,
            "expires_at": {"$gt": datetime.now(timezone.utc)},
        })

    def consume_reset_token(self, token_hash: str) -> bool:
        result = self.reset_tokens.update_one(
            {
                "token_hash": token_hash,
                "used": False,
                "expires_at": {"$gt": datetime.now(timezone.utc)},
            },
            {"$set": {"used": True, "used_at": datetime.now(timezone.utc)}},
        )
        return result.matched_count == 1

    def discard_reset_token(self, token_hash: str) -> None:
        self.reset_tokens.delete_one({"token_hash": token_hash, "used": False})

    def invalidate_user_reset_tokens(self, user_id: str) -> None:
        self.reset_tokens.update_many(
            {"user_id": user_id, "used": False},
            {"$set": {"used": True, "used_at": datetime.now(timezone.utc)}},
        )

    def has_admins(self) -> bool:
        return self.users.count_documents({"role": "admin"}, limit=1) > 0

    def create_initial_admin(self, full_name: str, email: str, password_hash: str):
        now = datetime.now(timezone.utc)
        document = {
            "full_name": full_name,
            "email": email,
            "email_normalized": email.lower(),
            "password_hash": password_hash,
            "role": "admin",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
            "last_login": None,
            "session_version": 0,
        }
        result = self.users.insert_one(document)
        document["_id"] = result.inserted_id
        return document

    def list_admin_users(
        self,
        query: str = "",
        page: int = 1,
        page_size: int = 20,
        active: bool | None = None,
    ):
        filters: dict[str, Any] = (
            {"is_active": active} if active is not None else {}
        )
        if query:
            import re
            safe = re.escape(query[:100])
            filters["$or"] = [
                {"full_name": {"$regex": safe, "$options": "i"}},
                {"email": {"$regex": safe, "$options": "i"}},
            ]
        total = self.users.count_documents(filters)
        cursor = self.users.find(filters, {"password_hash": 0}).sort(
            "created_at", -1
        ).skip((page - 1) * page_size).limit(page_size)
        records = []
        for document in cursor:
            records.append({
                "id": str(document["_id"]),
                "full_name": document["full_name"],
                "email": document["email"],
                "role": document["role"],
                "is_active": document["is_active"],
                "created_at": document["created_at"].isoformat(),
                "last_login": (
                    document["last_login"].isoformat()
                    if document.get("last_login")
                    else None
                ),
            })
        return records, total

    def admin_overview(self) -> dict[str, Any]:
        active_users = self.users.count_documents({"is_active": True})
        disabled_users = self.users.count_documents({"is_active": False})
        verifications = self.users.database[VERIFICATIONS]
        prediction_counts = {
            item["_id"]: item["count"]
            for item in verifications.aggregate([
                {
                    "$group": {
                        "_id": "$prediction.classification",
                        "count": {"$sum": 1},
                    }
                }
            ])
        }
        model_counts = {
            item["_id"]: item["count"]
            for item in verifications.aggregate([
                {
                    "$group": {
                        "_id": "$prediction.actual_model",
                        "count": {"$sum": 1},
                    }
                }
            ])
            if item["_id"]
        }
        return {
            "registered_users": active_users + disabled_users,
            "active_users": active_users,
            "disabled_users": disabled_users,
            "total_verifications": verifications.count_documents({}),
            "potentially_real_predictions": prediction_counts.get(
                "potentially_real",
                0,
            ),
            "potentially_fake_predictions": prediction_counts.get(
                "potentially_fake",
                0,
            ),
            "model_usage": model_counts,
        }

    def set_user_active(self, user_id: str, is_active: bool) -> dict[str, Any] | None:
        document = self.users.find_one_and_update(
            {"_id": ObjectId(user_id)},
            {"$set": {
                "is_active": is_active,
                "updated_at": datetime.now(timezone.utc),
            }, "$inc": {"session_version": 1}},
            return_document=True,
        )
        return serialize_user(document)
