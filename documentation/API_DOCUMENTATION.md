# FACTORA Phase 6 REST API

Base URL: `http://127.0.0.1:5000`

All API responses are JSON. A successful prediction response includes a unique
request ID and timestamp. Prediction labels are always `potentially_fake` or
`potentially_real`.

## Model identifiers

- `auto`: use the validation-selected default model.
- `distilbert`: fine-tuned DistilBERT.
- `logistic_regression`: Logistic Regression.
- `multinomial_naive_bayes`: Multinomial Naive Bayes.
- `linear_svm_calibrated`: Calibrated Linear SVM.

The validation-selected default is read from the existing metrics files. If
DistilBERT is unavailable, automatic selection transparently falls back to the
selected classical model. A manual DistilBERT request also falls back to the
selected classical model if required DistilBERT artifacts cannot be loaded.

## GET /

Returns backend status and API version.

Example:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/
```

Illustrative response:

```json
{
  "application": "FACTORA",
  "backend_status": "running",
  "api_version": "1.0.0",
  "server_running": true
}
```

## GET /api/health

Returns backend status, API version, available model IDs, default model, and
server timestamp.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

## GET /api/models

Returns model IDs, display names, ML/DL type, availability, default status,
validation-selected status, and limitations.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/models
```

## POST /api/predict

Accepts JSON with `headline`, `article`, and `model`. `headline` and `article`
are optional individually, but at least one must contain non-whitespace text.
`model` defaults to `auto`.

Example:

```powershell
$body = @{
  headline = "City council announces a new transport plan"
  article = "The council approved the plan after a public meeting."
  model = "auto"
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/predict `
  -ContentType "application/json" -Body $body
```

Response fields:

- `request_id`
- `prediction`
- `label`
- `probabilities`
- `fake_news_probability`
- `real_news_probability`
- `confidence`
- `requested_model`
- `actual_model`
- `model_display_name`
- `model_type`
- `input_type`
- `processing_time_ms`
- `input_truncated`
- `fallback`
- `fallback_reason`
- `limitations`
- `timestamp`

The `input_truncated` field applies to DistilBERT tokenization. User text is
not silently truncated by the API before model-specific processing.

## GET /api/model-comparison

Returns measured validation/test metrics read from existing evaluation files,
model sizes, evaluation dataset sizes, and default recommendation. Missing
metrics are returned as `null`; values are never fabricated.

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/model-comparison
```

## POST /api/predict/compare

Accepts `headline`, `article`, and a `models` array of explicit model IDs.
The optional `model` field may also be used for a single model.

Example:

```powershell
$body = @{
  headline = "City council announces a new transport plan"
  models = @("logistic_regression", "linear_svm_calibrated", "distilbert")
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/predict/compare `
  -ContentType "application/json" -Body $body
