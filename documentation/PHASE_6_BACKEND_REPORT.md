# FACTORA Phase 6 backend report

## Completion summary

Phase 6 is complete. The existing Flask application was replaced with a modular
app factory while preserving its current server address and health endpoint.
The backend now integrates the existing trained ML pipelines and fine-tuned
DistilBERT model without retraining.

## Implemented structure

- `backend/app.py`: Flask app factory, CORS, server startup.
- `backend/config.py`: environment-backed configuration.
- `backend/errors.py`: centralized JSON error handlers.
- `backend/routes/api.py`: REST endpoints.
- `backend/services/model_service.py`: availability and measured metrics.
- `backend/services/prediction_service.py`: model selection and fallback.
- `backend/utils/validation.py`: reusable input validation.
- `backend/ml_predictor.py`: cached ML pipeline loading.
- `backend/dl_predictor.py`: existing DistilBERT inference/fallback.

## Endpoints implemented

- `GET /`
- `GET /api/health`
- `GET /api/models`
- `POST /api/predict`
- `GET /api/model-comparison`
- `POST /api/predict/compare`

## Model behavior

The default model is read from the validation-selected recommendation. The
current completed Phase 5 report recommends DistilBERT. Automatic prediction
uses DistilBERT when available and falls back to the selected classical ML
model if it cannot be loaded. Manual ML prediction can fall back to the
validation-selected model and then the Calibrated Linear SVM.

The API identifies the actual model used and exposes fallback status. It does
not interpret model confidence as factual certainty.

## Validation and security

- JSON content-type enforcement.
- Empty and whitespace-only input rejection.
- Headline/article type validation.
- Unsupported model rejection.
- Configurable text and request-body limits.
- Centralized JSON errors with request IDs.
- CORS restricted to configured frontend origins.
- Flask debug disabled by default.
- No internal stack traces or private file paths in API errors.
- No full news text logged.

## Actual verification

The full project test suite passed:

```text
Ran 28 tests in 17.362s
OK
```

The Phase 6 API suite separately passed 10 tests. Actual local DistilBERT
inference was exercised through `/api/predict`, and the API returned
`actual_model: distilbert` with probabilities summing to one.

The model comparison endpoint read the existing Phase 4 and Phase 5 metrics.
It returned all four model entries and the actual DistilBERT test metrics,
including test accuracy `0.9982083439979524` and macro F1
`0.9981962438421899`.

## Known limitations

- The API is a development Flask server, not a production WSGI deployment.
- Rate limiting is not enabled; it can be added later if required.
- News API and real-time verification are future-phase work.
- MongoDB history, explainability, and frontend integration are future-phase work.

## Completion criteria

- Flask backend starts locally.
- Required REST APIs are implemented.
- Existing trained models are integrated.
- Actual DistilBERT inference works.
- Automatic and manual model selection work.
- Prediction responses are consistent.
- Model comparison reads actual metrics.
- Input validation and centralized errors work.
- SVM fallback behavior is verified.
- CORS is configured for the Vite frontend origin.
- Full test suite passes.
- API documentation and project status are updated.
