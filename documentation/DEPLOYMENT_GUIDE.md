# FACTORA Production Deployment Guide

This guide prepares FACTORA for Render (Flask API) and Vercel (React/Vite
frontend). The project owner reports that the classical artifact is uploaded
to a private Hugging Face repository; this workspace has not authenticated to
that repository or independently verified the upload. This guide does not
create accounts, push code, or deploy anything. Public deployment remains
**blocked** until private download and hosted checks pass.

## Deployment layout

- **API:** Render Linux Python service, `backend.app:app`, served by Gunicorn
  with one worker and two threads. The one-worker limit avoids multiplying
  model memory and keeps the existing in-process rate limiter consistent.
- **Frontend:** Vercel project rooted at `frontend`, built with `npm run build`
  and served from `dist`.
- **API transport:** Vercel's `frontend/api/[...path].js` server-side proxy
  forwards `/api/*` to `BACKEND_API_URL`. Browser requests remain same-origin,
  so the existing HttpOnly, Secure, SameSite=Lax session and CSRF behavior
  works without exposing the Render URL or relying on third-party cookies.
- **Data:** MongoDB Atlas over TLS using a restricted database user and
  `MONGODB_URI`.
- **Health:** `/healthz` is a liveness endpoint for the host. `/api/health`
  reports detailed model, MongoDB, News API, explainability, and PDF status.

Authentication is implemented with signed Flask session cookies, bcrypt
password hashes, CSRF tokens, and session-version revocation; FACTORA does not
currently issue JWTs. Password-reset email requires working SMTP credentials.

## Runtime and model requirements

- Python version is pinned by `.python-version` to 3.11.11. Install API
  dependencies with `pip install -r backend/requirements.txt`; this includes
  Gunicorn and the current application integrations.
- `backend/requirements-dl.txt` is an optional, heavyweight PyTorch/Transformers
  dependency set. It is intentionally not installed by the default Render
  build. Install it only if the service has sufficient memory and DistilBERT
  inference is required.
- The checksummed artifact package still contains all three classical
  pipelines because the artifact installer validates the complete package:
  `logistic_regression.joblib`, `multinomial_naive_bayes.joblib`, and
  `linear_svm_calibrated.joblib`. Their measured combined size in this
  workspace is about 70.8 MB. Render's lightweight runtime loads only the
  validation-selected Calibrated Linear SVM; the other pipelines remain
  untouched on disk. Full local behavior remains the default.
- Two locally verified deployment packages are available under
  `models/deployment_packages/`:

  | Package | Compressed size | SHA-256 | Contents |
  | --- | ---: | --- | --- |
  | `factora-classical-ml.zip` | 70,712,073 bytes (67.44 MiB) | `8d279a08464a41f6d55afd453ab78793ebc98d3f334cbf9367a71046add0c52d` | Three classical pipelines and `ml_metrics.json` |
  | `factora-full-models.zip` | 318,027,213 bytes (303.29 MiB) | `1d3c4e49d12f302103e3d1c667815af44391c957dc2ccc6d6f1a7d1ec66213f3` | Classical package plus DistilBERT inference files |

  Both ZIPs passed CRC checks, the production `install_model_archive`
  extraction/allowlist validation, and prediction checks using the extracted
  artifacts. The classical package predicted with all three pipelines; the
  full package also predicted with DistilBERT. These are local results and do
  not verify an artifact host or Render deployment.
- The classical ZIP SHA-256 was checked locally against the value below.
  Render is pinned to the private repository commit and ZIP digest in
  `render.yaml`; a read-only Hugging Face token is still required to download
  it. The token is not stored in Git or in the URL.
- DistilBERT weights are 267,832,560 bytes (about 255 MiB), before Python,
  PyTorch, tokenizer, and inference memory. Plan at least 2 GB RAM as a
  conservative starting point for CPU inference, then measure on the chosen
  instance. A local load measured about 452 MiB working set after loading the
  model (about 168 MiB before the load) on this Windows machine; that is a
  local lower-bound observation, not a Linux host or peak-inference benchmark.
  A 512 MB instance is not suitable for this workload; smaller instances may
  be sufficient for classical-only inference, subject to runtime measurement.
  There is no GPU configuration here.
