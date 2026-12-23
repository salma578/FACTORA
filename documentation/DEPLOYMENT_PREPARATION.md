# Production deployment preparation

This is a preparation guide, not a deployment record. No public service,
Atlas cluster, or paid plan has been created. The target frontend URL
`https://factora.vercel.app` is subject to availability.

## Prepared deployment configuration

- `render.yaml` defines a Render Python web service named `factora-api`, using
  Waitress, the backend health endpoint, a generated `AUTH_SECRET`, HTTPS-only
  cookies, and a private prompt for `MONGODB_URI`.
- `frontend/vercel.json` proxies `/api/*` to
  `https://factora-api.onrender.com/api/*` and routes client-side pages to the
  Vite app. If Render assigns a different service URL, update the rewrite
  destination before deploying the frontend.
- Frontend API callers use the local Flask URL during Vite development and
  same-origin `/api` requests in production. Keep `VITE_API_BASE_URL` unset in
  Vercel; the proxy keeps the `SameSite=Lax` session cookie first-party.
- Local `.env.example` still uses `AUTH_COOKIE_SECURE=false` and localhost
  origins. Do not copy production cookie or origin settings into local `.env`.

## Before connecting a host

1. Connect the project to a Git repository and push the source. This workspace
   currently has no Git repository configured. Never commit `.env`, credentials,
   MongoDB connection strings, or SMTP app passwords.
2. Resolve how the trained DistilBERT model will be supplied to the backend.
   `models/distilbert/` is git-ignored and its `model.safetensors` file is about
   268 MB. Do not commit it as an ordinary GitHub file; use an approved artifact
   store or Git LFS, and configure a secure download if the deployed service
   needs DistilBERT. The classical-model fallback is not proof that the full
   model bundle is present.

## Configure MongoDB Atlas

1. Create an Atlas account and a free cluster if the current Atlas offering
   permits it; no paid tier is required for this guide.
2. Create a database user with only the permissions the app needs on
   `factora_db`. Do not reuse the Atlas account password.
3. In Atlas **Network Access**, allow the Render service's documented outbound
   IP addresses. Add your own current IP separately only if you need local
   access. Do not use `0.0.0.0/0` as a shortcut.
4. Copy the Atlas driver connection string, replace its user/database
   placeholders, and put it only in the local `.env` as `MONGODB_URI` for a
   local connection check. Never paste the URI into chat or commit it.
5. Keep `MONGODB_DATABASE=factora_db`. Verify a local connection before
   continuing; the current local `.env` still points to local MongoDB.

See MongoDB's
[Atlas IP access-list guide](https://www.mongodb.com/docs/atlas/security/ip-access-list/).

## Configure and verify Gmail SMTP locally

The current local `.env` has no SMTP values, so no reset email has been sent.
Use a Gmail app password (requires Google 2-Step Verification), not the normal
Google account password. Keep the app password only in `.env`.

1. Sign in to the Google account that will send reset email. In **Google
   Account > Security**, enable **2-Step Verification** if it is not already on.
2. Open [Google App Passwords](https://myaccount.google.com/apppasswords), sign
   in if requested, and create an app password named `FACTORA local SMTP`.
   Google only shows the generated value once; keep it private. If Google does
   not offer App Passwords for this account, do not weaken its security—use a
   supported SMTP provider instead.
3. Open the project-root `.env` in VS Code and set the variables below. Replace
   the example sender address with the actual Gmail address and paste the
   generated app password only into `SMTP_PASSWORD`. Save the file; do not
   paste or print its contents in chat or terminal output.

See Google's [App Password help](https://support.google.com/accounts/answer/185833?hl=en).

Set these local variables:

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-real-sender@gmail.com
SMTP_PASSWORD=your-gmail-app-password
SMTP_FROM=your-real-sender@gmail.com
```

Then start the backend and frontend locally using the normal development
commands in the README. With a real test account whose inbox you can access,
request one password reset from the UI, confirm the one email arrives, use its
link to set a new password, and verify login with the new password. Do not
record or share the reset link/token. This test remains pending until real
credentials and a real recipient address replace the supplied placeholders.

After local verification, add the same SMTP settings to Render's secret
environment variables if production password reset is required. Do not add
credentials to `render.yaml`.

## Deploy the backend to Render

1. Push the prepared project to GitHub, then in Render choose **New >
   Blueprint** and connect that repository. Render reads the root
   `render.yaml`.
2. Review the service settings before creating it. The prepared build command is
   `pip install -r backend/requirements.txt`; the start command runs
   `waitress-serve --listen=0.0.0.0:$PORT backend.app:app`.
3. Supply the Atlas URI through Render's private `MONGODB_URI` prompt. Never put
   it in the YAML. Confirm `AUTH_SECRET` is generated and do not replace it
   with a checked-in value.
4. Wait for a successful deploy and record the actual HTTPS `onrender.com`
   service URL. Confirm `/api/health` responds and the database status reports
   a successful Atlas connection before exposing the frontend.

See Render's [Flask deployment guide](https://render.com/docs/deploy-flask)
and [Blueprint specification](https://render.com/docs/blueprint-spec).

## Deploy the frontend to Vercel

1. Create a Vercel project from the same Git repository and set **Root
   Directory** to `frontend`.
2. Use the Vite defaults: build command `npm run build`, output directory
   `dist`. Do not set `VITE_API_BASE_URL`; production uses the same-origin
   proxy.
3. If the Render URL differs from `https://factora-api.onrender.com`, update
   `frontend/vercel.json` to the actual URL and redeploy.
4. If Vercel does not assign `https://factora.vercel.app`, update
   `FRONTEND_ORIGIN` and `CORS_ORIGINS` in Render to the exact assigned HTTPS
   origin and redeploy the backend.
5. Verify HTTPS, registration/login, CSRF-protected actions, account isolation,
   password reset (only after SMTP setup), and logout in the deployed browser.
   Confirm the session cookie is Secure, HttpOnly, and SameSite=Lax.

See Vercel's
[project configuration and rewrite guide](https://vercel.com/docs/project-configuration/vercel-json#rewrites).

## Not yet verified

Atlas, Gmail SMTP, Render, and Vercel are not configured in this workspace.
No email, deploy, paid-service selection, or public network exposure has been
performed. Mark the Phase 16 SMTP and production checklist items complete only
after testing the real services and recording the actual outcomes.
