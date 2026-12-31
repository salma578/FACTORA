# FACTORA

FACTORA is a React and Flask project workspace.

## Prerequisites

- Python 3.11+
- Node.js
- npm
- Git

## Setup

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
Copy-Item .env.example .env

cd frontend
npm install
cd ..
```

PowerShell activation for later terminal sessions:

```powershell
.\.venv\Scripts\Activate.ps1
```

If script execution is blocked, allow only the current process:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Phase 2: Dataset collection and exploratory analysis

Extract the Kaggle archive into `dataset\` so it contains `Fake.csv` and
`True.csv` directly. For the downloaded `archive.zip`, run this from the
project root:

```powershell
Expand-Archive -LiteralPath "$HOME\Downloads\archive.zip" -DestinationPath ".\dataset" -Force
```

Install the analysis dependencies and run the executable analysis:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python notebooks\01_dataset_analysis.py
```

The script prints the discovered columns, article and class counts, blank or
missing values, text-length summaries, and duplicate/conflicting-label counts.
It saves detailed results to `reports\dataset_analysis\`, including
`analysis_summary.json`, CSV tables, and class/text-length charts. To use
another folder, pass `--dataset-dir "C:\path\to\csvs"`; to change where reports
are written, pass `--output-dir "C:\path\to\reports"`.
`duplicate_articles.csv` lists repeated normalized title/body records with
group IDs and whether the same group has conflicting labels.

Interpret `subject_distribution.csv` and the marker prevalence in the JSON as
possible dataset shortcuts, not evidence that an article is true or false.
Repeated articles should be grouped when splitting data in later phases.
`Fake.csv` and `True.csv` supply the labels; the analysis does not independently
fact-check them or remove rows from the source files.

## Phase 3: Preprocessing and TF-IDF

Run the leakage-aware preprocessing from the project root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python backend\preprocessing.py
```

The script writes grouped `train.csv`, `validation.csv`, and `test.csv` splits,
TF-IDF sparse matrices, `tfidf_pipeline.joblib`, `excluded_records.csv`, and a
summary under `data\processed\`. The fitted vectorizer learns its vocabulary
and IDF weights from the training split only. Use
`backend.preprocessing.transform_article(headline, article, fitted_pipeline)`
to create inference features with the same assembly and cleaning logic. The
separate `bert_text` field keeps case and punctuation for later DistilBERT use.

The `subject` and source filename are excluded from model inputs because the
Phase 2 analysis found they are strongly tied to labels. Reuters, Associated
Press, AFP, and standalone AP mentions are removed from both model text
versions, and records in conflicting-label duplicate groups are excluded
rather than relabeled. Near duplicates are grouped with MinHash over
sampled five-word shingles before stratified group splitting; this can be run
from the `notebooks\02_preprocessing.ipynb` notebook in VS Code/Jupyter (open
it and select **Run All**). Run the focused tests with:

```powershell
python -m pytest tests
```

## Phase 4: Classical ML training and evaluation

Train and tune the Logistic Regression, Multinomial Naive Bayes, and calibrated
Linear SVM models from Phase 3 artifacts:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python backend\train_ml.py
```

