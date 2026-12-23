# FACTORA MongoDB setup

## Local MongoDB Community Server

FACTORA uses a local MongoDB Community Server for development.

The verified local installation:

- MongoDB Server: 9.0.9
- Windows service: `MongoDB`
- Default local URI: `mongodb://127.0.0.1:27017/`
- Database: `factora_db`

MongoDB Community Server is free. MongoDB Atlas or paid services are not
required.

## Configuration

The project-root `.env` contains local database settings:

```text
MONGODB_URI=mongodb://127.0.0.1:27017/
MONGODB_DATABASE=factora_db
MONGODB_CONNECT_TIMEOUT_MS=5000
MONGODB_SERVER_SELECTION_TIMEOUT_MS=5000
ENABLE_DATABASE=true
STORE_ARTICLE_CONTENT=false
```

Do not commit `.env`, credentials, or private connection strings.

## Verify service and connection

```powershell
Get-Service -Name MongoDB
Invoke-RestMethod http://127.0.0.1:5000/api/database/status
```

Initialize collections and indexes:

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:5000/api/database/initialize
```

The initialization endpoint creates:

- `verifications`
- `feedback`
- `application_settings`
- `model_metadata`

It also creates idempotent indexes.

## Database failure behavior

MongoDB failure does not stop Flask, ML, DL, News API, or explanation
functionality. Verification responses include `history_saved=false` and a safe
warning when history storage fails.

## Backup and restoration

Create a local backup:

```powershell
& "C:\Program Files\MongoDB\Server\9.0\bin\mongodump.exe" `
  --db factora_db `
  --out "$HOME\Downloads\factora_mongodb_backup"
```

Restore:

```powershell
& "C:\Program Files\MongoDB\Server\9.0\bin\mongorestore.exe" `
  --db factora_db `
  "$HOME\Downloads\factora_mongodb_backup\factora_db"
```

Do not restore into a live database without reviewing the destination and
existing records.
