# FACTORA Phase 11 integration report

## Status

Phase 11 is complete.

## Implemented

- Unified `/api/verify` request options:
  - `retrieve_news`
  - `generate_explanation`
  - `include_explanation`
  - `save_history`
  - `allow_duplicate`
- Unified nested prediction, news verification, explanation, history, warning,
  limitation, request ID, timestamp, and processing fields.
- Backward-compatible legacy `/api/verify` fields.
- Enhanced `/api/health` service status.
- `/api/models/metrics` alias.
- `/api/news` latest-news alias.
- Windows startup, check, and stop PowerShell scripts.
- Centralized unified contract tests.
- Actual browser end-to-end verification.
- Safe partial-service behavior and disclosed fallback.

## Actual test results

- Backend/integration suite: 56 tests passed.
- Frontend test suite: 2 tests passed.
- Frontend lint passed.
- Frontend production build passed.
- MongoDB integration and history persistence passed.
- Live News API browser verification passed.
- Actual DistilBERT browser verification passed.
- Theme switching and 390px mobile layout passed.

## URLs

- React: `http://127.0.0.1:5173`
- Flask: `http://127.0.0.1:5000`
- Health: `http://127.0.0.1:5000/api/health`

## Startup

```powershell
.\scripts\start_factora.ps1
```

## Completion criteria

Phase 11 is complete because the frontend, backend, local ML/DL models,
News API, Explainable AI, MongoDB, browser workflow, tests, build, and
documentation have been verified locally. Phase 12 has not started.
