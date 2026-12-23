# FACTORA MongoDB schema

## Accounts and ownership

### users

- `_id`: MongoDB ObjectId
- `full_name`: display name
- `email`: entered address
- `email_normalized`: trimmed lowercase address; unique index
- `password_hash`: bcrypt hash only
- `role`: `user` or `admin`; public registration always sets `user`
- `is_active`: administrator-controlled account status
- `created_at`, `updated_at`, `last_login`: UTC BSON datetimes
- `session_version`: integer incremented on password changes and account status
  changes; older signed browser sessions become invalid
- `password_changed_at`: last password update, when present

### password_reset_tokens

- `user_id`: owning user ObjectId represented as a string
- `token_hash`: SHA-256 digest of the one-time token; unique index
- `expires_at`: UTC datetime with a MongoDB TTL index
- `used`, `created_at`, and optional `used_at`

The raw reset token is only sent in an email link; it is not stored in MongoDB
or returned by the API.

## Database

`factora_db`

## Collections

### verifications

Required fields:

- `verification_id`: unique string
- `prediction`: classification, label, confidence, probabilities, model
- `created_at`: UTC BSON datetime
- `updated_at`: UTC BSON datetime
- `schema_version`: integer

Optional fields:

- `headline`
- `article_preview`
- `article_hash`
- `input_type`
- `news_verification`
- `explanation`
- `processing_time_ms`
- `limitations`
- `is_bookmarked`
- `user_id`: owner ID for records created after account authentication was
  enabled

Full article content is not stored by default. `STORE_ARTICLE_CONTENT=false`
keeps `article_preview` empty. If enabled, the preview is limited.

### feedback

- `feedback_id`: unique string
- `verification_id`: saved verification identifier
- `category`: helpful, not_helpful, incorrect_prediction, or
  insufficient_evidence
- `comment`: optional comment limited to 1000 characters
- `created_at`: UTC BSON datetime

### application_settings

Reserved for application configuration metadata.

### model_metadata

Reserved for model version metadata.

## Indexes

`verifications`:

- Unique `verification_id`
- Descending `created_at`
- Compound prediction classification plus created time
- Compound actual model plus created time
- Compound bookmark plus created time
- Text index for headline and article preview
- Article hash
- Compound `user_id` plus creation date
- Compound `user_id`, bookmark state, and creation date

`feedback`:

- Unique `feedback_id`
- Compound verification ID plus created time

Indexes are created idempotently.

## Privacy

- API keys and database credentials are never stored in documents.
- Complete article content is disabled by default.
- Authenticated history, bookmarks, analytics, feedback, and saved PDF reports
  are filtered using the server-side session user ID.
- Existing records without `user_id` are preserved and are not assigned to a
  new account automatically. They remain outside personal history until an
  explicit, reviewed migration can establish ownership.
- Administrator aggregate statistics omit user-submitted article content and
  authentication fields.