- The Calibrated Linear SVM is selected by evaluation metrics, not its memory
  footprint: its validation macro-F1 is 0.99407 (accuracy 0.99411), the
  strongest classical result in `models/ml_metrics.json`. Lightweight mode
  restricts inference to this model and keeps the loaded-pipeline cache to one.
  Direct TF-IDF explanations calculate contributions only for nonzero sparse
  features. DistilBERT, TensorFlow, PyTorch, Transformers, training modules,
  plotting, and PDF-generation imports are not loaded at app startup.
- Earlier Windows app-level measurements recorded peak working sets of
  541.0 MiB (logistic regression), 561.0 MiB (multinomial naive Bayes), and
  554.3 MiB (linear SVM); all three cached reached 823.2 MiB. After the
  lightweight changes, a fresh Windows Python 3.11.9 process importing the
  app used 58.5 MiB working set and took 1.235 seconds. A cold SVM prediction
  through Flask's test client peaked at 367.8 MiB (327.0 MiB after inference).
  Two simultaneous cold test-client requests peaked at 367.9 MiB (327.2 MiB
  after inference). After removing per-request dense feature-name expansion,
  two simultaneous cold direct-explanation requests peaked at 376.2 MiB
  (327.4 MiB afterward). The database was disabled for these isolated
  measurements.
  These local results are below 400 MiB, but are Windows working-set
  measurements—not Linux container or Gunicorn measurements. Docker and WSL
  were unavailable locally, so no Linux benchmark was run or claimed.
- Render Free's 512 MB compatibility is **not yet certified**. The local
  benchmark leaves about 144 MiB below 512 MiB, but Linux libraries, enabled
  Atlas connectivity, Gunicorn, host overhead, and Render's accounting can
  differ. Validate cold start, prediction, two concurrent requests, and
  optional PDF/news paths on the actual Linux service before deployment.
- The entire local `models` directory is about 995 MB because it also contains
  a pilot training checkpoint. That checkpoint, datasets, and training
  artifacts must not be deployed. Bundle only the inference artifacts.
- Artifact transfer is optional locally but **required by the Render
  Blueprint**. Its build fails until both `MODEL_ARTIFACT_URL` and
  `MODEL_ARTIFACT_SHA256` are configured. The downloader requires HTTPS, checks
  the SHA-256 digest, enforces size limits, rejects traversal/symlinks and
  unsupported files, stages extraction, requires the three classical models,
  and accepts DistilBERT only as `safetensors` plus its inference config and
  tokenizer. It never uses Colab or downloads from an implicit public model
  repository.
- Set Render's `ENABLE_DISTILBERT=true` to install
  `backend/requirements-dl.txt` and require a complete DistilBERT bundle. It
  defaults to `false` so classical-only deployments avoid PyTorch installation
  and memory costs. Check the selected Render disk/RAM and CPU limits before
  opting in.

### Private classical model artifact

The packages above are generated locally and are ignored by Git. The project
owner reports that the classical package has been uploaded to this private
repository and pinned to this commit:

- Repository: `ditector/FACTORA-models` (private)
- Commit: `04707761d3fb5b9a10eb613d47578e023da531f2`
- Artifact URL:
  `https://huggingface.co/ditector/FACTORA-models/resolve/04707761d3fb5b9a10eb613d47578e023da531f2/factora-classical-ml.zip`
- SHA-256: `8d279a08464a41f6d55afd453ab78793ebc98d3f334cbf9367a71046add0c52d`

The Render Blueprint sets `MODEL_ARTIFACT_URL` and
`MODEL_ARTIFACT_SHA256` to these values and keeps DistilBERT disabled. The
private access-token variable expected by the downloader is
`MODEL_ARTIFACT_BEARER_TOKEN` (see `backend/download_models.py`). Set it only
as a Render secret; the Blueprint's `sync: false` entry prompts for it without
putting the token in YAML.

To test the remote download locally without echoing or saving the token, use a
PowerShell secure prompt. The script downloads into a temporary directory,
checks the digest, extracts there (not over the existing trained models), and
runs inference with each packaged classical pipeline:

