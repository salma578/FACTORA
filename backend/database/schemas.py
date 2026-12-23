"""MongoDB JSON-schema validators."""

VERIFICATION_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "verification_id",
            "prediction",
            "created_at",
            "updated_at",
            "schema_version",
        ],
        "properties": {
            "verification_id": {"bsonType": "string"},
            "headline": {"bsonType": ["string", "null"]},
            "article_preview": {"bsonType": ["string", "null"]},
            "article_hash": {"bsonType": ["string", "null"]},
            "prediction": {"bsonType": "object"},
            "news_verification": {"bsonType": ["object", "null"]},
            "explanation": {"bsonType": ["object", "null"]},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "schema_version": {"bsonType": "int"},
        },
    }
}

FEEDBACK_VALIDATOR = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["feedback_id", "verification_id", "category", "created_at"],
        "properties": {
            "feedback_id": {"bsonType": "string"},
            "verification_id": {"bsonType": "string"},
            "category": {"bsonType": "string"},
            "comment": {"bsonType": ["string", "null"]},
            "created_at": {"bsonType": "date"},
        },
    }
}