Hyperparameters and the model are selected using train/validation only, with
macro F1 as the primary validation score and accuracy as a tie-breaker. The
SVM's sigmoid probability calibration uses folds of the training split. Only
the validation-selected model is scored on the held-out test split. Metrics,
calibration diagnostics, overfit gaps, and comparison charts are saved in
`models\`.

All three joblib pipelines and `ml_metrics.json` are saved in `models\`. Use
the fitted model for one-off predictions:

```powershell
python -c "from backend.ml_predictor import predict_news; print(predict_news(headline='A headline to analyze'))"
```

`predict_news(headline=..., article=...)` accepts headline-only, article-only,
or combined input and returns the predicted class, class probabilities,
confidence, model name, input type, and limitations. Headline-only results
explicitly warn that article context was not analyzed; model outputs are not
fact-checks. The same workflow is available in
`notebooks\03_ml_training.ipynb`. Run the test suite with
`python -m pytest tests`.

## Phase 5: DistilBERT deep learning

The laptop has 15.68 GB RAM, an 18-logical-processor Intel Core Ultra 5 125H,
and Intel Arc graphics. PyTorch reports no CUDA GPU, so the complete training
run is prepared for Google Colab rather than starting expensive CPU training.
The PyTorch/Transformers packages are optional and DistilBERT is never trained
when the website starts.

Generate and verify the single upload package:

```powershell
.\.venv\Scripts\python.exe backend\package_colab.py
```

Upload `data\colab_upload\factora_phase5_training.zip` to the top level of My
Drive. Then open `notebooks\04_distilbert_training.ipynb` in Colab, select
**Runtime > Change runtime type > T4 GPU**, authorize Drive, and run the code
cells in order. The package contains the Phase 3 split CSVs and model-training
inputs; the notebook writes checkpoints, actual metrics, charts, and the final
model ZIP to Drive. Follow the detailed button-by-button instructions and
expected outputs in [documentation/colab_training_guide.md](documentation/colab_training_guide.md).

The training script selects the checkpoint using validation macro F1 and
accuracy as a tie-breaker, stops using validation only, then evaluates the
selected checkpoint once on the held-out test split. It also measures loss,
classification/calibration metrics, inference time, and compares validation
scores with the Phase 4 models. No DistilBERT scores are reported before the
Colab run completes.

After downloading `factora-distilbert.zip`, extract it into
`models\distilbert\` and run the local integration test and inference command
in the Colab guide. `predict_news_with_fallback` honors the validation-based
default-model recommendation and uses the Phase 4 model if DistilBERT is
unavailable or not selected. Headline-only results disclose their limitation;
long inputs are truncated to the configured 256 WordPieces.

Current Phase 5 status is **complete**. The Colab T4 run completed four epochs
and selected epoch 2 using validation macro F1 and accuracy. The held-out test
accuracy was 0.998208 and macro F1 was 0.998196. The validation-selected
DistilBERT model beat the selected Phase 4 Calibrated Linear SVM baseline by
0.001806 macro F1 on the same test split. The final model, tokenizer, metrics,
report, and charts are installed in `models\distilbert\`; the local
DistilBERT integration test and fallback inference command pass. The
validation-based recommendation is to use DistilBERT as the default model.
See [documentation/PROJECT_PROGRESS.md](documentation/PROJECT_PROGRESS.md).
Phase 6 is complete.

## Phase 7: News API and real-time verification

Phase 7 supports configurable NewsAPI retrieval for local development and
GDELT DOC retrieval for public deployments. NewsAPI Developer credentials must
not be used in production. GDELT requires no API key and is configured by
`NEWS_PROVIDER=gdelt`.

The backend provides:

- `GET /api/news/status`
- `POST /api/news/search`
- `POST /api/verify`
- `GET /api/news/latest`

The verification workflow combines an existing AI prediction with heuristic
article relevance and evidence assessment. Related coverage is not proof of
factual accuracy. Provider configuration, GDELT limits and attribution, and
the opt-in live NewsAPI test are documented in
[documentation/NEWS_API_SETUP.md](documentation/NEWS_API_SETUP.md).

Live access to external news providers depends on the current provider's
availability; mocked tests do not establish live connectivity.

## Phase 6: Flask backend and REST API

The Flask backend is modular and uses the existing trained ML and DistilBERT
artifacts without retraining. It provides the root, health, model availability,
prediction, model comparison, and multiple-model prediction APIs.

Start it from the project root:

```powershell
.\.venv\Scripts\Activate.ps1
python backend\app.py
```

The server listens at `http://127.0.0.1:5000`. Configuration is read from
`.env`; use `.env.example` as the template. The default model is selected from
the validation-based recommendation. Manual model identifiers are:

- `logistic_regression`
- `multinomial_naive_bayes`
- `linear_svm_calibrated`
- `distilbert`
- `auto`

Run the complete test suite:

```powershell
python -m pytest tests -v
```

The API test suite verifies actual local ML and DistilBERT inference, model
selection, comparison, validation, CORS, error responses, request-size limits,
and SVM fallback. See [documentation/API_DOCUMENTATION.md](documentation/API_DOCUMENTATION.md)
and [documentation/PHASE_6_BACKEND_REPORT.md](documentation/PHASE_6_BACKEND_REPORT.md).

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/health
```

Expected output:

```text
status
------
ok
```

## Phase 12: Advanced analytics dashboard

Phase 12 is complete. The React Analytics page at `/analytics` combines
actual MongoDB verification history, feedback, and saved Phase 4/Phase 5
evaluation reports. It includes date/model/classification filters, overview
cards, classification and trend charts, model usage and performance summaries,
confidence and processing analytics, News API source summaries, feedback,
recent activity, system status, and CSV export.

Analytics API documentation is in
[documentation/ANALYTICS_API_DOCUMENTATION.md](documentation/ANALYTICS_API_DOCUMENTATION.md).

## Phase 13: Downloadable PDF Verification Reports

Phase 13 is complete. FACTORA generates actual A4 PDF reports with ReportLab
from live verification snapshots or saved MongoDB records. The `/verify`,
History, Verification Details, and Analytics pages provide PDF download controls.

- Report status: `GET /api/reports/status`
- Generate snapshot or saved verification PDF: `POST /api/reports/generate`
- Saved verification PDF: `GET /api/reports/verification/<verification_id>`
- Analytics PDF: `POST /api/reports/analytics`

See [documentation/PDF_REPORT_API_DOCUMENTATION.md](documentation/PDF_REPORT_API_DOCUMENTATION.md)
and [documentation/REPORT_GENERATION_GUIDE.md](documentation/REPORT_GENERATION_GUIDE.md).
Sample reports are stored under `documentation/sample_reports/`.

## Phase 14: Testing, Security and Performance

Phase 14 validation is complete. The application passed 81 backend tests,
4 frontend tests, lint and the production build. Security headers, bounded
in-memory rate limiting, environment hardening, dependency audits and live
Waitress startup verification have been performed.

Python dependency audit reports no known vulnerabilities after Flask,
python-dotenv, pytest and Transformers 5.10.0 were updated and actual
DistilBERT checkpoint compatibility was verified.

## Phase 15: Final Project Validation

Phase 15 is complete for local college-demonstration use. The project passed
81 backend tests, 4 frontend tests, lint, the production build and both Python
and frontend dependency audits. Live classical ML, DistilBERT, News API,
MongoDB, history, analytics, explainability and PDF workflows were verified.
The sample reports are in `documentation/sample_reports/`.

## Run the frontend

In a second terminal:

```powershell
cd frontend
npm run dev
```

Frontend: `http://localhost:5173`