```powershell
$secureToken = Read-Host "Hugging Face read token" -AsSecureString
$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try {
    $env:MODEL_ARTIFACT_BEARER_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
    $env:MODEL_ARTIFACT_URL = "https://huggingface.co/ditector/FACTORA-models/resolve/04707761d3fb5b9a10eb613d47578e023da531f2/factora-classical-ml.zip"
    $env:MODEL_ARTIFACT_SHA256 = "8d279a08464a41f6d55afd453ab78793ebc98d3f334cbf9367a71046add0c52d"
    @'
import hashlib
import math
import os
import tempfile
from pathlib import Path
from backend.download_models import _download_archive, install_model_archive
from backend.ml_predictor import predict_news

with tempfile.TemporaryDirectory(prefix="factora-private-model-test-") as temp:
    root = Path(temp)
    archive = root / "models.zip"
    expected = os.environ["MODEL_ARTIFACT_SHA256"]
    _download_archive(os.environ["MODEL_ARTIFACT_URL"], expected, archive)
    hasher = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    assert digest == expected
    install_model_archive(archive, root / "extracted")
    for model in ("logistic_regression", "multinomial_naive_bayes", "linear_svm_calibrated"):
        result = predict_news(
            headline="Neutral private artifact smoke test",
            article="Synthetic input for checking the downloaded model package.",
            model_name=model,
            model_dir=root / "extracted" / "models",
        )
        assert result["model"] == model
        assert math.isclose(sum(result["probabilities"].values()), 1.0, abs_tol=1e-5)
    print("Private download, checksum, extraction, and three-model inference: PASS")
'@ | & ".\.venv\Scripts\python.exe" -
    if ($LASTEXITCODE -ne 0) { throw "Private artifact verification failed." }
}
finally {
    Remove-Item Env:MODEL_ARTIFACT_BEARER_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:MODEL_ARTIFACT_URL -ErrorAction SilentlyContinue
    Remove-Item Env:MODEL_ARTIFACT_SHA256 -ErrorAction SilentlyContinue
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
}
```

The prompt input is not echoed; the token exists only temporarily in the
PowerShell process environment inherited by Python. Do not paste it into a
normal command, save it in a script, or commit it. On Render, enter the same
read-only, repository-scoped token only in the secret environment-variable
field.

Other suitable options are private HTTPS artifact services or an HTTPS
download gateway that accepts a bearer token in an Authorization header.
Native AWS SigV4/IAM downloads are not implemented. S3 presigned URLs contain
credentials in query parameters and are rejected by the configured-URL
validator; do not put those URLs into Render settings. Prefer an
immutable/versioned artifact URL and keep host credentials in Render secrets.

Treat model ZIPs as trusted executable artifacts: joblib deserialization can
execute code. Use only these bundles or another artifact from a trusted
training process. The generated packages contain no `.env`, API keys,
passwords, datasets, pilot models, training checkpoints, charts, or training
history. Do not include those files when manually uploading.

The private upload is based on the project owner's report. The remote download
has not been tested in this workspace because no token is present locally.

## Configure Render

1. Connect the repository root as the Render Blueprint root; do not set the
   backend subfolder as the root. Review `render.yaml` before creating the
   service.
