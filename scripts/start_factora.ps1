$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "Starting FACTORA"
Start-Process -FilePath "powershell.exe" -ArgumentList "-NoExit", "-File", (Join-Path $PSScriptRoot "start_backend.ps1")
Start-Sleep -Seconds 2
Start-Process -FilePath "powershell.exe" -ArgumentList "-NoExit", "-File", (Join-Path $PSScriptRoot "start_frontend.ps1")

Write-Host "Flask: http://127.0.0.1:5000"
Write-Host "React: http://127.0.0.1:5173"
