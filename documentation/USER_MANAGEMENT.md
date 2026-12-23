# User management

## Registration

Users register through `/register`. Email addresses are trimmed and normalized
to lowercase and protected by a MongoDB unique index. Passwords are bcrypt
hashed and never stored or returned in plaintext. Public registration always
assigns the normal `user` role. Profile updates accept a name only.

## First administrator

From the project root, run:

```powershell
.\.venv\Scripts\python.exe -m backend.create_admin
```

The command prompts for name, email, password, and confirmation without
echoing passwords. It reads the configured MongoDB settings, refuses when an
administrator already exists, and never prints database or SMTP credentials.
Choose a unique, strong password. Do not add a reusable administrator password
to source control or `.env.example`.

## Account status and privacy

Administrators can search accounts, filter active/disabled accounts, and
activate/deactivate them from `/admin`. Deactivation increments the user's
session version, revoking existing sessions. User records are not deleted by
this interface.

Every verification and bookmark operation is scoped to the logged-in user.
Legacy verification records without an owner remain intact but are hidden from
personal views. Preserve a database backup and establish an auditable ownership
mapping before any future migration.