2. Add these environment values in the Render dashboard:

   | Variable | Required | Notes |
   | --- | --- | --- |
   | `AUTH_SECRET` | Yes | Render generates this in `render.yaml`; retain the generated value. Production validation requires at least 32 characters. |
   | `MONGODB_URI` | Yes | Atlas connection string; set as a secret. Do not use a local MongoDB URI. |
   | `MONGODB_DATABASE` | Yes | `factora_db` in the Blueprint. |
   | `MODEL_ARTIFACT_URL` | Yes | Pinned private Hugging Face ZIP URL, set in `render.yaml`. |
   | `MODEL_ARTIFACT_SHA256` | Yes | Exact ZIP digest, set in `render.yaml`. |
   | `MODEL_ARTIFACT_BEARER_TOKEN` | Yes | Hugging Face read token, stored only as a Render secret. |
   | `LIGHTWEIGHT_MODE` | Yes | Blueprint sets `true`; restricts inference to the validation-selected classical model. |
   | `ENABLE_DISTILBERT` | Optional | Defaults to `false`; `true` installs the separate DL dependencies and requires the complete DistilBERT bundle. |
   | `FRONTEND_ORIGIN` | Yes | Exact Vercel HTTPS origin, with no path or trailing slash. |
   | `CORS_ORIGINS` | Yes | Exact frontend origin(s), comma-separated; do not use `*`. |
   | `NEWS_PROVIDER` | Yes | Blueprint sets `gdelt`; production validation rejects NewsAPI's Developer plan. |
   | `NEWS_ENABLED` | Optional | Defaults to `true`; set `false` to disable retrieval. |
   | `NEWS_API_TIMEOUT` | Optional | Blueprint sets 15 seconds. |
   | `NEWS_API_RETRIES` | Optional | Blueprint sets 2; GDELT retries are capped at 2 and each attempt is rate-spaced. |
   | `NEWS_API_CACHE_TTL`, `NEWS_API_CACHE_MAX_SIZE` | Optional | Blueprint sets 900 seconds and 128 entries for bounded news caching. |
   | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Optional | Set all required provider values to enable password reset email. Store passwords only as secrets. |

   The Blueprint sets the pinned classical artifact URL and digest,
   `MODEL_ARTIFACT_REQUIRED=true`, `ENABLE_DISTILBERT=false`, and
   `LIGHTWEIGHT_MODE=true`.
   It also sets `ENVIRONMENT=production`, `AUTH_COOKIE_SECURE=true`,
   `FLASK_DEBUG=0`, `ENABLE_DATABASE=true`, and
   `MODEL_ARTIFACT_REQUIRED=true`, `NEWS_PROVIDER=gdelt`, and `NEWS_ENABLED=true`.
   Production startup rejects a missing/weak
   secret, non-HTTPS frontend/CORS origins, insecure cookies, or local MongoDB.
   Render must have `MODEL_ARTIFACT_BEARER_TOKEN` set before the first build.
3. Create an Atlas database user limited to the FACTORA database. In Atlas
   Network Access, allow only the Render service's documented egress addresses
   or use a supported private-network connection. Do not use `0.0.0.0/0`.
   Confirm the selected Render plan's outbound IP behavior is compatible with
   that access list; do not assume a stable outbound IP on a free instance.
4. Build must complete the artifact download step. Start logs should show
   Gunicorn serving the app. Check `https://<render-host>/healthz` for
   `{"status":"ok"}` and `/api/health` for detailed readiness. Check that the
   database is available, only the validation-selected classical model is
   reported available, and DistilBERT is unavailable. Lightweight mode rejects
   requests for other model IDs instead of loading additional pipelines.

For Gmail SMTP, use an app password with Google 2-Step Verification enabled,
not the account password. If app passwords are unavailable, use another
supported SMTP provider. Keep all SMTP credentials in Render's secret settings;
the account's reset-email workflow remains unverified until tested end-to-end.

The Render instance must provide enough disk for the expanded artifact bundle
and Python packages. Classical-only operation is the lower-memory option.
DistilBERT CPU inference is memory- and compute-intensive; choose capacity only
after a representative deployment test. Host plans and limits change, so
verify current Render limits before selecting an instance.

## Configure Vercel

1. Create a Vercel project with **Root Directory** set to `frontend`. Use
   `npm run build` and `dist` as the output directory. Select Node.js 20.19+
   or 22.12+, matching the installed Vite 8 runtime requirement.
2. Set `BACKEND_API_URL` in the Vercel project's server-side environment
   variables to the Render HTTPS origin, for example
   `https://<actual-service>.onrender.com`. It must be an origin only, with no
   path, credentials, query, or fragment. Do not set `VITE_API_BASE_URL` for
   the proxy setup.
3. Deploy the frontend only after the backend health/readiness checks pass.
   Confirm the Vercel function handles `/api/auth/csrf`, authentication,
   predictions, PDF responses, and cookies. If Vercel assigns a different
   frontend origin, update Render's `FRONTEND_ORIGIN` and `CORS_ORIGINS`.
