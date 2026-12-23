$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Frontend = Join-Path $ProjectRoot "frontend"

Set-Location $Frontend
npm run dev -- --host 127.0.0.1
