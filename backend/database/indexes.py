"""Idempotent MongoDB index creation."""

from backend.database.collections import (
    FEEDBACK,
    PASSWORD_RESET_TOKENS,
    USERS,
    VERIFICATIONS,
)


def ensure_indexes(database) -> None:
    verifications = database[VERIFICATIONS]
    verifications.create_index("verification_id", unique=True, name="verification_id_unique")
    verifications.create_index([("created_at", -1)], name="created_at_desc")
    verifications.create_index(
        [("prediction.classification", 1), ("created_at", -1)],
        name="prediction_created",
    )
    verifications.create_index(
        [("prediction.actual_model", 1), ("created_at", -1)],
        name="model_created",
    )
    verifications.create_index(
        [("is_bookmarked", 1), ("created_at", -1)],
        name="bookmark_created",
    )
    verifications.create_index(
        [("headline", "text"), ("article_preview", "text")],
        name="headline_article_text",
    )
    verifications.create_index("article_hash", name="article_hash")
    verifications.create_index(
        [("user_id", 1), ("created_at", -1)],
        name="user_created",
    )
    verifications.create_index(
        [("user_id", 1), ("is_bookmarked", 1), ("created_at", -1)],
        name="user_bookmark_created",
    )
    database[FEEDBACK].create_index("feedback_id", unique=True, name="feedback_id_unique")
    database[FEEDBACK].create_index(
        [("verification_id", 1), ("created_at", -1)],
        name="verification_feedback",
    )
    users = database[USERS]
    users.create_index("email_normalized", unique=True, name="email_normalized_unique")
    users.create_index([("role", 1), ("is_active", 1)], name="role_active")
    reset_tokens = database[PASSWORD_RESET_TOKENS]
    reset_tokens.create_index("token_hash", unique=True, name="reset_token_hash_unique")
    reset_tokens.create_index(
        [("expires_at", 1)],
        expireAfterSeconds=0,
        name="reset_token_expiry",
    )
