# FACTORA Security Audit Report

## Applied fixes

- Added security headers: CSP, `X-Content-Type-Options`, frame protection,
  referrer policy and permissions policy.
- Added bounded in-memory rate limits for all endpoints and stricter limits
  for prediction, explanation, News API, report and analytics operations.
- Set `FLASK_DEBUG=0` in `.env.example`.
- Restricted CORS to configured local frontend origins.
- Preserved body-size and input-size validation.
- Preserved MongoDB regex escaping and report filename sanitization.
- Preserved privacy-safe temporary PDF snapshots.

## Dependency findings

- Frontend production dependencies: zero vulnerabilities.
- Flask, python-dotenv and pytest findings were upgraded to fixed compatible
  versions.
- Python audit reports no known vulnerabilities after upgrading Transformers
  to 5.10.0 and verifying actual local checkpoint loading/inference.

## Authentication

FACTORA has no login system. It is designed as a local/single-user application.
MongoDB records are therefore not protected by user-level authorization.