4. Keep secrets server-side. Do not prefix API keys, MongoDB credentials,
   SMTP passwords, or artifact tokens with `VITE_`; Vite variables are bundled
   into public frontend assets.

The checked-in `factora.vercel.app` and `factora-backend` examples are
placeholders, not proof that either domain or service exists.

## Environment variable reference

### Render/backend

Required for production:

- `ENVIRONMENT=production`
- `AUTH_SECRET` (at least 32 random characters; generated by Render)
- `AUTH_COOKIE_SECURE=true`
- `FRONTEND_ORIGIN=https://<your-vercel-origin>`
- `CORS_ORIGINS=https://<your-vercel-origin>`
- `ENABLE_DATABASE=true`
- `MONGODB_URI` (Atlas URI) and `MONGODB_DATABASE=factora_db`
- `MODEL_ARTIFACT_REQUIRED=true`, `MODEL_ARTIFACT_URL`, and
  `MODEL_ARTIFACT_SHA256`
- `MODEL_ARTIFACT_BEARER_TOKEN` (only when the private artifact host requires
  bearer authentication; configure as a secret, not in the URL)
- `LIGHTWEIGHT_MODE=true` on Render; it defaults to `false` for full local
  functionality
- `ENABLE_DISTILBERT=false` (default; opt in only with sufficient hosting
  capacity and a DistilBERT model in the private artifact)

Optional:

- `NEWS_API_KEY` is for local development only when `NEWS_PROVIDER=newsapi`;
  never configure an exposed key or use the NewsAPI Developer plan in production.
- `SMTP_HOST`, `SMTP_PORT` (587 for STARTTLS), `SMTP_USER`,
  `SMTP_PASSWORD`, `SMTP_FROM`, `PASSWORD_RESET_EXPIRATION_MINUTES`
- `MODEL_ARTIFACT_BEARER_TOKEN`
- `SESSION_EXPIRATION_MINUTES`, `MAX_CONTENT_LENGTH`, `MAX_TEXT_LENGTH`,
  `NEWS_API_*` timeout/cache/result settings (shared by the selected news
  provider), `MONGODB_CONNECT_TIMEOUT_MS`,
  `MONGODB_SERVER_SELECTION_TIMEOUT_MS`, and `XAI_*` tuning settings
- `FLASK_DEBUG` must remain `0`. The host supplies `$PORT`; Gunicorn binds to
  `0.0.0.0`.

### Vercel/frontend

- `BACKEND_API_URL` is the server-only HTTPS origin used by the Vercel API
  proxy. `VITE_API_BASE_URL` is only for a deliberate direct-API setup and is
  not used with the same-origin proxy.

## Local checks and acceptance checklist

Run from the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pytest tests
Set-Location frontend
npm test
npm run lint
npm run build
```

Before calling a public deployment ready, verify all of the following against
the actual hosted services:

- [ ] Render build includes the checksummed model artifacts; API health lists
  the selected classical model as available and DistilBERT as unavailable.
- [ ] Atlas ping succeeds; registration, login, account scoping, history,
  bookmarks, analytics, and PDF report download work.
- [ ] HTTPS session cookies are Secure, HttpOnly, and SameSite=Lax; CSRF
  protection and logout work.
- [ ] `NEWS_PROVIDER=gdelt` is shown in news status, a live public query works,
  and the GDELT attribution link is visible. Mocked tests do not prove live
  GDELT connectivity.
- [ ] Password reset works end-to-end if SMTP is enabled; otherwise clearly
  treat reset delivery as unavailable.
- [ ] Explainability and classical model paths work; DistilBERT is either
  verified on the selected memory tier or clearly unavailable.
- [ ] Test actual cold start, inference latency, memory, host timeouts, Atlas
  availability, and Vercel proxy behavior.
- [ ] Confirm the optimized Render process stays below its memory limit under
  inference and concurrent requests; Windows measurements are not Linux proof.
- [ ] Confirm logs do not contain secrets, reset links, or private article
  content.

Local test/build results do not prove Atlas, SMTP, Vercel, Render, or model
artifact-host connectivity. No public deployment has been performed.
