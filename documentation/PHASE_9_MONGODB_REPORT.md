# FACTORA Phase 9 MongoDB report

## Status

Phase 9 is complete.

## Local MongoDB verification

- MongoDB Community Server 9.0.9 installed locally.
- Windows service `MongoDB` is running automatically.
- PyMongo 4.20.3 connects successfully.
- Database `factora_db` is available.
- Collections and indexes were initialized through the database API.

## Implemented

- Shared lazy MongoClient and safe database status.
- `factora_db` collections and JSON-schema validation.
- Idempotent collection and index creation.
- Verification record repository.
- Automatic verification storage through `/api/verify`.
- Duplicate hash handling with optional intentional re-verification.
- History pagination, search, filters, sorting, details, deletion, and bookmarks.
- Feedback submission and summary.
- MongoDB aggregation statistics.
- Database health endpoint.
- Graceful database failure fallback.
- Privacy controls and no full article storage by default.
- React history page, details, filters, pagination, bookmark, delete, and feedback.

## Actual integration evidence

The dedicated `factora_test_db` integration suite passed:

```text
Ran 5 tests
OK
```

The tests verified:

- MongoDB connection.
- Collection creation.
- Actual index creation.
- Verification save/get/delete.
- Duplicate handling.
- Bookmark persistence.
- History pagination/search.
- Feedback storage.
- MongoDB statistics aggregation.
- Database API routes.
- Actual `/api/verify` storage.

The full project suite passed:

```text
Ran 51 tests
OK
```

React frontend build and lint passed.

## Database failure behavior

When MongoDB is unavailable:

- Flask continues running.
- ML and DL prediction continue.
- News API verification continues.
- `/api/verify` returns `history_saved=false` and a safe warning.
- History APIs return a clear database-unavailable error.

## Privacy and limitations

- Full article content is disabled by default.
- Article hashes and limited previews are used.
- API keys and database credentials are not stored in documents.
- History is a single-user local-development feature.
- Public deployment requires authentication and record ownership controls.
- MongoDB is local and no paid cloud service is required.
