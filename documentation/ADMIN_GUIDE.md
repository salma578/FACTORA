# Administrator guide

1. Configure MongoDB and start the backend.
2. Run `.\.venv\Scripts\python.exe -m backend.create_admin` once to create the
   initial administrator interactively.
3. Register or sign in using that account, then open `/admin`.
4. Search accounts or filter by active/disabled status. Activate/deactivate
   accounts as needed; deactivation revokes their sessions.
5. Review aggregate account and verification counts plus backend, database,
   model, and News API status.

The admin API never returns password hashes, article text, or SMTP credentials.
The current interface does not support deleting accounts or promoting
additional users to administrator. Do not edit MongoDB roles for routine
account management.

For deployment, require HTTPS and set a strong `AUTH_SECRET`, the correct
`FRONTEND_ORIGIN`/`CORS_ORIGINS`, and `AUTH_COOKIE_SECURE=true`.