```

The response contains individual predictions, unavailable model information,
model agreement/disagreement, processing duration, and limitations. Agreement
does not prove that news is true or false.

## Error responses

Errors use:

```json
{
  "error": {
    "code": "invalid_input",
    "message": "headline must be a string.",
    "request_id": "..."
  }
}
```

Status codes:

- `400`: invalid JSON or input
- `404`: endpoint not found
- `413`: request body too large
- `415`: unsupported content type
- `500`: unexpected server error
- `503`: required model unavailable

Internal stack traces and private file paths are not returned to API users.

## Phase 7 News API endpoints

### GET /api/news/status

Returns the selected news provider and its configuration/availability without
making an external request. Credentials are never returned. GDELT responses
include provider attribution and a link to the GDELT Project.
The status represents configuration, not a live connectivity check.

### POST /api/news/search

Request:

```json
{
  "query": "City council announces transport development plan",
  "language": "en",
  "max_results": 10
}
```

Optional `from`, `to`, and `sort_by` fields support date range and sorting.

Response fields include `provider`, optional `provider_attribution`, `query`,
`count`, `articles`, `retrieved_at`, `cache_status`, `processing_time_ms`, and
limitations. GDELT supplies article metadata and original publisher links, not
full article text; the returned `published_at` value is the GDELT `seendate`
timestamp.

### POST /api/verify

Request:

```json
{
  "headline": "City council announces transport development plan",
  "article": "Optional complete article text",
  "model": "auto",
  "language": "en",
  "max_results": 10
}
```

The response separates:

- AI prediction and confidence.
- Evidence status and verification summary.
- Relevant article count and distinct source count.
- Supporting/conflicting/related counts.
- Ranked article relevance and evidence classification.
- News provider availability and limitations.

Evidence statuses are:

- `potentially_supported`
- `potentially_contradicted`
- `conflicting_evidence`
- `related_coverage_only`
- `insufficient_evidence`
- `verification_unavailable`

### GET /api/news/latest

Optional query parameters:

- `category`: business, entertainment, general, health, science, sports,
  technology.
- `country`: two-letter country code.
- `max_results`: 1 to the configured maximum.

With `NEWS_PROVIDER=newsapi`, `category` and `country` use NewsAPI
top-headlines semantics. With `NEWS_PROVIDER=gdelt`, non-general categories are
keyword searches rather than editorial categories, and the country is mapped
to a GDELT source-country code. The GDELT provider supports language filtering
on `/api/news/search` and `/api/verify`; its searchable date window is limited
to the last three months and related coverage is not proof of factual accuracy.

## Phase 8 Explainable AI endpoints

### GET /api/explain/status

Returns available explanation methods, supported models, model availability,
default methods, and limitations.

### POST /api/explain

Request:

```json
{
  "headline": "Enter news headline",
  "article": "Enter article text",
  "model": "auto",
  "method": "auto",
  "top_features": 15,
  "lime_samples": 100
}
```

The response includes actual prediction probabilities, model and explanation
method, target class, important features, signed contributions, highlight
spans, summary, fallback information, and limitations.

### POST /api/explain/compare

Accepts explicit model identifiers and returns individual explanations,
unavailable models, common influential features, and comparison limitations.

### POST /api/analyze/text

Returns descriptive word, sentence, uppercase, punctuation, and repeated-word
statistics. It does not classify factual truth.

### Optional explanation in /api/verify

Add:

```json
{
  "include_explanation": true,
  "explanation_method": "auto"
}
```

The existing verification response is preserved and an `explanation` field is
added. If explanation generation fails, `explanation_error` is returned while
the successful verification remains available.

## Phase 9 MongoDB and history endpoints

### GET /api/database/status

Returns safe database enabled/connected/available status and database name.

### POST /api/database/initialize

Creates required collections and idempotent indexes.

### GET /api/history

Supports `page`, `page_size`, `query`, `prediction`, `model`, `from`, `to`,
`bookmarked`, and `sort`.

### GET /api/history/<verification_id>

Returns one saved verification record.

### DELETE /api/history/<verification_id>

Deletes one saved verification record.

### PATCH /api/history/<verification_id>/bookmark

Request:

```json
{"is_bookmarked": true}
```

### DELETE /api/history?confirm=true

Clears only the `verifications` collection after explicit confirmation.

### POST /api/feedback

Request:

```json
{
  "verification_id": "saved-verification-id",
  "category": "helpful",
  "comment": "Optional comment"
}
```

### GET /api/feedback/summary

Returns feedback category counts.

### GET /api/history/statistics

Returns actual MongoDB aggregation statistics. Optional `from` and `to`
filters use ISO 8601 dates.

### /api/verify history options

The existing verify request accepts:

```json
{
  "save_history": true,
  "allow_duplicate": false
}
```

The response includes `history_saved`, `history_warning`, and
`duplicate_record`. Database failure never prevents the verification response.

## Frontend integration

The React frontend uses `VITE_API_BASE_URL`, which defaults to
`http://127.0.0.1:5000`. The frontend never receives or stores News API keys,
MongoDB URIs, or database credentials.

The frontend consumes the endpoints documented above. It handles API timeout,
backend unavailable, database unavailable, News API unavailable, explanation
failure, and history storage failure as separate states.

The endpoint returns current available headlines but does not label them true
or false.

## Phase 11 unified verification options

`POST /api/verify` accepts the backward-compatible options:

```json
{
  "headline": "News headline",
  "article": "Optional article text",
  "model": "auto",
  "language": "en",
  "max_results": 10,
  "retrieve_news": true,
  "include_explanation": true,
  "generate_explanation": true,
  "explanation_method": "auto",
  "save_history": true,
  "allow_duplicate": false
}
```

The unified response includes:

- `success`
- `request_id`
- `verification_id` when history was saved
- nested `prediction`
- nested `news_verification`
- nested `explanation`
- nested `history`
- `warnings`
- `limitations`
- `timestamp`
- legacy Phase 6/7/8 fields for backward compatibility

News retrieval can be disabled with `retrieve_news=false`. Explanation can be
disabled with `include_explanation=false` or `generate_explanation=false`.
Database storage can be disabled with `save_history=false`.

## PowerShell server commands

Start:

```powershell
.\.venv\Scripts\Activate.ps1
python backend\app.py
```

Test health:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

Retrieve models:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/models
```

Select DistilBERT:

```powershell
$body = @{
  headline = "City council announces a new transport plan"
  article = "The council approved the plan after a public meeting."
  model = "distilbert"
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/predict `
  -ContentType "application/json" -Body $body
```

Retrieve metrics:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/model-comparison
```
