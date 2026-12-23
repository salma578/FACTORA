"""Create required collections and indexes."""

from pymongo.errors import CollectionInvalid, PyMongoError

from backend.database.collections import (
    APPLICATION_SETTINGS,
    FEEDBACK,
    MODEL_METADATA,
    USERS,
    PASSWORD_RESET_TOKENS,
    VERIFICATIONS,
)
from backend.database.indexes import ensure_indexes
from backend.database.schemas import FEEDBACK_VALIDATOR, VERIFICATION_VALIDATOR


def ensure_database(database) -> dict[str, bool]:
    created = {}
    for name, validator in (
        (VERIFICATIONS, VERIFICATION_VALIDATOR),
        (FEEDBACK, FEEDBACK_VALIDATOR),
    ):
        try:
            database.create_collection(name, validator=validator)
            created[name] = True
        except CollectionInvalid:
            created[name] = False
    for name in (
        APPLICATION_SETTINGS,
        MODEL_METADATA,
        USERS,
        PASSWORD_RESET_TOKENS,
    ):
        try:
            database.create_collection(name)
            created[name] = True
        except CollectionInvalid:
            created[name] = False
    ensure_indexes(database)
    return created