## Phase 8: Explainable AI

Phase 8 is complete. The backend provides:

- `GET /api/explain/status`
- `POST /api/explain`
- `POST /api/explain/compare`
- `POST /api/analyze/text`

The existing `/api/verify` endpoint supports `include_explanation=true`.
Explanations use direct ML coefficients, Naive Bayes log probabilities,
average calibrated SVM linear coefficients, LIME-style local perturbation,
and DistilBERT token occlusion. SHAP is intentionally unsupported for this
local configuration and is documented.

The React frontend includes explanation controls, feature contribution
visualization, safe text highlighting, linguistic analysis, and model
comparison. See [documentation/XAI_METHODOLOGY.md](documentation/XAI_METHODOLOGY.md)
and [documentation/PHASE_8_EXPLAINABLE_AI_REPORT.md](documentation/PHASE_8_EXPLAINABLE_AI_REPORT.md).

## Phase 10: Complete React frontend

Phase 10 is complete. The React website includes:

- Professional FACTORA branding and responsive navigation
- Home, Verify News, Live News, History, Bookmarks, Details, AI Models,
  About, Settings, and 404 pages
- Light/dark/system themes
- Actual backend, News API, explanation, and MongoDB integration
- Responsive history and verification interfaces

Run:

```powershell
cd frontend
npm install
npm run dev
```

The frontend is available at `http://127.0.0.1:5173`.

Frontend test and build:

```powershell
npm run test
npm run lint
npm run build
```

See [documentation/FRONTEND_ARCHITECTURE.md](documentation/FRONTEND_ARCHITECTURE.md),
[documentation/UI_DESIGN_GUIDE.md](documentation/UI_DESIGN_GUIDE.md),
[documentation/USER_GUIDE.md](documentation/USER_GUIDE.md), and
[documentation/PHASE_10_FRONTEND_REPORT.md](documentation/PHASE_10_FRONTEND_REPORT.md).

## Phase 11: Full-stack integration

Phase 11 is complete. The application now uses a unified verification workflow
with optional news retrieval, explanation, and history storage.

Unified startup:

```powershell
.\scripts\start_factora.ps1
```

Service check:

```powershell
.\scripts\check_services.ps1
```

The complete backend/integration suite passed 56 tests. Frontend lint passed,
2 frontend tests passed, and the production build passed.

See [documentation/SYSTEM_ARCHITECTURE.md](documentation/SYSTEM_ARCHITECTURE.md),
[documentation/STARTUP_GUIDE.md](documentation/STARTUP_GUIDE.md),
[documentation/TROUBLESHOOTING_GUIDE.md](documentation/TROUBLESHOOTING_GUIDE.md),
[documentation/END_TO_END_TEST_REPORT.md](documentation/END_TO_END_TEST_REPORT.md),
and [documentation/PHASE_11_INTEGRATION_REPORT.md](documentation/PHASE_11_INTEGRATION_REPORT.md).

## Phase 9: MongoDB history

Phase 9 is complete. MongoDB Community Server 9.0.9 is running locally and
`factora_db` collections and indexes are initialized. Verification records,
evidence, explanations, bookmarks, feedback, history search/filter/pagination,
and statistics are stored in MongoDB.

The API provides:

- `GET /api/database/status`
- `POST /api/database/initialize`
- `GET /api/history`
- `GET /api/history/<verification_id>`
- `DELETE /api/history/<verification_id>`
- `PATCH /api/history/<verification_id>/bookmark`
- `POST /api/feedback`
- `GET /api/feedback/summary`
- `GET /api/history/statistics`

