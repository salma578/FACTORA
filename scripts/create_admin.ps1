$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

Set-Location $ProjectRoot
param(
    [Parameter(Mandatory=$true)][string]$Email,
    [Parameter(Mandatory=$true)][string]$FullName,
    [Parameter(Mandatory=$true)][string]$Password
)

$Code = @'
import sys,bcrypt
from backend.config import BackendConfig
from backend.database.connection import DatabaseManager
from backend.database.ensure import ensure_database
from backend.repositories.auth_repository import AuthRepository
c=BackendConfig.from_env()
m=DatabaseManager(c.mongodb_uri,c.mongodb_database,c.mongodb_connect_timeout_ms,c.mongodb_server_selection_timeout_ms,c.enable_database)
d=m.get_database()
ensure_database(d)
r=AuthRepository(d)
email=sys.argv[1].strip().lower()
full_name=sys.argv[2].strip()
password=sys.argv[3]
existing=r.find_by_email(email)
if existing:
    print("Account already exists; no credentials were changed.")
    raise SystemExit(1)
password_hash=bcrypt.hashpw(password.encode("utf-8"),bcrypt.gensalt(rounds=12)).decode("utf-8")
doc=r.create_user(full_name,email,password_hash)
d["users"].update_one({"_id":doc["_id"]},{"$set":{"role":"admin","updated_at":doc["updated_at"]}})
print("Administrator account created.")
'@

& $Python -c $Code $Email $FullName $Password
