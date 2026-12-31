# FACTORA Deployment Readiness Report

## Status

GDELT provider integration and local verification are complete. A controlled
free-tier demo can be attempted with news retrieval gracefully degraded when
GDELT is rate-limited, subject to owner approval. **Full production readiness
is not verified**, and no deployment was performed. Live GDELT connectivity
after the reported rate limit and Render Free Linux memory compatibility remain
unverified.

## Owner-provided live verification

- Private Hugging Face authentication returned HTTP 200; the private model
  artifact downloaded successfully and its SHA-256 matched the pinned digest.
- MongoDB Atlas connectivity, CRUD operations, and index creation succeeded.
- GDELT returned HTTP 429 twice. The owner reports that GDELT requires at least
  five seconds between requests. FACTORA now spaces requests by six seconds;
  this change was tested with mocked requests rather than additional live
  calls.

## News provider review

- Production selects `NEWS_PROVIDER=gdelt`; production configuration rejects
  NewsAPI. `.env.example` keeps `NEWS_PROVIDER=newsapi` for local development.
- GDELT's official terms permit use of its datasets for commercial purposes
  without a fee and require a GDELT Project citation and link. The app includes
  attribution on news and verification pages and in PDF reports.
- The DOC API documentation describes a rolling three-month search window and
  a maximum of 250 article records per request; FACTORA uses its smaller
  configured limit. No fixed per-application quota or uptime SLA was found in
  the documentation reviewed.
- GDELT returns article metadata and publisher links, not full article text.
  Topic selection is a keyword search, country filtering uses GDELT
  source-country codes, and dates are labeled as GDELT `seendate` metadata.
- Requests use a timeout, at least six seconds between attempts, bounded
  retries, `Retry-After` handling, and a 15-minute/128-entry process-local
  cache. Concurrent identical requests share one upstream request. On rate
  limits, AI classification remains available and no supporting articles are
  fabricated. News evidence remains heuristic; related articles are context,
  not proof that a claim is true or false.
- The live DOC API request from this workspace timed out during TLS/network
  setup. Mocked tests verify request construction and response/error handling,
  but do not prove the current external endpoint is reachable or confirm its
  live response schema.
- The previously exposed NewsAPI credential was not read or used. Revoke it
  with NewsAPI; local NewsAPI testing is opt-in and sends credentials in the
  `X-Api-Key` header rather than the URL.

Official references:

- [GDELT DOC API overview](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)
- [GDELT terms of use](https://www.gdeltproject.org/about.html)
- [NewsAPI authentication guidance](https://newsapi.org/docs/authentication)

## Local validation

- Backend full suite after MongoDB TLS validation fix — **133 passed, 1 skipped**.
  The skipped test is the credentialed live NewsAPI integration; it was
  explicitly disabled to avoid using the exposed key or consuming its quota.
- Focused production configuration checks after the TLS fix — **15 passed**.
- Frontend: `npm test` — **9 passed**.
- Frontend lint: `npm run lint` — exited successfully with React warnings in
  `AuthContext.jsx` and `AdminDashboardPage.jsx`.
- Frontend production build: `npm run build` — passed.
- `git diff --check` — passed.
- Worktree review confirmed `.env` is ignored and not tracked; no tracked or
  untracked files at least 10 MiB were found. The ignored `.env` contents were
  not read.
- Final read-only security review found one medium-severity production MongoDB
  TLS validation issue in `backend/config.py`. It is now fixed: explicit
  `tls=false`/`ssl=false` values are rejected case-insensitively, including on
  SRV URIs and when TLS options conflict. Regression tests cover those cases;
  the focused configuration suite passes. No other exploitable findings were
  reported in the reviewed modified/untracked files.
- Pylance signature compatibility — all 15 `NewsService` call sites are
  compatible with the provider configuration parameter.
- Lightweight runtime optimization remains in place. The earlier Windows
  Python 3.11.9 measurements were: startup 58.5 MiB; cold selected-model
  prediction peak 367.8 MiB; two concurrent cold predictions 367.9 MiB; two
  concurrent direct explanations 376.2 MiB. Database was disabled. These are
  Windows measurements, not evidence of Render/Linux memory use.
- Docker and WSL were unavailable during the earlier benchmark, so no Linux
  benchmark has been run.
- Hugging Face download/checksum and Atlas CRUD/index verification are
  owner-reported live successes; they were not independently repeated in this
  change. The immutable URL and SHA-256 remain configured in `render.yaml`.

## Remaining deployment blockers

1. Revoke the exposed NewsAPI key. Do not reuse it; NewsAPI remains local-only.
2. Verify a live GDELT search and article metadata from the eventual hosting
   environment. The current workspace could not complete the network request.
3. Measure Linux/Gunicorn startup, inference, and concurrent-request memory
   with Atlas enabled. The earlier Windows result does not prove compliance
   with Render Free's 512 MB limit or the desired under-400 MiB safety target.
4. Configure actual Render/Vercel origins, secrets, Atlas network access, and
   optional SMTP; perform hosted registration, login, history, bookmarks,
   analytics, PDF, and proxy acceptance checks.
5. No deployment, commit, push, paid-service purchase, or credential rotation
   was performed as part of this work.

Lightweight deployment intentionally exposes only the validation-selected
Calibrated Linear SVM; other classical model IDs and DistilBERT remain
unavailable there. Full local functionality remains the default.

See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) and
[NEWS_API_SETUP.md](NEWS_API_SETUP.md) for configuration and limitations.