The React frontend includes a verification history page. Full article content
is disabled by default. See
[documentation/DATABASE_SETUP_GUIDE.md](documentation/DATABASE_SETUP_GUIDE.md),
[documentation/DATABASE_SCHEMA.md](documentation/DATABASE_SCHEMA.md), and
[documentation/PHASE_9_MONGODB_REPORT.md](documentation/PHASE_9_MONGODB_REPORT.md).

## Phase 16: Authentication and account management

The Phase 16 implementation is **partially complete**. It adds MongoDB-backed
registration and accounts, bcrypt password hashes, HttpOnly cookie sessions,
CSRF checks, account-scoped history/bookmarks/analytics/PDFs, administrator
authorization and user management, an interactive first-admin command, and
session revocation on password/status changes. Existing AI/model behavior is
preserved.

Password-reset email delivery is implemented but disabled until SMTP is
configured. The multi-user browser workflow, separate admin session, and
375/768/1024/1440 px responsive checks passed locally. Real SMTP delivery and
production HTTPS/Atlas configuration remain unverified. See
[documentation/PHASE_16_AUTHENTICATION.md](documentation/PHASE_16_AUTHENTICATION.md),
[documentation/AUTHENTICATION_API.md](documentation/AUTHENTICATION_API.md),
[documentation/USER_MANAGEMENT.md](documentation/USER_MANAGEMENT.md),
[documentation/ADMIN_GUIDE.md](documentation/ADMIN_GUIDE.md), and
[documentation/PHASE_16_TEST_REPORT.md](documentation/PHASE_16_TEST_REPORT.md).

## Phase 18: Production deployment preparation

Production configuration uses Gunicorn on Render and a Vercel server-side API
proxy configured with `BACKEND_API_URL`. Render requires a production
`AUTH_SECRET`, secure cookie settings, exact HTTPS frontend/CORS origins,
MongoDB Atlas credentials, and a private SHA-256-verified model artifact ZIP.
The pinned classical artifact URL and checksum are in `render.yaml`; set the
private `MODEL_ARTIFACT_BEARER_TOKEN` as a Render secret before building.
Render sets `LIGHTWEIGHT_MODE=true`: it loads only the validation-selected
Calibrated Linear SVM, rejects requests for other model IDs, and keeps
DistilBERT disabled. Local full-model behavior remains the default
(`LIGHTWEIGHT_MODE=false`). Gunicorn uses one worker and two threads.
Configure Vercel's root directory as `frontend` and never expose secrets
through `VITE_*` variables.

See [documentation/DEPLOYMENT_GUIDE.md](documentation/DEPLOYMENT_GUIDE.md) for
environment variables, artifact preparation, Render/Atlas/Vercel setup,
security checks, resource requirements, and hosted acceptance tests. No
hosting service has been configured or deployed by this preparation work.

The Phase 19 model packages are built locally at
`models/deployment_packages/factora-classical-ml.zip` (70,712,073 bytes) and
`models/deployment_packages/factora-full-models.zip` (318,027,213 bytes).
Both archives were checked, extracted through the production artifact loader,
and used for local prediction tests. SHA-256 values, private hosting/upload
instructions, Render variables, and resource tradeoffs are documented in
[documentation/DEPLOYMENT_GUIDE.md](documentation/DEPLOYMENT_GUIDE.md). The
classical archive is reported uploaded to the private Hugging Face repository
`ditector/FACTORA-models` at a pinned commit; its URL and SHA-256 are configured
in `render.yaml`. The private download still requires the Render
`MODEL_ARTIFACT_BEARER_TOKEN` secret. No deployment has been performed.
After lightweight optimization, Windows Python 3.11.9 measurements were
58.5 MiB at app startup and 367.8 MiB peak for a cold selected-model
prediction; two simultaneous predictions peaked at 367.9 MiB. This is below
400 MiB locally; two simultaneous explanations peaked at 376.2 MiB. These are
not Linux/Gunicorn benchmarks. Render Free's
512 MB compatibility remains **unverified** until measured on the actual
Linux service. See the deployment guide for methodology and limitations.

Create `.env` only if it does not already exist so existing credentials are
preserved:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set a private random `AUTH_SECRET` in `.env`, configure MongoDB, and start the
backend from the project root:

```powershell
.\.venv\Scripts\python.exe -m backend.app
```

In another terminal:

```powershell
Set-Location frontend
npm run dev -- --host 127.0.0.1
```

Create the first administrator interactively (password input is not echoed):

```powershell
.\.venv\Scripts\python.exe -m backend.create_admin
```

Validation commands:

```powershell
.\.venv\Scripts\python.exe -m pytest tests
Set-Location frontend
npm test
npm run lint
npm run build
```
