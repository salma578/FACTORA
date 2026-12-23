# Authentication API

All JSON responses omit password hashes and authentication secrets. Errors use
the standard `{ "error": { "code", "message", "request_id" } }` envelope.

Before any state-changing request, call `GET /api/auth/csrf` with cookies
enabled, then send its `csrf_token` as `X-CSRF-Token`.

| Method and path | Access | Purpose |
|---|---|---|
| `GET /api/auth/csrf` | Public | Create/read the session CSRF token |
| `POST /api/auth/register` | Public + CSRF | Register `full_name`, `email`, `password`, `confirm_password`, `accept_terms` |
| `POST /api/auth/login` | Public + CSRF | Sign in with email/password; optional `remember_me` |
| `POST /api/auth/logout` | Authenticated + CSRF | Clear the session |
| `GET /api/auth/me` | Public | Return current public user or `{ "user": null }` |
| `PUT /api/auth/profile` | Authenticated + CSRF | Update `full_name` only |
| `POST /api/auth/change-password` | Authenticated + CSRF | Verify current password and set new password |
| `POST /api/auth/forgot-password` | Public + CSRF | Request SMTP reset email; unavailable until SMTP is configured |
| `POST /api/auth/reset-password` | Public + CSRF | Consume `token` and set `new_password` |
| `GET /api/admin/users` | Administrator | Search/paginate/filter accounts |
| `PATCH /api/admin/users/<id>` | Administrator + CSRF | Set `is_active` |
| `GET /api/admin/overview` | Administrator | Aggregate counts and service status |

Protected resource endpoints include `/api/verify`, `/api/history`,
`/api/feedback`, `/api/analytics` personal-data routes, and private PDF report
routes. An unauthenticated request receives HTTP 401; a non-admin administrator
request receives HTTP 403. Requests for another user's saved record are
answered as not found.

The login, registration, and password reset endpoints have separate
IP-and-path rate limits. The in-memory limiter is intended for a single local
process; production multi-worker deployment should use a shared limiter.
