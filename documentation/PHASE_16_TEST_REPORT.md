# Phase 16 test report

## Automated results

Verified locally on 2026-12-17:

- Backend: `python -m unittest discover -s tests -p "test_*.py"` — **97 passed**,
  0 failed, 0 skipped.
- Focused backend regressions for empty-history statistics and account
  isolation — **2 passed**.
- Frontend: `npm test` — **6 passed**.
- Frontend lint: `npm run lint` — exit 0; Oxlint reports 4 warnings, including
  React hook/fast-refresh warnings.
- Frontend production build: `npm run build` — passed.

The broad `pytest -q` command cannot collect the workspace because a nested
`Fake news project` copy has identically named test modules; the documented
unittest discovery command over the root `tests` directory runs cleanly.

## Security cases covered

Tests exercise registration and role defaults, duplicate email handling,
password hashing/privacy, invalid login and rate limiting, profile/password
changes, reset-token expiry/single use, session revocation, strict anonymous
denial, CSRF enforcement, admin authorization/bootstrap, and history ownership
isolation across two test accounts.

## Local browser workflow

The full multi-account workflow was run against a dedicated local MongoDB
database, separate from the configured application database:

- Registered and signed in two regular accounts; verified each account sees
  only its own dashboard/history, including a saved verification and bookmark.
- Updated a profile and changed a password; the browser displayed the
  re-authentication notice and accepted the new password on the next login.
- Used an independent `localhost` browser origin for an administrator session;
  verified admin overview/user listing, account deactivation/reactivation, and
  revocation of the disabled user's existing session.
- Verified the regular user's session remained separate from the admin session.
- Checked the history, profile, and admin pages at 375, 768, 1024, and 1440 px;
  no horizontal overflow was observed.
- Confirmed the forgot-password UI clearly reports SMTP unavailability; no
  reset token is created when delivery is not configured.

## Not yet verified

- Actual SMTP delivery and the emailed reset-link workflow. SMTP is not
  configured in the current environment; the API explicitly returns
  `password_reset_unavailable`.
- Production HTTPS/Secure-cookie behavior and Atlas configuration.
- Multi-worker rate limiting and deployment on the target production host.

These environment-dependent checks are not claimed as passed. Phase 16 remains
partial until SMTP and production deployment prerequisites are supplied and
verified.
