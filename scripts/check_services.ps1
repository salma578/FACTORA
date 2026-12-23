$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "FACTORA service check"
Write-Host "Project: $ProjectRoot"

$mongo = Get-Service -Name MongoDB -ErrorAction SilentlyContinue
if ($mongo) {
    Write-Host "MongoDB: $($mongo.Status)"
}
else {
    Write-Host "MongoDB: not detected"
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:5000/api/health" -TimeoutSec 5
    Write-Host "Flask: running"
    Write-Host "Database: $($health.database.available)"
    Write-Host "Default model: $($health.model_availability.default_model)"
}
catch {
    Write-Host "Flask: not reachable"
}

try {
    Invoke-WebRequest -Uri "http://127.0.0.1:5173" -TimeoutSec 5 | Out-Null
    Write-Host "React: reachable"
}
catch {
    Write-Host "React: not reachable"
}
